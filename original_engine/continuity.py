"""Evidence-only waits. No resume from a timer, a click, or a prompt disappearing."""

import json
import time
from contextlib import contextmanager, suppress
from urllib.parse import urlsplit

from .harness import EngineError, SelectionRejected
from .dialog_events import dialog_events
from .private_session import PRIVATE_WORLD, private_page, same_destination, clear_protection
from .surfaces import with_surfaces


def page_status(task, relay, sid, spec):
    """No text, title, URL, document ID or field data may leave this boundary."""
    relay.check_device()
    if relay.closed or relay.disconnected:
        raise EngineError('relay_lost')
    if relay.dialog_sessions:
        return 'dialog_pending', None
    if task.popup():
        return 'child_pending', None
    target = task.engine.target
    if task.engine.surface.check(target):
        return 'dialog_pending', None
    if target not in relay.owned_pages:
        raise EngineError('target_lost')

    def call(method, params=None):
        return relay.wire.call(method, params or {}, sid, timeout=2)

    frame = call('Page.getFrameTree')['frameTree']['frame']
    world = call('Page.createIsolatedWorld', dict(frameId=frame['id'], worldName=PRIVATE_WORLD))
    if task._private_binding:
        labels = task._private_binding.labels + tuple(spec.get('protectedLabels', ()))
        spec = dict(spec, protectedLabels=labels)
    reply = call(
        'Runtime.evaluate',
        dict(
            expression='(' + _PROOF + ')(' + json.dumps(spec) + ')',
            contextId=world['executionContextId'],
            returnByValue=True,
            timeout=1200,
        ),
    )
    status = reply['result'].get('value')
    if status not in (
        'verified',
        'ambiguous',
        'wrong_origin',
        'dialog_pending',
        'verification_pending',
        'not_ready',
        'account_mismatch',
    ):
        raise EngineError('verification_unavailable')
    if status == 'verified':
        current = call('Page.getFrameTree')['frameTree']['frame']
        if (frame['id'], frame['loaderId']) != (current['id'], current['loaderId']):
            return 'not_ready', None
    return status, (frame['id'], frame['loaderId'])


MAX_WAIT = 600


def bound_wait(spec, limit):
    if limit is None:
        limit = MAX_WAIT
    if type(limit) is not int or not 1 <= limit <= MAX_WAIT:
        raise EngineError('invalid_wait_limit')
    validate_proof(spec)
    return dict(spec, seconds=min(limit, spec.get('seconds', MAX_WAIT)))


def validate_proof(spec):
    if (
        not isinstance(spec, dict)
        or set(spec) - {'origin', 'expect', 'account', 'seconds'}
        or not all(
            isinstance(k, str) and k.isprintable() and k.strip() and len(k) <= 180
            for k in (spec.get('origin'), spec.get('expect'), spec.get('account', '-'))
        )
        or type(spec.get('seconds', MAX_WAIT)) is not int
        or not 1 <= spec.get('seconds', MAX_WAIT) <= MAX_WAIT
    ):
        raise EngineError('invalid_wait')
    parsed = urlsplit(spec['origin'])
    if (
        not parsed.hostname
        or parsed.username is not None
        or spec['origin'] != 'https://' + parsed.netloc
        or not parsed.netloc.isascii()
        or '\\' in parsed.netloc
    ):
        raise EngineError('invalid_wait')


@contextmanager
def public_observer(task):
    """Reserve the agent's turn, not the user's view or the CLI connection."""
    with task.writer():
        target, relay = task.engine.target, task.engine.relay
        if not target:
            raise EngineError('open_site_first')
        if task.router.decisions.pending:
            raise EngineError('dialog_outcome_pending')
        epoch = task.pause_epoch
        sid = None
        try:
            task.engine._check(target)
            if relay.private_phase or relay.private_residue or relay.dialog_sessions:
                raise EngineError('private_unavailable')
            if target not in relay.owned_pages:
                raise EngineError('target_lost')
            sid = relay.wire.call('Target.attachToTarget', dict(targetId=target, flatten=True), timeout=2)['sessionId']
            # The relay tracks modal events for this attachment outside its CLI clients.
            with relay.lock:
                relay.private_observer = sid
            relay.wire.call('Page.enable', {}, sid, timeout=2)
            yield relay, sid, target
        except EngineError as error:
            # A read-only wait can lose its popup before attach or while polling.
            # Keep explicit inspection of the live opener possible, never select it here.
            with task._state, relay.lock:
                if (str(error) == 'target_lost' and task._phase in ('active', 'unconfirmed')
                        and epoch == task.pause_epoch and task.engine.target == target
                        and task.engine.relay is relay and not relay.closed and not relay.disconnected
                        and not relay.dialog_sessions and not relay.private_phase and not relay.private_residue
                        and not task._private_binding and not task.pending
                        and not task.router.outstanding and not task.router.decisions.pending
                        and task._surviving_opener(target)):
                    task._phase = 'active'
                    raise SelectionRejected('target_lost') from error
            raise
        finally:
            if sid is not None:
                with suppress(Exception):
                    relay.wire.call('Target.detachFromTarget', dict(sessionId=sid), timeout=2)
                with relay.lock:
                    relay.private_observer = None
                    relay.dialog_sessions.discard(sid)


def wait_for(task, spec, *, announce=None, interval=0.35):
    validate_proof(spec)
    held = task._private_binding is not None
    scope = private_page(task, destination=spec, recheck=True) if held else public_observer(task)
    with scope as (relay, sid, target), dialog_events(relay) as wake:
        epoch = task.pause_epoch
        try:
            result = observe_attached(task, relay, sid, spec, announce=announce, interval=interval, wake=wake)
            # A public tab can disappear between the last poll and the final ownership check.
            if (not held and result['status'] == 'unconfirmed' and task.engine.target == target
                    and target not in relay.owned_pages):
                raise EngineError('target_lost')
        except EngineError as error:
            # Losing a public read is not an uncertain write. Release the observer
            # before recovering the page; the requested site proof still failed.
            with task._state:
                if (str(error) not in ('target_lost', 'relay_lost') or held or task._private_binding
                        or task._phase != 'unconfirmed' or epoch != task.pause_epoch or task.pending
                        or task.identity.device != 'local' or relay.closed or relay.private_residue
                        or not relay.window_key or relay.manual_window or relay.dialog_sessions
                        or task.engine.target != target or target not in task._navigation
                        or task.router.outstanding or task.router.decisions.pending):
                    raise
                task._phase = 'active'
            return dict(success=False, executor='independent', status='unconfirmed', site_result='unconfirmed',
                        error=str(error), interrupted_target=target, submits=0)
        if not held and result['status'] == 'expired':
            with task._state:
                if task._phase == 'unconfirmed' and not task._private_binding:
                    task._expired_public_wait = target
        return result


def observe_attached(task, relay, sid, spec, *, announce=None, interval=0.35, rejected=None, wake=None):
    """Stay on the same attachment throughout the observation, including private verification."""
    with task._state:
        if task.phase != 'active' and not (task.phase == 'unconfirmed' and task._private_binding):
            raise EngineError('task_cancelled')
        target = task.engine.target
        if not same_destination(task, target, spec):
            raise EngineError('private_destination_changed')
        deadline = task.clock() + spec.get('seconds', MAX_WAIT)
        task.observation_end = deadline
        task.observation_signal = None
        task._phase = 'observing'
    last = None
    notified = False
    status = 'expired'
    try:
        while task.clock() < deadline:
            with task._state:
                phase, epoch = task.phase, task.pause_epoch
            if phase == 'paused':
                last = None
            elif phase != 'observing':
                status = phase
                break
            else:
                try:
                    state, doc = page_status(task, relay, sid, spec)
                    if state == 'verification_pending' and rejected and rejected():
                        state = 'site_rejected'
                except EngineError:
                    raise
                except Exception:
                    # A navigation may invalidate the context while it is being queried.
                    # Never treat it as proof or run any page action.
                    state, doc = 'not_ready', None
                with task._state:
                    # Pause invalidates the entire in-flight observation, not just
                    # positive evidence. Recheck the current account before deciding.
                    if task._phase != 'observing' or task.pause_epoch != epoch:
                        last = None
                        continue
                    task.observation_signal = (
                        state
                        if state in ('dialog_pending', 'child_pending', 'verification_pending', 'not_ready')
                        else None
                    )
                    if state in ('wrong_origin', 'account_mismatch', 'ambiguous'):
                        status = state
                        break
                if state in ('verified', 'site_rejected'):
                    sample = (state, doc, epoch)
                    if not doc or last != sample:
                        last = sample
                    elif task.popup():
                        last = None
                    elif not task.engine.surface.check(task.engine.target):
                        relay.check_device()
                        with task._state, relay.lock:
                            if relay.closed or relay.disconnected:
                                raise EngineError('relay_lost')
                            if (
                                not relay.dialog_sessions
                                and task.clock() < deadline
                                and task._phase == 'observing'
                                and task.pause_epoch == epoch
                            ):
                                status = state
                                break
                        last = None
                    else:
                        last = sample
                else:
                    last = None
                    if not notified and announce:
                        notified = True
                        announce(state)
            # A Chrome event can wake a pending check, never shorten the two proof samples.
            delay = min(interval, max(0, deadline - task.clock()))
            if wake and phase == 'observing' and state in ('dialog_pending', 'verification_pending', 'not_ready'):
                wake(delay)
            else:
                time.sleep(delay)
    except EngineError as error:
        # Stop commits the terminal phase before closing the relay. A poll already
        # in flight can see that close before the next iteration sees the phase.
        if str(error) != 'relay_lost' or task.phase != 'stopped':
            raise
    finally:
        with task._state, relay.lock:
            task.observation_end = None
            task.observation_signal = None
            if task._phase == 'observing':
                if status == 'verified' and (
                    task.pause_epoch != epoch
                    or relay.dialog_sessions
                    or relay.disconnected
                    or relay.closed
                    or task.engine.relay is not relay
                    or task.engine.target != target
                    or target not in relay.owned_pages
                    or relay.owned_pages - (task._tabs or {target})
                    or not same_destination(task, target, spec)
                    or task.clock() >= deadline
                ):
                    status = 'unconfirmed'
                if status == 'verified' and task._private_binding:
                    clear_protection(task, relay)
                task._phase = 'active' if status == 'verified' else 'unconfirmed'
            else:
                if task._phase == 'paused' and task._prior == 'observing':
                    task._prior = None
                    task._phase = 'unconfirmed'
                    status = 'expired' if task.clock() >= deadline else 'unconfirmed'
                else:
                    status = task._phase
    return dict(
        success=status == 'verified',
        executor='independent',
        status=status,
        site_result=status,
        notified=notified,
        submits=0,
    )


_PROOF = with_surfaces(r"""spec=>{
 if(location.origin!==spec.origin || self!==top)return 'wrong_origin';
 if(document.readyState!=='complete'||document.prerendering)return 'not_ready';
 const visible=s=>[...document.querySelectorAll(s)].filter(n=>{
    if(!n.checkVisibility({opacityProperty:true,visibilityProperty:true}) ||
        n.closest('[inert],[hidden],[aria-hidden=true]'))return false;
    const b=n.getBoundingClientRect();return b.width>0&&b.height>0;
 });
 const layers=__SURFACES__(document);
 if(layers.blocked)return 'dialog_pending';
 if(layers.privateControls())return 'verification_pending';
 // Check the filled nodes and replacements rendered under the same field labels.
 if(spec.protectedLabels && layers.across('input,textarea,select').some(n=>n.value.length &&
   (globalThis[Symbol.for('privateFields')]?.has(n) || spec.protectedLabels.includes(n.getAttribute('aria-label')) ||
    spec.protectedLabels.includes(layers.referenced(n)) ||
    [...(n.labels||[])].some(label=>spec.protectedLabels.includes(label.textContent.trim())))))
   return 'verification_pending';
 if(layers.across(layers.privateInputs).some(n=>n.value.length))
    return 'verification_pending';
 const hits=visible('h1,h2,h3,h4,h5,h6,[role=heading],[role=status]').filter(n=>
    !n.closest('form,[contenteditable=true]') && n.innerText.trim()===spec.expect);
 // Some sites expose the signed-in identity only on their account menu.
 // Require that exact expected menu and still verify the unique account below.
 if(!hits.length && spec.account){
    const menus=layers.accounts();
    for(const n of visible(':is(button,[role=button]):is([aria-haspopup=menu],[aria-haspopup=true])')){
      if(!n.closest('form,[contenteditable=true]') && menus.includes(n) &&
         (n.getAttribute('aria-label')===spec.expect || n.innerText.trim()===spec.expect))hits.push(n);
    }
 }
 if(hits.length!==1)return hits.length?'ambiguous':'not_ready';
 const box=hits[0].getBoundingClientRect();
 if(!hits[0].contains(document.elementFromPoint(box.x+box.width/2,box.y+box.height/2)))return 'not_ready';
 if(spec.account){
    const matches=layers.accounts().filter(n=>{
      if(!layers.visible(n))return false;
      const b=n.getBoundingClientRect();
      return b.width>0&&b.height>0;
    });
    if(matches.length!==1||matches[0].innerText.trim()!==spec.account)return 'account_mismatch';
 }
 return 'verified';
}""")
