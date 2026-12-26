"""V29/30/43: real form TTL, late descriptions and a clock change in a disposable tab."""

import json
import secrets
import time
from unittest.mock import patch

from channel_audit import file_scan
from private_redirect_chrome import endpoint
from private_window import edit_test_marker, wait
from telegram_visibility import CLEARED, SHOWN, mini_lab

from original_engine.private import Request


def exercise(app, identity, lab, client, case, markers):
    before = lab.pages()
    wire = lab.control.call
    tab = wire('Target.createTarget', {'url': 'about:blank', 'newWindow': True})['targetId']
    attempts, consumed = [], []
    marker = secrets.token_urlsafe(23)
    markers.append(marker)

    def accept(where, value, save):
        consumed.append(where == identity.d and value == marker and not save)
        return consumed[-1]

    try:
        sid = wire('Target.attachToTarget', {'targetId': tab, 'flatten': True})['sessionId']

        def js(source):
            reply = wire('Runtime.evaluate', {'expression': source, 'returnByValue': True}, sid)
            assert 'exceptionDetails' not in reply
            return reply['result'].get('value')

        request = Request(identity.d, lambda: identity.d, accept, ttl=4)
        deadline = request.deadline
        receive = request.receive

        def observe(owner, action, value=None):
            if action == 'use':
                attempts.append(time.monotonic() >= deadline)
            return receive(owner, action, value)

        with endpoint(app, identity, request, client) as (server, url):
            assert server.server_address[0] == '127.0.0.1'
            base = server.RequestHandlerClass

            class Delayed(base):
                def _reply(self, status, body='', nonce=None):
                    if status == 200 and not nonce and body.startswith('{'):
                        # Count the synthetic session grant separately from the launch URL.
                        grant = json.loads(body)['access'].rsplit('.', 1)[-1]
                        assert len(grant) >= 32
                        markers.append(grant)
                        if case in ('late', 'late_valid'):
                            # The server clock keeps advancing after the description is ready.
                            time.sleep(2)
                    return super()._reply(status, body, nonce)

            with (
                patch.object(server, 'RequestHandlerClass', Delayed),
                patch.object(request, 'receive', observe),
            ):
                wire('Page.navigate', {'url': url}, sid)
                wait(lambda: js(SHOWN))
                edit_test_marker(lab, sid, js, marker)
                assert request.deadline == deadline and request.status == 'waiting'
                if case in ('rollback', 'valid'):
                    # Change only this renderer's wall clock, never the system clock.
                    js('const wall=Date.now;Date.now=()=>wall()-60000;void 0')
                if case == 'late_valid':
                    # A response delay does not consume the final fraction twice.
                    time.sleep(max(0, deadline - 0.6 - time.monotonic()))
                    assert js(SHOWN) and request.status == 'waiting'
                if case in ('valid', 'late_valid'):
                    js("document.querySelector('[value=use]').click();void 0")
                    wait(lambda: request.done.is_set())
                    assert request.status == 'used' and attempts == [False] and consumed == [True]
                    assert js(CLEARED)
                    return True
                time.sleep(max(0, deadline + 0.15 - time.monotonic()))
                assert request.status == 'expired'
                erased = js(CLEARED)
                js("document.querySelector('[value=use]').click();void 0")
                wait(lambda: js(CLEARED))
                assert not consumed and request.deadline == deadline
                assert js('!localStorage.length && !sessionStorage.length')
                return bool(erased and not attempts)
    finally:
        wire('Target.closeTarget', {'targetId': tab})
        wait(lambda: lab.pages() == before)


def run():
    markers, scanned = [], {}

    def after_close(home):
        scanned.update(file_scan((home,), markers))

    with mini_lab(after_close=after_close, graceful=True) as (app, identity, lab):
        results = {
            client: {
                case: exercise(app, identity, lab, client, case, markers)
                for case in ('valid', 'rollback', 'late', 'late_valid')
            }
            for client in ('local', 'mini')
        }
        assert not app.launches.pending
    assert len(set(markers)) == len(markers) == 16
    assert scanned['files_checked'] and not scanned['unreadable_files']
    print(json.dumps({'cases': results, 'input_and_grant_markers': len(markers), **scanned}))
    assert all(all(values.values()) for values in results.values()), 'expired form not retired on time'


if __name__ == '__main__':
    run()
