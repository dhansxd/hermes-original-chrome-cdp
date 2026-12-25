"""Evidence-only waits. No resume from a timer, a click, or a prompt disappearing."""

import json
import time
from urllib.parse import urlsplit

from .harness import EngineError
from .private_session import private_page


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
    if target not in relay.owned_pages:
        raise EngineError('target_lost')

    def call(method, params=None):
        return relay.wire.call(method, params or {}, sid, timeout=2)

    frame = call('Page.getFrameTree')['frameTree']['frame']
    world = call('Page.createIsolatedWorld', dict(frameId=frame['id']))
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
    return status, (frame['id'], frame['loaderId'])


def wait_for(task, spec, *, announce=None, interval=0.35):
    if (
        not isinstance(spec, dict)
        or set(spec) - {'origin', 'expect', 'account', 'seconds'}
        or not all(
            isinstance(k, str) and k.isprintable() and k.strip() and len(k) <= 180
            for k in (spec.get('origin'), spec.get('expect'), spec.get('account', '-'))
        )
        or type(spec.get('seconds', 90)) is not int
        or not 1 <= spec.get('seconds', 90) <= 300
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
    with private_page(task) as (relay, sid, target):
        with task._state:
            if task.phase != 'active':
                raise EngineError('task_cancelled')
            task._phase = 'observing'
        last = None
        notified = False
        status = 'expired'
        deadline = task.clock() + spec.get('seconds', 90)
        try:
            while task.clock() < deadline:
                phase = task.phase
                if phase == 'paused':
                    last = None
                elif phase != 'observing':
                    status = phase
                    break
                else:
                    try:
                        state, doc = page_status(task, relay, sid, spec)
                    except EngineError:
                        raise
                    except Exception:
                        # A navigation may invalidate the context while it is being queried.
                        # Never treat it as proof or run any page action.
                        state, doc = 'not_ready', None
                    if state in ('wrong_origin', 'account_mismatch', 'ambiguous'):
                        status = state
                        break
                    if state == 'verified':
                        if last == doc and doc and task.clock() < deadline and not task.popup():
                            status = 'verified'
                            break
                        last = doc
                    else:
                        last = None
                        if not notified and announce:
                            notified = True
                            announce(state)
                time.sleep(min(interval, max(0, deadline - task.clock())))
        finally:
            with task._state:
                if task._phase == 'observing':
                    task._phase = 'active' if status == 'verified' else 'unconfirmed'
                else:
                    if task._phase == 'paused':
                        task._prior = 'unconfirmed'
                    status = task._phase
        return dict(
            success=status == 'verified',
            executor='independent',
            status=status,
            site_result=status,
            notified=notified,
            submits=0,
        )


_PROOF = r"""spec=>{
 if(location.origin!==spec.origin || self!==top)return 'wrong_origin';
 if(document.readyState!=='complete'||document.prerendering)return 'not_ready';
 const visible=s=>[...document.querySelectorAll(s)].filter(n=>{
    if(!n.checkVisibility({opacityProperty:true,visibilityProperty:true}) ||
        n.closest('[inert],[hidden],[aria-hidden=true]'))return false;
    const b=n.getBoundingClientRect();return b.width>0&&b.height>0;
 });
 if(visible('dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true]').length)return 'dialog_pending';
 if(visible('input[type=password],input[autocomplete=one-time-code],iframe[src*="captcha" i],iframe[title*="challenge" i]').length)
    return 'verification_pending';
 const hits=visible('h1,h2,h3,h4,h5,h6,[role=heading],[role=status]').filter(n=>
    !n.closest('form,[contenteditable=true]') && n.innerText.trim()===spec.expect);
 if(hits.length!==1)return hits.length?'ambiguous':'not_ready';
 const box=hits[0].getBoundingClientRect();
 if(!hits[0].contains(document.elementFromPoint(box.x+box.width/2,box.y+box.height/2)))return 'not_ready';
 if(spec.account){
    const matches=visible('[aria-label="Account"],[aria-label="Akun"]');
    if(matches.length!==1||matches[0].innerText.trim()!==spec.account)return 'account_mismatch';
 }
 return 'verified';
}"""
