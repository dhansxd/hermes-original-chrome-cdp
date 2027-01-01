"""Requested fields in a verified HTTPS document. No general-purpose requests or raw reads."""

import json
import secrets
import string
import time
from contextlib import contextmanager, suppress
from dataclasses import dataclass

from .effects import key
from .harness import EngineError, Harness
from .private import Destination, Request
from .vault import PROVIDER_FAILURES, Vault
from .surfaces import with_surfaces

PRIVATE_WORLD = 'original-chrome-outcome'

@dataclass(frozen=True, repr=False)
class _PrivateBinding:
    target: str
    origin: str
    account_key: str | None
    labels: tuple[str, ...]


def same_destination(task, target, spec):
    bound = task._private_binding
    return not bound or (
        target == bound.target
        and spec['origin'] == bound.origin
        and (bound.account_key is None or bound.account_key == key(spec.get('account', '')))
    )


def _protect(task, relay, target, spec):
    # Hold even an uncertain delivery. Keep only public field labels from the request,
    # never a field value, site-provided selector, or URL path.
    with task._state, relay.lock:
        if (
            task._phase != 'active'
            or task.engine.target != target
            or not relay.private_phase
            or not same_destination(task, target, spec)
        ):
            raise EngineError('private_destination_changed')
        previous = task._private_binding
        labels = set(previous.labels) if previous else set()
        labels.update(spec[k] for k in ('field', 'confirmation') if k in spec)
        labels.update(item['field'] for item in spec.get('fields', ()))
        task._private_binding = _PrivateBinding(
            target, spec['origin'], key(spec['account']) if 'account' in spec else None, tuple(sorted(labels))
        )
        relay.private_residue = True


def clear_protection(task, relay):
    # Called under the task and relay locks after evidence, not simply on private UI closure.
    task._private_binding = None
    relay.private_residue = False


@contextmanager
def private_page(task, *, destination=None, recheck=False, leave=False, expected_target=None):
    """Drain the general executor and deny every relay client until the field binding is released."""
    with task.writer(read=recheck, private=True):
        if expected_target is not None and task.engine.target != expected_target:
            raise EngineError('private_destination_changed')
        if recheck and not task._private_binding:
            raise EngineError('private_destination_changed')
        if (
            task._private_binding
            and not leave
            and (destination is None or not same_destination(task, task.engine.target, destination))
        ):
            raise EngineError('private_destination_changed')
        if task.router.decisions.pending:
            raise EngineError('dialog_outcome_pending')
        old = task.engine
        relay = old.relay
        target = old.target
        if not target:
            raise EngineError('open_site_first')
        if task._private_binding and target != task._private_binding.target:
            raise EngineError('private_destination_changed')
        old._check(target)
        with relay.lock:
            if relay.private_phase or relay.dialog_sessions or relay.closed:
                raise EngineError('private_unavailable')
            relay.private_phase = True
            casts = list(getattr(relay, 'live_casts', {}).values())
        sid = None
        try:
            for cast in casts:
                cast.stop()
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
                        fresh = old.replacement(target)
                        task.engine = task.router.engine = fresh
                except EngineError:
                    task._phase = 'stopped'
                    raise
                finally:
                    relay.private_phase = False


def leave_private(task, url):
    """An explicit new navigation must retire the old document before a general client returns."""
    Harness.validate_navigation(url)
    with private_page(task, leave=True) as (relay, sid, target):
        if not task._private_binding:
            raise EngineError('private_destination_changed')

        def call(method, params=None):
            relay.check_device()
            if (
                not relay.private_phase
                or relay.closed
                or relay.disconnected
                or relay.dialog_sessions
                or task.engine.target != target
                or task.phase != 'active'
                or target not in relay.owned_pages
            ):
                raise EngineError('private_pending')
            return relay.wire.call(method, params or {}, sid, timeout=4)

        def frame():
            return call('Page.getFrameTree')['frameTree']['frame']

        def examine(doc, expr):
            ctx = call('Page.createIsolatedWorld', dict(frameId=doc['id']))['executionContextId']
            reply = call('Runtime.evaluate', dict(contextId=ctx, expression=expr, returnByValue=True))
            return reply.get('result', {}).get('value')

        task.guard()
        previous = frame()
        if examine(previous, with_surfaces('!(__SURFACES__)(document).blocked')) is not True:
            raise EngineError('dialog_pending')
        if frame()['loaderId'] != previous['loaderId'] or task.popup():
            raise EngineError('private_pending')
        task.guard()
        try:
            nav = call('Page.navigate', dict(url=url, frameId=previous['id']))
            loader = nav.get('loaderId')
            if (
                not loader
                or loader == previous['loaderId']
                or nav.get('isDownload')
                or nav.get('errorText')
                or nav.get('frameId') != previous['id']
            ):
                raise EngineError('outcome_unknown')
            until = time.monotonic() + min(task.engine.timeout, 15)
            while time.monotonic() < until:
                doc = frame()
                if (
                    doc['loaderId'] == loader
                    and doc['id'] == previous['id']
                    and not doc.get('unreachableUrl')
                ):
                    state = examine(doc, _FRESH)
                    if (
                        isinstance(state, dict)
                        and state.get('ready') == 'complete'
                        and not task.popup()
                        and not task.engine.surface.check(target)
                    ):
                        last = frame()
                        with task._state, relay.lock:
                            if (
                                task._phase != 'active'
                                or task.engine.relay is not relay
                                or task.engine.target != target
                                or relay.closed
                                or relay.disconnected
                                or relay.dialog_sessions
                                or relay.owned_pages - (task._tabs or {target})
                                or target not in relay.owned_pages
                                or last['loaderId'] != loader
                                or last['id'] != doc['id']
                            ):
                                raise EngineError('outcome_unknown')
                            from .preview import display_origin

                            task._origins[target] = display_origin(url)
                            clear_protection(task, relay)
                        return dict(success=True, executor='independent', target=target, state=state)
                time.sleep(0.06)
        except Exception:
            raise EngineError('outcome_unknown') from None
        raise EngineError('outcome_unknown')


_FRESH = with_surfaces(r"""(()=>{
 if(self!==top||document.readyState!=='complete'||document.prerendering||
    !['https:','http:'].includes(location.protocol)||document.wasDiscarded)return null;
 const layers=__SURFACES__(document);
 if(layers.across(layers.privateInputs).some(n=>n.value.length))return null;
 return layers.summary();
})()""")


class BoundField:
    def __init__(self, relay, sid, target, spec, *, admit_value):
        self.relay, self.sid, self.target = relay, sid, target
        self._admit_value = admit_value
        frame = self._call('Page.getFrameTree')['frameTree']['frame']
        world = self._call('Page.createIsolatedWorld', dict(frameId=frame['id'], worldName=PRIVATE_WORLD))
        self.document = key(frame['id'], frame['loaderId'], world['executionContextId'])
        # The page needs field identity, not the storage label or Hermes provider.
        keys = ('origin', 'purpose', 'kind', 'field', 'fields', 'confirmation', 'account', 'project')
        query = '(' + _BIND + ')(' + json.dumps({k: spec[k] for k in keys if k in spec}, allow_nan=False) + ')'
        result = self._call('Runtime.evaluate', dict(expression=query, contextId=world['executionContextId']))
        self.handle = result['result'].get('objectId')
        if not self.handle:
            raise EngineError('private_field_unavailable')

    def _call(self, method, params=None, *, delivery=None):
        self.relay.check_device()
        with self.relay.lock:
            if (
                not self.relay.private_phase
                or self.relay.private_observer != self.sid
                or self.relay.clients
                or self.relay.closed
                or self.relay.disconnected
                or self.target not in self.relay.owned_pages
                or self.relay.dialog_sessions
            ):
                raise EngineError('private_target_lost')
        # The profile check may have waited past Pause, Stop or the request TTL.
        # Don't hold either state lock across the Chrome round trip.
        if delivery is not None and not self._admit_value(delivery):
            raise EngineError('task_cancelled')
        return self.relay.wire.call(method, params or {}, self.sid, timeout=4)

    def _invoke(self, mode, value=None):
        # No generic script accepts this value. Chrome invalidates the handle on a document change.
        result = self._call(
            'Runtime.callFunctionOn',
            dict(
                objectId=self.handle,
                functionDeclaration='function(mode,v){return this.invoke(mode,v)}',
                arguments=[dict(value=mode)] + ([] if value is None else [dict(value=value)]),
                returnByValue=True,
            ),
            delivery=mode if value is not None else None,
        )
        return result.get('result', {}).get('value')

    def check(self, value=None):
        return self._invoke('apply', value) is True

    def empty_fields(self):
        result = self._invoke('fields')
        if not isinstance(result, list):
            raise EngineError('private_field_unavailable')
        return result

    def initial_status(self):
        result = self._invoke('apply')
        if result is True:
            return 'empty'
        if result == 'already_filled':
            return result
        raise EngineError('private_field_unavailable')

    def generate(self):
        # Only public length bounds come back; test the candidate against both fields
        # on detached controls before authorizing any storage or changing the page.
        size = self._invoke('length')
        if type(size) is not int or not 12 <= size <= 128:
            return None
        alphabet = string.ascii_letters + string.digits + '!@_-'
        chars = [
            secrets.choice(group)
            for group in (string.ascii_lowercase, string.ascii_uppercase, string.digits, '!@_-')
        ]
        chars.extend(secrets.choice(alphabet) for _ in range(size - 4))
        secrets.SystemRandom().shuffle(chars)
        candidate = ''.join(chars)
        return candidate if self._invoke('validate', candidate) is True else None

    def rejected(self):
        return self._invoke('rejected') is True


def prompt(task, owner, spec, present, *, vault=None, stores=None, proof=None, announce=None,
           expected_target=None):
    from .continuity import page_status, validate_proof, observe_attached

    fields = None
    sources = {}
    if isinstance(spec, dict) and 'fields' in spec:
        spec = spec.copy()
        fields = spec.pop('fields')
        if (set(spec) - {'origin', 'purpose', 'account', 'project'}
                or not isinstance(fields, list) or not fields
                or any(not isinstance(item, dict) or not (
                           set(item) == {'field', 'kind'} or
                           (set(item) == {'field', 'kind', 'source', 'provider', 'label'} and item['source'] == 'stored'))
                       or not all(isinstance(v, str) and v.strip() and len(v) <= 160 and v.isprintable()
                                  for v in item.values()) for item in fields)
                or len({item['field'] for item in fields}) != len(fields)):
            raise EngineError('invalid_private_request')
        # Keep storage references out of the page and the owner's manual form.
        sources = {item['field']: item for item in fields if 'source' in item}
        fields = [dict(field=item['field'], kind=item['kind']) for item in fields]
        spec.update(field=fields[0]['field'], kind='form')
    has_code = any(item.get('kind') == 'otp' for item in fields) if fields else (
        isinstance(spec, dict) and spec.get('kind') == 'otp')
    # An account named only in an OTP result check is still the intended
    # recipient. Bind it before opening the form, not just after delivery.
    if (has_code and 'account' not in spec
            and isinstance(proof, dict) and 'account' in proof):
        spec = dict(spec, account=proof['account'])
    if (
        not isinstance(spec, dict)
        or set(spec) - {'origin', 'kind', 'purpose', 'field', 'confirmation', 'label', 'account', 'project', 'manager', 'provider', 'source'}
        or not all(isinstance(s, str) and 0 < len(s) <= 160 and s.isprintable() for s in spec.values())
        or not {'origin', 'kind', 'purpose', 'field'} <= spec.keys()
        or not all(v.strip() for v in spec.values())
        or ('provider' in spec and 'label' not in spec)
        or ('source' in spec and (spec['source'] != 'stored' or 'label' not in spec))
        or ('confirmation' in spec and (spec['purpose'] != 'signup' or spec['field'] == spec['confirmation']))
        or ('project' in spec and (spec['purpose'] != 'settings' or 'account' not in spec))
        or (spec['kind'] == 'otp' and 'label' in spec and not (
            spec.get('source') == 'stored' and 'provider' in spec))
    ):
        raise EngineError('invalid_private_request')
    manager = spec.get('manager')
    if manager and (
        manager not in ('google_save', 'google_update') or spec['purpose'] not in ('login', 'signup')
        or spec['kind'] != 'password'
        or not spec.get('account', '').strip() or 'label' in spec
    ):
        raise EngineError('invalid_storage_scope')
    if proof is not None:
        validate_proof(proof)
        if (
            proof['origin'] != spec['origin']
            or ('account' in spec and spec['account'] != proof.get('account'))
            or (spec['purpose'] in ('login', 'signup') and not spec.get('account'))
        ):
            raise EngineError('private_proof_mismatch')
    if fields:
        spec['fields'] = fields
    storage = 'not_requested'
    attempted = False
    stage_status = None
    managing = False
    offer_epoch = None
    with private_page(task, destination=spec, expected_target=expected_target) as (relay, sid, target):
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

        def admit_value(mode):
            # Only an actual send can leave a site result to reconcile. Checking a
            # generated candidate on detached controls is not an input attempt.
            nonlocal attempted
            with task._state:
                if attempted or not can_dispatch():
                    return False
                if mode == 'apply':
                    attempted = True
                return True

        field = BoundField(relay, sid, target, spec, admit_value=admit_value)
        context = [spec.get('account', ''), fields or spec['field']]
        if 'project' in spec:
            context.append(spec['project'])
        d = Destination(
            owner,
            task.identity.task,
            task.identity.profile,
            target,
            field.document,
            spec['origin'],
            spec['purpose'],
            spec['kind'],
            key(*context),
        )

        def filled_result():
            return dict(success=False, executor='independent', error='private_field_unavailable',
                        input_status='already_filled', site_result='not_verified', storage=storage, submits=0)

        requested = field.empty_fields() if fields else None
        if requested == [] or field.initial_status() == 'already_filled':
            return filled_result()
        label = spec.get('label')
        allow_stored = allow_save = bool(label)
        items = {}
        manual = requested
        if sources:
            manual = []
            for item in requested:
                name = item['field']
                if name not in sources:
                    manual.append(item)
                    continue
                source = sources[name]
                if stores is None:
                    raise EngineError('provider_unavailable')
                store, ref = stores.resolve(source['provider'], source['kind'], source['label'], operation='use')
                if store.workspace != task.identity.workspace.resolve():
                    raise EngineError('invalid_storage_scope')
                items[name] = store, ref
            allow_stored = not manual
        if label:
            if 'provider' in spec:
                if stores is None:
                    raise EngineError('provider_unavailable')
                vault, ref, allow_stored, allow_save = stores.for_site(spec['provider'], d.kind, label)
            else:
                vault = vault or Vault(task.identity.workspace)
                ref = vault.reference(d, task.identity.device, label)
            if vault.workspace != task.identity.workspace.resolve():
                raise EngineError('invalid_storage_scope')
            if spec.get('source') == 'stored' and not allow_stored:
                raise EngineError('provider_operation_unavailable')

        def bound():
            with task._state:
                return task._phase == 'active' and task.pending is request and task.engine.target == target

        def can_dispatch():
            # Serialize admission with Pause/Stop, never the actual store or Chrome I/O.
            with task._state:
                return bound() and request.status == 'processing' and request._clock() < request.deadline

        def current():
            task.guard()
            if not bound() or not field.check():
                return None
            # During the Chrome round trip a processing request can lose its task.
            return d if bound() else None

        # Keep the existing account check for sign-in and verification. An
        # ordinary form can also finish in Chrome without a Mini App reply.
        if spec['purpose'] in ('login', 'signup', 'verification'):
            waiting_proof = proof if spec.get('account') else None
        elif proof is not None and (not has_code or spec.get('account')):
            labels = [item['field'] for item in requested] if fields else [spec['field']]
            waiting_proof = dict(proof, protectedLabels=labels)
        else:
            waiting_proof = None

        def settled():
            if not bound():
                return False
            state, document = page_status(task, relay, sid, waiting_proof)
            return bool(document) and state in ('verified', 'account_mismatch', 'ambiguous')

        def reply_target():
            # A form can clear and reuse the same field after a manual submission
            # between polls. Let the existing site-change path verify the outcome.
            if waiting_proof and settled():
                return None
            return current()

        def use(value):
            nonlocal stage_status
            if attempted or not can_dispatch():
                return False
            task.guard()
            # A provider lookup may outlive the step. Never dispatch an old
            # answer into a reusable field on an already completed page.
            if waiting_proof and (label or items) and settled():
                stage_status = 'site_changed'
                return False
            if not can_dispatch():
                return False
            _protect(task, relay, target, spec)
            return field.check(value)

        def fill_stage(answers):
            nonlocal storage, stage_status
            # Re-read only which fields still need input. Preserve the original
            # document order so a newly filled field never shifts another answer.
            remaining = {item['field'] for item in field.empty_fields()}
            if not remaining:
                stage_status = 'site_changed' if waiting_proof and settled() else 'already_filled'
                return False
            typed = iter(answers)
            values = []

            def collect(value):
                values.append(value)
                return True

            try:
                for item in requested:
                    name = item['field']
                    if name not in items:
                        answer = next(typed)
                        values.append(answer if name in remaining else None)
                    elif name not in remaining:
                        values.append(None)
                    else:
                        if not can_dispatch():
                            return False
                        store, ref = items[name]
                        storage = store.apply(ref, collect)
                        if storage != 'used':
                            return False
                return use(values)
            finally:
                values.clear()

        def consume(destination, value, save):
            nonlocal storage, offer_epoch
            if current() != destination:
                return False
            epoch = task.pause_epoch
            ok = fill_stage(value) if fields else use(value)
            if save and manager:
                storage = 'offer_unconfirmed'
                if ok:
                    offer_epoch = epoch
                return ok
            if ok and save and task.phase == 'active':
                try:
                    storage = vault.save(ref, value, admit=can_dispatch)
                except Exception:
                    storage = 'unavailable'
            return ok

        def choose(destination, action):
            nonlocal storage
            if action == 'stored':
                if not can_dispatch():
                    return False
                if fields:
                    return fill_stage(())
                storage = vault.apply(ref, use)
                return storage == 'used' and attempted
            if action == 'generate' and destination.purpose == 'signup' and destination.kind == 'password':
                password = field.generate()
                if not password:
                    storage = 'policy_unavailable'
                    return False
                if current() != destination or request.deadline <= request._clock():
                    return False
                storage = vault.save(ref, password, admit=can_dispatch)
                return storage == 'saved' and use(password)
            return False

        def manage(destination, action, replacement):
            # Only the private operator surface can issue this second, explicit choice.
            # Neither operation consumes a site field, triggers proof nor implicitly creates an item.
            nonlocal storage, managing
            if current() != destination or not can_dispatch():
                return 'unconfirmed'
            managing = True
            storage = 'unconfirmed'
            if action == 'update':
                storage = vault.save(ref, replacement, replace=True, admit=can_dispatch)
            elif action == 'delete':
                storage = vault.remove(ref, admit=can_dispatch)
            return storage

        request = Request(
            d,
            reply_target,
            consume,
            ttl=90 if has_code else 300,
            allow_save=allow_save,
            allow_stored=allow_stored,
            manager=manager,
            choose=choose if label or allow_stored else None,
            manage=manage if label and not spec.get('provider') else None,
            provider=spec.get('provider'),
            device=task.identity.device,
            label=label,
            field=None if fields else spec['field'],
            fields=manual,
            project=spec.get('project'),
            account=spec.get('account'),
            settled=settled if waiting_proof is not None else None,
        )
        with task._state:
            if task.phase != 'active':
                raise EngineError('task_cancelled')
            task.pending = request
        returned = False
        retryable = False
        try:
            # Same one-use destination, expiry and delivery checks, without opening a form.
            direct = spec.get('source') == 'stored' or (fields and not manual)
            channel_status = request.receive(owner, 'stored') if direct else present(request)
            returned = True
            if request.status == 'waiting':
                request.receive(owner, 'cancel')
            # A failed channel may already have cancelled its own pending form.
            # Never confuse transport loss with a user decision or override a committed input.
            if request.status == 'cancelled' and channel_status in (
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
                if status == 'unconfirmed' and stage_status and not attempted:
                    status = stage_status
                    if storage == 'used':
                        storage = 'not_used'
                if task._phase == 'stopped':
                    status = 'cancelled'
                elif task._phase == 'active' and not returned:
                    task._phase = 'unconfirmed'
                elif status in ('site_changed', 'already_filled'):
                    if task._phase != 'active' or task.pending is not request or task.engine.target != target:
                        status = 'unconfirmed'
                        if task._phase == 'active':
                            task._phase = 'unconfirmed'
                    else:
                        task.pending = None
                elif managing and status in (
                    'updated',
                    'deleted',
                    'locked',
                    'not_found',
                    'keychain_unavailable',
                ):
                    # Only storage was requested. This is not a login result or permission to retry.
                    pass
                elif (
                    task._phase == 'active'
                    and status == 'unconfirmed'
                    and not attempted
                    and storage
                    in ('locked', 'keychain_unavailable', 'label_exists', 'policy_unavailable', *PROVIDER_FAILURES)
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
        if status == 'used' and offer_epoch is not None:
            from .password_offer import resolve

            def admit_offer():
                with task._state:
                    return bound() and task.pause_epoch == offer_epoch and request.status == 'used'

            storage = resolve(task, field, request, spec['account'], admit_offer)
        if managing:
            return dict(
                success=False,
                executor='independent',
                status='storage_only',
                input_status='not_requested',
                storage=storage,
                site_result='not_attempted',
                submits=0,
            )
        if status == 'already_filled':
            return filled_result()
        if status == 'site_changed' and waiting_proof is not None and not attempted:
            result = observe_attached(task, relay, sid, waiting_proof, announce=announce)
            return dict(result, storage=storage, input_status='not_used')
        if proof is not None and attempted and status in ('used', 'unconfirmed'):
            with task._state:
                task.pending = None
            result = observe_attached(task, relay, sid, proof, announce=announce, rejected=field.rejected)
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
  const tagged=(n,token)=>n.autocomplete.toLowerCase().split(/\s+/).includes(token);
  const surfaces=__SURFACES__;
  const {referenced}=surfaces(document);
  const byName=label=>{
    const hits=Array.from(document.querySelectorAll(spec.fields?'input,textarea,select':'input,textarea')).filter(n=>visible(n) &&
      (n.getAttribute('aria-label')===label || referenced(n)===label ||
       Array.from(n.labels||[]).some(l=>l.textContent.trim()===label)));
    // Shared labels are common on adjacent sign-in and registration forms. Do not
    // use presentation order, proximity, or a random username as a tie breaker.
    if(hits.length<2 || !['login','signup'].includes(spec.purpose) ||
       !hits.every(n=>n.type==='password' && n.form &&
        tagged(n,'new-password')!==tagged(n,'current-password')))return hits;
    return hits.filter(n=>tagged(n,spec.purpose==='signup'?'new-password':'current-password'));
  };
  const fields=spec.fields?spec.fields.map(f=>f.field):spec.confirmation?[spec.field,spec.confirmation]:[spec.field];
  const nodes=fields.map(label=>{const all=byName(label);return all.length===1?all[0]:null});
  const first=nodes[0];
  if(!first || nodes.some(n=>!n || n.form!==first.form) || new Set(nodes).size!==fields.length) return null;
  const form=first.form;
  // Only the isolated world retains pre-filled values and select option values.
  // The private UI gets the labels of empty fields in the current document order.
  const order=()=>nodes.slice().sort((a,b)=>a===b?0:a.compareDocumentPosition(b)&4?-1:1);
  const original=spec.fields && order();
  const before=spec.fields && nodes.map(n=>n.value);
  const choices=n=>Array.from(n.options||[]).filter(o=>o.value&&!o.matches(':disabled')&&!o.hidden);
  const shape=n=>({type:n.type,required:n.required||n.getAttribute('aria-required')==='true',
    autocomplete:n.autocomplete,choices:choices(n).map(o=>[o.label,o.value])});
  const shapes=spec.fields && nodes.map(shape);
  let pending; // Order of the first private form, not the set left after autofill.
  const endpoint=form?.action;
  // A form can reuse the same labelled nodes for different POST parameters.
  const formKeys=form && nodes.map(n=>n.name);
  // A submitter can override a POST form, even from outside it via form=.
  // form.elements omits image inputs. Bind destinations, not button order or text.
  const boundRoutes=new WeakMap();
  const routes=(bind=false)=>{
    const paths=new Set([endpoint]);
    for(const n of document.querySelectorAll('button,input')){
      if(n.form!==form || !['submit','image'].includes(n.type))continue;
      const method=n.hasAttribute('formmethod')?n.formMethod:'post';
      if(method==='dialog')continue;
      if(method!=='post')return null;
      let path=endpoint;
      if(n.hasAttribute('formaction')){
        const url=new URL(n.formAction,href);
        if(url.origin!==spec.origin)return null;
        path=url.href;
        paths.add(path);
      }
      // The form may already offer both URLs. One button cannot silently
      // switch to its sibling's action while the owner is answering.
      if(bind)boundRoutes.set(n,path);
      else if(boundRoutes.has(n) && boundRoutes.get(n)!==path)return null;
    }
    return paths;
  };
  const declared=form && routes(true);
  if(form && !declared)return null;
  const error=()=>!!form && nodes.some(n=>n.getAttribute('aria-invalid')==='true') &&
    Array.from(form.querySelectorAll('[role=alert]')).some(n=>visible(n)&&n.textContent.trim().length);
  let wrote=false, hadError=false, hadAccountText=false;
  const safe=()=>{
    if(location.href!==href || document.prerendering)return false;
    if(form && (!form.isConnected || form.action!==endpoint || new URL(endpoint,href).origin!==spec.origin ||
        form.method.toLowerCase()!=='post'))return false;
    if(form){
      const current=routes();
      if(!current || current.size!==declared.size || [...current].some(path=>!declared.has(path)))return false;
    }
    const associated=Array.from(document.querySelectorAll('input')).filter(n=>n.form===form);
    if(!spec.fields && spec.purpose==='signup' && !spec.confirmation &&
       (!form || !tagged(first,'new-password') ||
        associated.some(n=>n!==first && n.type==='password' && visible(n))))return false;
    const layers=surfaces(document);
    if(layers.nestedPrivate)return false;
    if(layers.blocked){
      const modal=layers.front();
      if(!modal || !modal.matches('dialog[open],[role=dialog],[aria-modal=true]') ||
         !nodes.every(n=>modal.contains(n)))return false;
    }
    if(spec.project) {
       const projects=Array.from(document.querySelectorAll('h1,h2,[role=heading]')).filter(n=>visible(n)
                          && n.innerText.trim()===spec.project);
       const accounts=layers.accounts().filter(n=>layers.visible(n)&&visible(n));
       if(projects.length!==1 || accounts.length!==1 || accounts[0].innerText.trim()!==spec.account)return false;
    } else if(spec.account) {
       const accounts=associated.filter(n=>tagged(n,'username')||n.type==='email');
       if(accounts.length && (accounts.length!==1 || (accounts[0].value!==spec.account &&
          !(spec.fields && nodes.includes(accounts[0]) && accounts[0].value===''))))return false;
       if(!accounts.length || spec.kind==='otp' || spec.fields?.some(item=>item.kind==='otp')) {
         // A stale (often hidden) username cannot override a changed challenge.
         const current=layers.accounts().filter(n=>n!==accounts[0]&&layers.visible(n)&&visible(n));
         if(current.length>1 || (!current.length && (!accounts.length || hadAccountText)) ||
            (current.length && current[0].innerText.trim()!==spec.account))return false;
         hadAccountText=!!current.length;
       } else if(spec.purpose==='login' || spec.purpose==='signup') {
         // A two-step form may retain the previous username after an account switch.
         // Bind the displayed recipient as well, but not a neighbouring form's account.
         let shown=false;
         for(const n of layers.accounts()){
           if(n===accounts[0] || n.control===accounts[0] || !layers.visible(n) || !visible(n) ||
              (layers.inside(n,'form') && !layers.encloses(form,n)))continue;
           const name=n.innerText?.trim();
           if(!name)continue;
           if(name!==spec.account)return false;
           shown=true;
         }
         if(hadAccountText && !shown)return false;
         hadAccountText=shown;
       }
    }
    if(spec.fields && order().some((n,i)=>n!==original[i]))return false;
    return nodes.every((n,i)=>{
       const same=byName(fields[i]);
       if(!n.isConnected || n.ownerDocument!==document || same.length!==1 || same[0]!==n ||
          n.form!==form || (formKeys && n.name!==formKeys[i]) ||
          n.matches(':disabled') || n.readOnly || !visible(n)) return false;
       const box=n.getBoundingClientRect();
       if(!box.width || !box.height || document.elementFromPoint(box.x+box.width/2,box.y+box.height/2)!==n)return false;
       if(spec.fields){
         if((before[i]!=='' && n.value!==before[i]) || JSON.stringify(shape(n))!==JSON.stringify(shapes[i]))return false;
         // Once occupied, never treat this node as blank again on this request.
         before[i]=n.value;
       }
       const kind=spec.fields?spec.fields[i].kind:spec.kind;
       if(kind==='otp') return tagged(n,'one-time-code') && ['text','tel','password'].includes(n.type);
       if(spec.fields && n.type!=='password'){
         return kind!=='password' && !tagged(n,'one-time-code') &&
           ['text','email','tel','url','number','textarea','select-one'].includes(n.type);
       }
       if(!['login','signup'].includes(spec.purpose) && ['text','textarea'].includes(n.type))
         return !['one-time-code','new-password','current-password','username'].some(t=>tagged(n,t));
       if(n.type!=='password' || tagged(n,'one-time-code'))return false;
       if(spec.purpose==='signup')return !tagged(n,'current-password');
       return !tagged(n,'new-password');
    });
  };
  return {invoke(mode,value) {
    if(mode==='rejected')return wrote && !hadError && location.href===href && form?.isConnected &&
        nodes.every(n=>n.isConnected&&n.form===form) && error();
    if(wrote || !safe())return false;
    // Only the isolated binder can distinguish an already filled login.
    // Never return the value, infer its source or authorize a write over it.
    if(spec.fields && mode==='fields'){
      const empty=original.filter(n=>n.value==='');
      pending??=empty;
      return empty.map(n=>{
        const i=nodes.indexOf(n), {type,required,choices}=shapes[i];
        return {...spec.fields[i],type,required,choices:choices.map(([label])=>label)};
      });
    }
    if(!spec.fields && nodes.some(n=>n.value!=='')){
      return mode==='apply' && value===undefined && spec.purpose==='login' ? 'already_filled' : false;
    }
    if(mode==='length'){
      const max=Math.min(128,...nodes.map(n=>n.maxLength<0?128:n.maxLength));
      const min=Math.max(12,...nodes.map(n=>n.minLength));
      return min<=max?Math.min(max,Math.max(min,36)):0;
    }
    if(!spec.fields && (mode==='validate' || (mode==='apply' && value!==undefined && spec.purpose==='signup'))){
      const valid=nodes.every(n=>{
        const clone=n.cloneNode(false);
        clone.value=value;
        return clone.value===value && value.length>=n.minLength &&
          (n.maxLength<0 || value.length<=n.maxLength) && clone.validity.valid;
      });
      if(!valid || mode==='validate')return valid;
    }
    if(mode!=='apply')return false;
    if(value===undefined)return true;
    const writes=new Map();
    if(spec.fields){
      if(!pending||!Array.isArray(value)||value.length!==pending.length)return false;
      for(const [i,n] of pending.entries()){
        if(n.value!=='')continue;
        let v=value[i];
        const {required,type,choices}=shapes[nodes.indexOf(n)];
        if(!v&&!required)continue;
        if(type==='select-one')v=choices[Number(v)-1]?.[1];
        if(typeof v!=='string'||!v)return false;
        if(spec.account && (tagged(n,'username')||type==='email') && v!==spec.account)return false;
        const copy=n.cloneNode(true);
        copy.value=v;
        if(copy.value!==v || !copy.validity.valid || v.length<n.minLength ||
           (n.maxLength>=0 && v.length>n.maxLength))return false;
        writes.set(n,v);
      }
      if(!writes.size)return false;
    }else{
      if(typeof value!=='string'||!value.length || nodes.some(n=>n.maxLength>=0 && value.length>n.maxLength))return false;
      for(const n of nodes)writes.set(n,value);
    }
    wrote=true;
    hadError=error();
    // Track the actual nodes in the isolated document even if the site renames them.
    const filled=globalThis[Symbol.for('privateFields')]??=new WeakSet();
    for(const [n,v] of writes){
      filled.add(n);
      const proto=n instanceof HTMLSelectElement?HTMLSelectElement.prototype:
        n instanceof HTMLTextAreaElement?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto,'value').set.call(n,v);
    }
    let submitted=false;
    const record=event=>{if(event.target===form)submitted=true};
    if(form)document.addEventListener('submit',record,true);
    try {
      for(const [n,v] of writes) for(const name of ['input','change']){
        if(submitted)return true;
        if(!n.isConnected || n.form!==form || location.href!==href || n.value!==v)return false;
        n.dispatchEvent(new Event(name,{bubbles:true}));
      }
      return submitted || [...writes].every(([n,v])=>n.isConnected && n.value===v);
    } finally {
      if(form)document.removeEventListener('submit',record,true);
    }
  }};
}""")
