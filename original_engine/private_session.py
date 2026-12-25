"""A single HTTPS field in a verified document. No general-purpose requests or raw reads."""

import json
import secrets
import time
from contextlib import contextmanager, suppress

from .effects import key
from .harness import EngineError, Harness
from .private import Destination, Request
from .vault import Vault
from .surfaces import with_surfaces

_TYPES = {
    'login': {'password'},
    'signup': {'password'},
    'verification': {'otp'},
    'document': {'passphrase', 'pin', 'password'},
    'settings': {'api_key', 'token', 'passphrase', 'pin'},
}


@contextmanager
def private_page(task):
    """Drain the general executor and deny every relay client until the field binding is released."""
    with task.writer():
        if task.router.decisions.pending:
            raise EngineError('dialog_outcome_pending')
        old = task.engine
        relay = old.relay
        target = old.target
        if not target:
            raise EngineError('open_site_first')
        old._check(target)
        with relay.lock:
            if relay.private_phase or relay.dialog_sessions or relay.closed:
                raise EngineError('private_unavailable')
            relay.private_phase = True
        sid = None
        try:
            old.close()
            deadline = time.monotonic() + 2
            while relay.clients and time.monotonic() < deadline:
                time.sleep(0.02)
            if relay.clients or relay.closed or target not in relay.owned_pages:
                raise EngineError('private_not_isolated')
            sid = relay.wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
            with relay.lock:
                relay.private_observer = sid
            relay.wire.call('Page.enable', {}, sid, timeout=2)
            yield relay, sid, target
        finally:
            if sid:
                with suppress(Exception):
                    relay.wire.call('Target.detachFromTarget', dict(sessionId=sid), timeout=2)
            with task._state, relay.lock:
                task.pending = None
                relay.private_observer = None
                if sid:
                    relay.dialog_sessions.discard(sid)
                try:
                    if task._phase != 'stopped' and not relay.closed:
                        fresh = Harness(old.python, relay, timeout=old.timeout, dialog_wait=old.dialog_wait)
                        fresh.target = target
                        task.engine = task.router.engine = fresh
                except EngineError:
                    task._phase = 'stopped'
                    raise
                finally:
                    relay.private_phase = False


class BoundField:
    def __init__(self, relay, sid, target, spec):
        self.relay, self.sid, self.target = relay, sid, target
        frame = self._call('Page.getFrameTree')['frameTree']['frame']
        world = self._call('Page.createIsolatedWorld', dict(frameId=frame['id']))
        self.document = key(frame['id'], frame['loaderId'], world['executionContextId'])
        query = '(' + _BIND + ')(' + json.dumps(spec, allow_nan=False) + ')'
        result = self._call('Runtime.evaluate', dict(expression=query, contextId=world['executionContextId']))
        self.handle = result['result'].get('objectId')
        if not self.handle:
            raise EngineError('private_field_unavailable')

    def _call(self, method, params=None):
        self.relay.check_device()
        with self.relay.lock:
            if (
                not self.relay.private_phase
                or self.relay.closed
                or self.target not in self.relay.owned_pages
                or self.relay.dialog_sessions
            ):
                raise EngineError('private_target_lost')
        return self.relay.wire.call(method, params or {}, self.sid, timeout=4)

    def check(self, value=None):
        # No generic script accepts this value. Chrome invalidates the handle on a document change.
        result = self._call(
            'Runtime.callFunctionOn',
            dict(
                objectId=self.handle,
                functionDeclaration='function(v){return this.applyValue(v)}',
                arguments=[] if value is None else [dict(value=value)],
                returnByValue=True,
            ),
        )
        return result.get('result', {}).get('value') is True


def prompt(task, owner, spec, present, *, vault=None, proof=None, announce=None):
    from .continuity import page_status, validate_proof, observe_attached

    if (
        not isinstance(spec, dict)
        or set(spec) - {'origin', 'kind', 'purpose', 'field', 'confirmation', 'label', 'account', 'project'}
        or not all(isinstance(s, str) and 0 < len(s) <= 160 and s.isprintable() for s in spec.values())
        or not {'origin', 'kind', 'purpose', 'field'} <= spec.keys()
        or spec['kind'] not in _TYPES.get(spec['purpose'], ())
        or (spec['purpose'] == 'signup') != ('confirmation' in spec)
        or ('project' in spec and (spec['purpose'] != 'settings' or 'account' not in spec))
        or (spec['kind'] == 'otp' and 'label' in spec)
    ):
        raise EngineError('invalid_private_request')
    if proof is not None:
        validate_proof(proof)
        if (
            proof['origin'] != spec['origin']
            or ('account' in spec and spec['account'] != proof.get('account'))
            or (spec['purpose'] in ('login', 'signup') and not spec.get('account'))
        ):
            raise EngineError('private_proof_mismatch')
    storage = 'not_requested'
    attempted = False
    with private_page(task) as (relay, sid, target):
        task.guard()
        if proof is not None:
            state, _ = page_status(task, relay, sid, proof)
            if state in ('verified', 'wrong_origin', 'account_mismatch', 'ambiguous'):
                # Recheck a positive result; never open a form for the wrong session.
                if state == 'verified':
                    result = observe_attached(task, relay, sid, proof, announce=announce)
                else:
                    with task._state:
                        if task._phase == 'active':
                            task._phase = 'unconfirmed'
                    result = dict(
                        success=False, executor='independent', status=state, site_result=state, submits=0
                    )
                return dict(result, storage=storage, input_status='not_requested')
        field = BoundField(relay, sid, target, spec)
        d = Destination(
            owner,
            task.identity.task,
            task.identity.profile,
            target,
            field.document,
            spec['origin'],
            spec['purpose'],
            spec['kind'],
            key(spec['account'], spec['field'], spec['project'])
            if 'project' in spec
            else key(spec.get('account', ''), spec['field']),
        )
        if not field.check():
            raise EngineError('private_field_unavailable')
        label = spec.get('label')
        if label:
            vault = vault or Vault(task.identity.workspace)
            if vault.workspace != task.identity.workspace.resolve():
                raise EngineError('invalid_storage_scope')
            ref = vault.reference(d, task.identity.device, label)

        def current():
            task.guard()
            return d if task.phase == 'active' and field.check() else None

        def use(value):
            nonlocal attempted
            if (
                attempted
                or task.phase != 'active'
                or request.status != 'processing'
                or request.deadline <= request._clock()
            ):
                return False
            task.guard()
            attempted = True
            return field.check(value)

        def consume(destination, value, save):
            nonlocal storage
            if current() != destination:
                return False
            ok = use(value)
            if ok and save and task.phase == 'active':
                try:
                    storage = vault.save(ref, value)
                except Exception:
                    storage = 'unavailable'
            return ok

        def choose(destination, action):
            nonlocal storage
            if action == 'stored':
                storage = vault.apply(ref, use)
                return storage == 'used' and attempted
            if action == 'generate' and destination.purpose == 'signup':
                password = secrets.token_urlsafe(24) + '!5aB'
                storage = vault.save(ref, password)
                return storage == 'saved' and use(password)
            return False

        request = Request(
            d,
            current,
            consume,
            ttl=90 if spec['kind'] == 'otp' else 300,
            allow_save=bool(label),
            choose=choose if label else None,
            label=label,
            field=spec['field'],
            project=spec.get('project'),
            account=spec.get('account'),
        )
        with task._state:
            if task.phase != 'active':
                raise EngineError('task_cancelled')
            task.pending = request
        returned = False
        retryable = False
        try:
            channel_status = present(request)
            returned = True
            if request.status == 'waiting':
                request.receive(owner, 'cancel')
                if channel_status in (
                    'channel_offline',
                    'interactive_terminal_required',
                    'terminal_busy',
                    'unsupported_channel',
                ):
                    raise EngineError(channel_status)
        finally:
            request.receive(owner, 'cancel')
            # A surface can disconnect while a callback is still in the private sink.
            if request.status == 'processing':
                request.done.wait(5)
            with task._state:
                status = request.status
                if task._phase == 'stopped':
                    status = 'cancelled'
                elif task._phase == 'active' and not returned:
                    task._phase = 'unconfirmed'
                elif (
                    task._phase == 'active'
                    and status == 'unconfirmed'
                    and not attempted
                    and storage in ('locked', 'keychain_unavailable', 'not_found', 'label_exists')
                ):
                    # No value reached the page. A *new* private request may try again
                    # after the user fixes storage. Never reuse a callback or choose another source.
                    retryable = True
                elif (
                    task._phase == 'active'
                    and status != 'used'
                    and not (proof is not None and attempted and status == 'unconfirmed')
                ):
                    task._phase = 'unconfirmed'
                    if status == 'processing':
                        status = 'unconfirmed'
        if proof is not None and attempted and status in ('used', 'unconfirmed'):
            with task._state:
                task.pending = None
            result = observe_attached(task, relay, sid, proof, announce=announce)
            return dict(result, storage=storage, input_status='filled' if status == 'used' else status)
    return dict(
        success=status == 'used',
        executor='independent',
        status='filled' if status == 'used' else status,
        storage=storage,
        site_result='not_verified',
        **({'retry': 'new_private_request'} if retryable else {}),
    )


_BIND = with_surfaces(r"""spec => {
  if(location.origin!==spec.origin || location.protocol!=='https:' || window!==top) return null;
  const href=location.href, visible=n=>n.checkVisibility({opacityProperty:true,visibilityProperty:true})
      && !n.closest('[inert],[hidden],[aria-hidden=true],[aria-disabled=true]');
  const byName=label=>Array.from(document.querySelectorAll('input')).filter(n=>visible(n)
      && (n.getAttribute('aria-label')===label || Array.from(n.labels||[]).some(l=>l.textContent.trim()===label)));
  const fields=spec.confirmation?[spec.field,spec.confirmation]:[spec.field];
  const nodes=fields.map(label=>byName(label)[0]);
  const first=nodes[0];
  if(!first || nodes.some(n=>!n || n.form!==first.form) || new Set(nodes).size!==fields.length) return null;
  const form=first.form;
  const safe=()=>{
    if(location.href!==href || document.prerendering)return false;
    if(form && (new URL(form.action,href).origin!==spec.origin || form.method.toLowerCase()==='get'))return false;
    const layers=__SURFACES__(document);
    if(layers.nodes.length){
      const modal=layers.front();
      if(!modal || !modal.matches('dialog[open],[role=dialog],[aria-modal=true]') ||
         !nodes.every(n=>modal.contains(n)))return false;
    }
    if(spec.project) {
       const projects=Array.from(document.querySelectorAll('h1,h2,[role=heading]')).filter(n=>visible(n)
                          && n.innerText.trim()===spec.project);
       const accounts=Array.from(document.querySelectorAll('[aria-label="Account"],[aria-label="Akun"]')).filter(visible);
       if(projects.length!==1 || accounts.length!==1 || accounts[0].innerText.trim()!==spec.account)return false;
    } else if(spec.account) {
       const accounts=Array.from((form||document).querySelectorAll('input[autocomplete=username],input[type=email]'));
       if(accounts.length) {
         if(accounts.length!==1 || accounts[0].value!==spec.account)return false;
       } else {
         const current=Array.from(document.querySelectorAll('[aria-label="Account"],[aria-label="Akun"]')).filter(visible);
         if(current.length!==1 || current[0].innerText.trim()!==spec.account)return false;
       }
    }
    return nodes.every((n,i)=>{
       const same=byName(fields[i]);
       if(!n.isConnected || n.ownerDocument!==document || same.length!==1 || same[0]!==n ||
          n.form!==form || n.disabled || n.readOnly || n.value!=='' || !visible(n)) return false;
       const box=n.getBoundingClientRect();
       if(!box.width || !box.height || document.elementFromPoint(box.x+box.width/2,box.y+box.height/2)!==n)return false;
       if(spec.kind==='otp') return n.autocomplete==='one-time-code' && ['text','tel','password'].includes(n.type);
       if(n.type!=='password' || n.autocomplete==='one-time-code')return false;
       if(spec.purpose==='signup')return n.autocomplete!=='current-password';
       return n.autocomplete!=='new-password';
    });
  };
  return {applyValue(value) {
    if(!safe())return false;
    if(value===undefined)return true;
    if(typeof value!=='string'||!value.length || nodes.some(n=>n.maxLength>=0 && value.length>n.maxLength))return false;
    for(const n of nodes) Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(n,value);
    for(const n of nodes) {
      if(!n.isConnected || location.href!==href)return false;
      n.dispatchEvent(new Event('input',{bubbles:true}));
      n.dispatchEvent(new Event('change',{bubbles:true}));
    }
    return nodes.every(n=>n.isConnected && n.value===value);
  }};
}""")
