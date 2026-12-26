"""Telegram lifecycle controls in a disposable Chrome against the real loopback Mini App.

The signer and native callback producer are test-only. No Telegram account, bot
network or installed browser profile. The document really stays visible while
the test driver changes the host application's visibility independently.
"""

import json
import secrets
import threading
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlencode

from isolated_chrome import browser
from private_chrome import local_tls
from private_window import covered, edit_test_marker, no_old_edits, wait
from test_private_identity import PrivateIdentity
from viewport_chrome import settings

from original_engine.private import Request
from original_engine.telegram_private import MiniApp, verify

MOBILE = 'window.Telegram?.WebView?.receiveEvent'
DESKTOP = 'window.TelegramGameProxy?.receiveEvent'
CLEARED = """document.querySelector('form').hidden &&
    document.querySelector('input').disabled && !document.querySelector('input').value &&
    !document.querySelector('dl').textContent && document.querySelector('time').hidden"""
SHOWN = """document.querySelector('form')?.hidden===false && !document.hidden"""


def signal(js, visible, receiver=MOBILE):
    js(f"{receiver}?.('visibility_changed',{{is_visible:{json.dumps(visible)}}});void 0")


def exercise(app, identity, lab, case):
    wire = lab.control.call
    tab = wire('Target.createTarget', {'url': 'about:blank', 'newWindow': True})['targetId']
    sid = wire('Target.attachToTarget', {'targetId': tab, 'flatten': True})['sessionId']
    gate = threading.Event()
    release = threading.Event()
    old, fresh = secrets.token_urlsafe(23), secrets.token_urlsafe(23)
    checks, delivered = [], []

    def current():
        checks.append(1)
        if case == 'late' and len(checks) == 2:
            gate.set()
            if not release.wait(5):
                return None
        if case == 'changed' and len(checks) > 1:
            return None
        return identity.d

    def accept(where, value, save):
        delivered.append(where == identity.d and value == fresh and not save)
        return delivered[-1]

    req = Request(identity.d, current, accept, ttl=40, allow_save=True)
    identity.start = app.launches.add(req)
    identity.now = int(time.time())

    def js(source):
        result = wire('Runtime.evaluate', {'expression': source, 'returnByValue': True}, sid)
        return result.get('result', {}).get('value')

    def launch():
        data = {'tgWebAppData': identity.launch(), 'tgWebAppPlatform': 'ios', 'tgWebAppVersion': '8.0'}
        args = urlencode({'tgWebAppStartParam': identity.start})
        wire('Page.navigate', {'url': app.origin + '/?' + args + '#' + urlencode(data)}, sid)

    try:
        if case == 'opening':
            describe = req.describe

            def delayed():
                gate.set()
                assert release.wait(5)
                return describe()

            req.describe = delayed
            launch()
            assert gate.wait(4)
            signal(js, False)
            release.set()
            wait(lambda: js("document.querySelector('#scope')?.textContent.includes('Memeriksa kembali')"))
            assert not checks and js(CLEARED)
            signal(js, True)
        else:
            launch()
        wait(lambda: js(SHOWN))
        assert js('!location.hash && !location.search')
        assert len(checks) == 1
        deadline = req.deadline
        edit_test_marker(lab, sid, js, old)
        receiver = DESKTOP if case == 'desktop' else MOBILE
        signal(js, False, receiver)
        assert js('!document.hidden') and js(CLEARED), 'host inactive but private input remained visible'
        signal(js, 'true', receiver)
        js(
            "window.postMessage(JSON.stringify({eventType:'visibility_changed',eventData:{is_visible:true}}),'*')"
        )
        js(
            "document.dispatchEvent(new Event('visibilitychange'));document.querySelector('[value=use]').click()"
        )
        assert len(checks) == 1 and js(CLEARED) and not delivered
        if case == 'overlap':
            with covered(lab, tab, sid, js, freeze=True):
                signal(js, True)
                assert js(CLEARED) and len(checks) == 1
        elif case == 'late':
            signal(js, True)
            assert gate.wait(4)
            signal(js, False)
            release.set()
            wait(lambda: not req._rechecking)
            time.sleep(0.15)
            assert js(CLEARED) and len(checks) == 2
            signal(js, True)
        elif case == 'expired':
            req.deadline = time.monotonic() - 1
            signal(js, True)
        else:
            signal(js, True, receiver)
        if case in ('expired', 'changed'):
            wait(lambda: req.done.is_set())
            assert req.status == ('expired' if case == 'expired' else 'destination_changed')
            assert js(CLEARED) and not delivered
            return
        wait(lambda: js(SHOWN))
        assert req.deadline == deadline and len(checks) == (3 if case == 'late' else 2)
        assert js('!localStorage.length && !sessionStorage.length')
        no_old_edits(js)
        edit_test_marker(lab, sid, js, fresh)
        signal(js, True, receiver)
        assert js(f"document.querySelector('input').value.length==={len(fresh)}")
        js("document.querySelector('[value=use]').click()")
        wait(lambda: req.done.is_set())
        assert req.status == 'used' and delivered == [True]
        assert req.receive('42', 'use', old) == 'inactive'
    finally:
        release.set()
        wire('Target.closeTarget', {'targetId': tab})
        app.launches.drop(identity.start)
        # Acknowledging close is not the same as retiring the window.
        wait(lambda: tab not in lab.pages())


@contextmanager
def mini_lab(*, after_close=None, graceful=False):
    with ExitStack() as stack:
        identity = PrivateIdentity()
        identity.setUp()
        stack.callback(identity.doCleanups)
        pem = Path(stack.enter_context(TemporaryDirectory())) / 'tls.pem'
        _, pin = stack.enter_context(local_tls(export=pem))
        app = MiniApp(settings(pem))
        stack.callback(app.close)
        lab = stack.enter_context(browser(local_cert_pin=pin, after_close=after_close, graceful=graceful))
        stack.enter_context(
            patch(
                'original_engine.telegram_private.verify',
                side_effect=lambda s, b, n: verify(s, b, n, public_key=identity.public),
            )
        )
        yield app, identity, lab


def run():
    with mini_lab() as (app, identity, lab):
        cases = ['mobile', 'desktop', 'overlap', 'late', 'changed', 'expired', 'opening']
        for case in cases:
            exercise(app, identity, lab, case)
        assert not app.launches.pending
        print(json.dumps({'cases': cases, 'new_values_only': 5, 'refused': 2, 'old_deliveries': 0}))


if __name__ == '__main__':
    run()
