"""T25/T35: a local disposable Chrome disappears while editing, without pagehide.

The local form service stays up. No Hermes account, OS crash reporter, remote
access, real user profile or external network request. Only synthetic values.
"""

import json
import os
import secrets
import time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode

from channel_audit import check, file_scan, signatures
from isolated_chrome import browser
from private_chrome import local_tls
from private_window import edit_test_marker, no_old_edits, wait
from test_private_identity import PrivateIdentity
from viewport_chrome import settings

from original_engine.private import LocalForm, Request
from original_engine.telegram_private import MiniApp, verify


def attach(lab, target):
    wire = lab.control.call
    sid = wire('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']

    def js(source):
        response = wire('Runtime.evaluate', {'expression': source, 'returnByValue': True}, sid)
        return response.get('result', {}).get('value')

    return sid, js


def visible(js):
    return js("""document.readyState==='complete' && !document.hidden &&
        document.querySelector('form')?.hidden===false && !location.hash &&
        !localStorage.length && !sessionStorage.length""")


def check_closed(js):
    wait(
        lambda: js("""document.readyState==='complete' &&
        document.getElementById('scope')?.textContent.startsWith('Permintaan tidak tersedia')""")
    )
    assert js("""document.querySelector('form').hidden && !document.querySelector('input').value &&
        !document.querySelector('dl').textContent && !location.hash &&
        !localStorage.length && !sessionStorage.length""")


def run(channel, abrupt):
    with ExitStack() as stack:
        owner = PrivateIdentity()
        owner.setUp()
        stack.callback(owner.doCleanups)
        pem = Path(stack.enter_context(TemporaryDirectory())) / 'local.pem'
        _, pin = stack.enter_context(local_tls(export=pem))
        if channel == 'telegram':
            stack.enter_context(
                patch(
                    'original_engine.telegram_private.verify',
                    side_effect=lambda s, b, n: verify(s, b, n, public_key=owner.public),
                )
            )
            app = MiniApp(settings(pem))
            stack.callback(app.close)

        marker = secrets.token_urlsafe(26)
        delivered = []
        scans = []
        traces = []
        nav_traces = []
        launches = []
        observed = [marker]

        def form():
            req = Request(owner.d, lambda: owner.d, lambda *_: delivered.append(1))
            if channel == 'desktop':
                window = stack.enter_context(LocalForm(req))
                links = []
                window.open_private(links.append)
                launches.append(links[0].partition('#')[2])
                return req, links[0], lambda: window._access
            owner.start = start = app.launches.add(req)
            owner.now = int(time.time())
            signed = owner.launch()
            launches.append(parse_qs(signed)['signature'][0])
            link = app.origin + '/#' + urlencode({'tgWebAppData': signed})
            return req, link, lambda: app.launches.pending[start].session

        abandoned, link, access = form()
        origin = link.partition('#')[0]

        def scan(home):
            result = file_scan((home,), observed, spent={channel: launches})
            assert result['files_checked'] > 0 and not result['unreadable_files']
            scans.append(result['files_checked'])
            traces.append(result['spent_launch'][channel])

        def reopen(fresh):
            # The restored document must actually exist: an empty profile does not count.
            def restored():
                pages = fresh.control.call('Target.getTargets')['targetInfos']
                return [t['targetId'] for t in pages if t['type'] == 'page' and t['url'] == origin]

            wait(restored)
            (target,) = restored()
            sid, js = attach(fresh, target)
            check_closed(js)
            history = fresh.control.call('Page.getNavigationHistory', {}, sid)
            check(json.dumps(history), observed)
            nav_traces.append(any(needle in json.dumps(history).encode() for needle in signatures(launches)))
            assert abandoned.status == expected and not delivered
            wire = fresh.control.call
            retry = wire('Target.createTarget', {'url': link, 'newWindow': True})['targetId']
            _, retry_js = attach(fresh, retry)
            check_closed(retry_js)
            assert abandoned.status == expected and not delivered
            if abrupt:
                assert abandoned.receive('42', 'cancel') == 'cancelled'

            new, url, grant = form()
            pane = wire('Target.createTarget', {'url': url, 'newWindow': True})['targetId']
            _, new_js = attach(fresh, pane)
            wait(lambda: visible(new_js))
            assert grant() and grant() not in observed
            observed.append(grant())
            no_old_edits(new_js)
            new_js("document.querySelector('button[value=cancel]').click();void 0")
            wait(lambda: new.status == 'cancelled')

        expected = 'waiting' if abrupt else 'cancelled'
        with browser(
            initialized=True, local_cert_pin=pin, after_close=scan, recover=reopen, abrupt=abrupt
        ) as lab:
            (pane,) = lab.pages()
            sid, js = attach(lab, pane)
            lab.control.call('Page.navigate', {'url': link}, sid)
            wait(lambda: visible(js))
            assert access() and len(access()) >= 32
            observed.append(access())
            edit_test_marker(lab, sid, js, marker)
            # Allow Chrome to flush session snapshots while the field is still populated.
            time.sleep(3)
            assert visible(js) and js(f"document.querySelector('input').value.length==={len(marker)}")
            assert abandoned.status == 'waiting' and not delivered
            if not abrupt:
                js("document.querySelector('button[value=cancel]').click();void 0")
                wait(lambda: abandoned.status == 'cancelled' and js("document.querySelector('form').hidden"))
        assert len(scans) == 2 and len(observed) == 3 and not delivered
        return {
            'channel': channel,
            'exit': 'loss' if abrupt else 'cancel_close',
            'restored': 1,
            'replay_denied': 1,
            'fresh_empty': 1,
            'deliveries': 0,
            'scans': scans,
            'spent_launch': traces,
            'spent_in_history': nav_traces,
        }


if __name__ == '__main__':
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable host only')
    for kind in ('desktop', 'telegram'):
        for loss in (False, True):
            print(json.dumps(run(kind, loss)))
