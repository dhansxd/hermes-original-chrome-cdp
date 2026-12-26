"""Check the private surface in real disposable Chrome, outside the agent's relay."""

import json
import secrets
import threading
import time
from contextlib import contextmanager

from isolated_chrome import browser
from original_engine.private import Destination, LocalForm, Request


def wait(predicate):
    deadline = time.monotonic() + 4
    while not predicate():
        if time.monotonic() > deadline:
            raise AssertionError('private window did not reach expected state')
        time.sleep(0.03)


def edit_test_marker(lab, sid, js, marker):
    """Exercise the disposable loopback form's real editor, not a .value assignment."""
    assert js("""(()=>{
        const field=document.querySelector('form:not([hidden]) input[type=password]:enabled');
        if(location.hostname!=='127.0.0.1'||!field||field.value)return false;
        window.edits=0;
        field.addEventListener('input', e=>{if(e.isTrusted)edits++});
        field.focus();
        return document.activeElement===field;
    })()""")
    lab.control.call('Input.insertText', dict(text=marker), sid)
    assert js(f'edits===1 && document.activeElement.value.length==={len(marker)}')


def no_old_edits(js):
    # No strings leave the browser. A blank initial value does not prove
    # that the editing history was discarded after the previous step.
    assert js("""(()=>{
        const f=document.querySelector('input'); f.focus();
        if(document.activeElement!==f||f.value.length)return false;
        for(const op of ['undo','redo','undo','undo','redo','redo']){
          document.execCommand(op);
          if(f.value.length)return false;
        }
        return true;
    })()"""), 'abandoned edit restored'


@contextmanager
def covered(lab, pane, sid, js, *, freeze=False):
    """Use a real tab transition in the disposable Chrome, not an injected visibility event."""
    wire = lab.control.call
    before = lab.pages()
    wire('Target.activateTarget', dict(targetId=pane))
    wait(lambda: js('!document.hidden'))
    js("""window.sawCover=window.sawFreeze=window.sawResume=window.sawReturn=false;
          document.addEventListener('visibilitychange',e=>{
             if(!e.isTrusted)return;
             if(document.hidden)sawCover=true;
             else if(sawCover)sawReturn=true;
          });
          document.addEventListener('resume',e=>{if(e.isTrusted&&sawFreeze)sawResume=true});
          document.addEventListener('freeze',e=>{if(e.isTrusted)sawFreeze=true});void 0""")
    wire(
        'Runtime.evaluate',
        dict(
            expression="window.open('about:blank#private-cover','_blank','noopener');void 0", userGesture=True
        ),
        sid,
    )
    wait(lambda: len(lab.pages() - before) == 1)
    (cover,) = lab.pages() - before
    try:
        wire('Target.activateTarget', dict(targetId=cover))
        wait(lambda: js('document.hidden && sawCover'))
        assert js("""document.querySelector('form').hidden && document.querySelector('input').disabled &&
            !document.querySelector('input').value && document.querySelector('dl').hidden &&
            !document.querySelector('dl').textContent && document.querySelector('time').hidden &&
            !location.hash && !localStorage.length && !sessionStorage.length""")
        if freeze:
            wire('Page.setWebLifecycleState', dict(state='frozen'), sid)
        yield
    finally:
        if freeze:
            wire('Page.setWebLifecycleState', dict(state='active'), sid)
        wire('Target.closeTarget', dict(targetId=cover))
        wire('Target.activateTarget', dict(targetId=pane))
    wait(lambda: js('!document.hidden && sawReturn'))
    if freeze:
        assert js('sawFreeze && sawResume')


def delayed_return(lab, channel, case):
    """A late initial description or first return must never unhide the wrong form."""
    d = Destination('owner', 'task', 'test', channel, 'doc', 'https://app.example', 'verification', 'otp')
    started, release = threading.Event(), threading.Event()
    checks, accepted = [], []
    old, fresh = secrets.token_urlsafe(18), secrets.token_urlsafe(18)

    def current():
        checks.append(True)
        if case == 'second_return' and len(checks) > 1:
            if len(checks) != 2:
                return None
            started.set()
            release.wait(6)
        return d

    def consume(context, value, save):
        accepted.append(context == d and value == fresh and not save)
        return accepted[-1]

    req = Request(d, current, consume, ttl=90)
    if case == 'late_description':
        describe = req.describe

        def delayed():
            payload = describe()
            started.set()
            release.wait(6)
            return payload

        req.describe = delayed
    with LocalForm(req) as form:
        links = []
        form.open_private(links.append)
        wire = lab.control.call
        pane = wire('Target.createTarget', dict(url=links.pop(), newWindow=True))['targetId']
        sid = wire('Target.attachToTarget', dict(targetId=pane, flatten=True))['sessionId']

        def js(source):
            return wire('Runtime.evaluate', dict(expression=source, returnByValue=True), sid)['result'].get(
                'value'
            )

        try:
            if case == 'late_description':
                assert started.wait(3)
            else:
                wait(lambda: js("document.querySelector('form')?.hidden===false"))
                assert len(checks) == 1
                edit_test_marker(lab, sid, js, old)
            with covered(lab, pane, sid, js, freeze=case == 'expire'):
                if case == 'late_description':
                    assert req.receive('owner', 'cancel') == 'cancelled'
                elif case == 'expire':
                    req.deadline = time.monotonic() - 1
                if case != 'expire':
                    js("""window.shown=0;
                       new MutationObserver(rows=>{if(rows.some(r=>r.oldValue===null||!r.target.hidden))shown++})
                       .observe(document.querySelector('form'),{attributes:true,attributeFilter:['hidden'],attributeOldValue:true});
                       void 0""")
            if case == 'second_return':
                assert started.wait(3)
                with covered(lab, pane, sid, js):
                    assert req.status == 'waiting' and len(checks) == 2
            release.set()
            if case == 'fresh':
                wait(lambda: js("!document.querySelector('form').hidden"))
                assert js("!document.querySelector('input').value && shown===1")
                no_old_edits(js)
                js(
                    "document.querySelector('input').value="
                    + json.dumps(fresh)
                    + ";document.querySelector('[value=use]').click()"
                )
                assert req.done.wait(3) and req.status == 'used' and accepted == [True]
                assert len(checks) == 3
            else:
                expected, text = {
                    'late_description': ('cancelled', 'Permintaan sudah berakhir'),
                    'second_return': ('destination_changed', 'Tujuan berubah'),
                    'expire': ('expired', 'Waktu habis'),
                }[case]
                wait(lambda: js('document.body.innerText.includes(' + json.dumps(text) + ')'))
                assert req.status == expected and not accepted
                assert js("""document.querySelector('form').hidden && !document.querySelector('input').value &&
                    !document.querySelector('dl').textContent && !window.shown""")
            assert req.receive('owner', 'use', old) == 'inactive'
        finally:
            release.set()
            wire('Target.closeTarget', dict(targetId=pane))


def duplicate_window(lab, original):
    """The address used by the opener must stop working before the first form is ready."""
    d = Destination('owner', 'task', 'test', 'target', 'doc', 'https://app.example', 'verification', 'otp')
    req = Request(d, lambda: d, lambda *_: False)
    wire = lab.control.call
    with LocalForm(req) as form:
        links, pages = [], []
        form.open_private(links.append)

        def open_pane():
            target = wire('Target.createTarget', dict(url=links[0], newWindow=True))['targetId']
            pages.append(target)
            sid = wire('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']

            def js(expr):
                return wire('Runtime.evaluate', dict(expression=expr, returnByValue=True), sid)['result'].get(
                    'value'
                )

            wait(
                lambda: js("""!!document.querySelector('form') && (!document.querySelector('form').hidden ||
                document.querySelector('#scope').textContent.includes('tidak tersedia'))""")
            )
            return js

        try:
            first = open_pane()
            assert first("!document.querySelector('form').hidden && !location.hash")
            second = open_pane()
            assert second("document.querySelector('form').hidden"), (
                'duplicate link opened a second active form'
            )
            assert second("""!location.hash && !document.querySelector('dl').textContent &&
                          document.querySelector('input').disabled && !document.querySelector('input').value""")
            assert not original.intersection(pages)
            wire('Target.closeTarget', dict(targetId=pages.pop()))
            wire('Target.activateTarget', dict(targetId=pages[0]))
            wait(lambda: first("!document.hidden && !document.querySelector('form').hidden"))
            assert req.status == 'waiting'
            first("document.querySelector('[value=cancel]').click()")
            assert req.done.wait(3) and req.status == 'cancelled'
        finally:
            for pane in pages:
                wire('Target.closeTarget', dict(targetId=pane))


def run():
    with browser() as lab, lab.task() as session:
        session._start()
        original = set(session.owned_pages)
        duplicate_window(lab, original)
        for case in ('late_description', 'second_return', 'expire', 'fresh'):
            delayed_return(lab, session.initial_target, case)
        d = Destination(
            'owner',
            'task',
            'default',
            session.initial_target,
            'doc',
            'https://app.example',
            'signup',
            'password',
        )
        for action in ('use', 'save', 'stored', 'generate', 'cancel', 'close'):
            marker = secrets.token_urlsafe(18)
            request = Request(
                d,
                lambda: d,
                lambda context, value, save: value == marker and save == (action == 'save'),
                label='signup',
                allow_save=True,
                choose=lambda context, choice: choice == action,
            )
            with LocalForm(request) as form:
                handles = []
                form.open_private(
                    lambda link: handles.append(
                        lab.control.call('Target.createTarget', dict(url=link, newWindow=True))['targetId']
                    )
                )
                target = handles[0]
                attached = lab.control.call('Target.attachToTarget', dict(targetId=target, flatten=True))

                def js(source):
                    result = lab.control.call(
                        'Runtime.evaluate', dict(expression=source, returnByValue=True), attached['sessionId']
                    )
                    return result.get('result', {}).get('value')

                wait(lambda: js("document.querySelector('form')?.hidden===false"))
                assert js("location.hash==='' && document.querySelector('input').type==='password'")
                assert {t['targetId'] for t in session._inventory()} == original
                # Synthetic value only in this test instrument, never an application tool argument.
                js("document.querySelector('input').value=" + json.dumps(marker) + ';void(0)')
                if action != 'close':
                    js("document.querySelector('[value=" + action + "]').click()")
                    wait(lambda: request.done.is_set())
                    assert js(
                        "document.querySelector('input').value==='' && !localStorage.length && !sessionStorage.length"
                    )
                lab.control.call('Target.closeTarget', dict(targetId=target))
                wait(lambda: request.done.is_set())
                assert request.status == ('cancelled' if action in ('cancel', 'close') else 'used')
        print(
            json.dumps(
                dict(
                    used=True,
                    save=True,
                    stored=True,
                    generate=True,
                    cancelled=True,
                    closed=True,
                    agent_visibility=False,
                    protected_returns=4,
                    duplicate_window_denied=True,
                )
            )
        )


if __name__ == '__main__':
    run()
