"""Check rebinding, independent host visibility and delayed claims in a reused test WebView.

Uses one disposable Chrome tab per case. Only the signer and the native visibility
callback producer are synthetic. Count actual HTTP document loads separately from
browser history persistence: switching in place does not erase a URL the host saw.
"""

import json
import secrets
import threading
import time
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode

from channel_audit import file_scan
from private_window import edit_test_marker, no_old_edits, wait
from telegram_visibility import CLEARED, SHOWN, mini_lab, signal

from original_engine.private import Request
from original_engine.telegram_private import MiniHandler


def exercise(app, identity, lab, case, markers, signatures):
    wire = lab.control.call
    tab = wire('Target.createTarget', {'url': 'about:blank', 'newWindow': True})['targetId']
    sid = wire('Target.attachToTarget', {'targetId': tab, 'flatten': True})['sessionId']
    starts, checks, delivered, loads = [], [], [], []
    stale, fresh = secrets.token_urlsafe(23), secrets.token_urlsafe(23)
    gate, release = threading.Event(), threading.Event()
    reply, get = MiniHandler._reply, MiniHandler.do_GET

    def count(handler):
        if handler.path.partition('?')[0] == '/':
            loads.append(1)
        return get(handler)

    def delay(handler, status, body='', nonce=None):
        if status == 200 and not nonce and '"access"' in body:
            markers.append(json.loads(body)['access'].split('.')[1])
            if case == 'late' and not gate.is_set():
                gate.set()
                assert release.wait(8)
        return reply(handler, status, body, nonce)

    def js(source):
        result = wire('Runtime.evaluate', {'expression': source, 'returnByValue': True}, sid)
        return result.get('result', {}).get('value')

    def launch(label, invalid=''):
        def current():
            checks.append(label)
            return identity.d

        def accept(where, value, save):
            delivered.append(label == 'second' and value == fresh and where == identity.d and not save)
            return delivered[-1]

        req = Request(identity.d, current, accept, ttl=40)
        identity.start = app.launches.add(req)
        starts.append(identity.start)
        identity.now = int(time.time())
        signed = identity.launch()
        signatures.append(parse_qs(signed)['signature'][0])
        params = [('tgWebAppData', signed), ('tgWebAppStartParam', identity.start)]
        path = '/'
        if invalid == 'query':
            path += '?' + urlencode({'tgWebAppStartParam': secrets.token_urlsafe(18)})
        elif invalid == 'fragment':
            params[1] = ('tgWebAppStartParam', secrets.token_urlsafe(18))
        elif invalid == 'double_data':
            params.append(params[0])
        elif invalid == 'double_start':
            params.append(params[1])
        elif invalid == 'double_query':
            path += '?' + urlencode([params[1], params[1]])
        elif label == 'first':
            path += '?' + urlencode([params[1]])
        if case == 'rapid_swap' and label == 'second':
            # Queue two real fragment changes before either event can run.
            # The old button cannot submit between navigation and hashchange.
            assert js(
                "location.assign('/#');window.pendingChange=location.href.endsWith('#');"
                "oldButton.click();location.hash=" + json.dumps(urlencode(params)) + ";window.pendingChange"
            ), 'empty navigation not observed'
        else:
            wire('Page.navigate', {'url': app.origin + path + '#' + urlencode(params)}, sid)
        return req

    try:
        with patch.object(MiniHandler, 'do_GET', count), patch.object(MiniHandler, '_reply', delay):
            if case not in ('parked', 'late', 'swap', 'history_error', 'ambiguous_swap', 'empty_swap', 'rapid_swap'):
                invalid = launch('invalid', case)
                wait(
                    lambda: js(
                        "!location.hash && !location.search && (document.querySelector('#scope')?.textContent.includes('tidak tersedia') || ("
                        + SHOWN
                        + '))'
                    )
                )
                assert not app.launches.pending[starts[0]].session, (
                    'ambiguous launch claimed a private request'
                )
                assert js(CLEARED) and not checks and not delivered and invalid.status == 'waiting'
                return
            first = launch('first')
            if case == 'late':
                assert gate.wait(4)
            else:
                wait(lambda: js(SHOWN))
                edit_test_marker(lab, sid, js, stale)
                markers.append(stale)
            assert js("window.firstDocument=true;window.oldButton=document.querySelector('[value=use]');true")
            if case == 'parked':
                signal(js, False)
                assert js(CLEARED)
            if case == 'empty_swap':
                js("addEventListener('hashchange',()=>window.emptySeen=true,{once:true})")
                wire('Page.navigate', {'url': app.origin + '/#'}, sid)
                wait(lambda: js('window.emptySeen'))
                assert js('window.firstDocument && !location.hash') and len(loads) == 1
                assert js(CLEARED) and js('!oldButton.isConnected'), 'old form survived empty launch'
                wait(lambda: first.status == 'cancelled')
                assert js("document.querySelector('#scope').textContent.includes('tidak tersedia')")
                assert not delivered
            if case in ('history_error', 'ambiguous_swap'):
                if case == 'history_error':
                    js("history.replaceState=()=>{throw new DOMException('refused','SecurityError')};void 0")
                second = launch('second', 'fragment' if case == 'ambiguous_swap' else '')
                wait(lambda: first.status == 'cancelled')
                assert js('window.firstDocument && !oldButton.isConnected') and js(CLEARED)
                assert js("document.querySelector('#scope').textContent.includes('tidak tersedia')")
                assert checks == ['first'] and not app.launches.pending[starts[1]].session
                assert second.status == 'waiting' and not delivered
                return
            second = launch('second')
            wait(lambda: app.launches.pending[starts[1]].session)
            release.set()
            wait(lambda: first.status == 'cancelled')
            assert js('window.firstDocument && !location.hash && !location.search') and len(loads) == 1, (
                'reloaded signed launch'
            )
            if case == 'parked':
                wait(
                    lambda: js("document.querySelector('#scope')?.textContent.includes('Memeriksa kembali')")
                )
                assert js(CLEARED) and checks == ['first']
                signal(js, True)
            wait(lambda: js(SHOWN))
            assert checks == (['second'] if case == 'late' else ['first', 'second'])
            assert js('!oldButton.isConnected && !localStorage.length && !sessionStorage.length')
            no_old_edits(js)
            edit_test_marker(lab, sid, js, fresh)
            markers.append(fresh)
            js('oldButton.click()')
            assert second.status == 'waiting' and not delivered
            js("document.querySelector('[value=use]').click()")
            wait(second.done.is_set)
            assert second.status == 'used' and delivered == [True] and first.status == 'cancelled'
    finally:
        release.set()
        wire('Target.closeTarget', {'targetId': tab})
        for start in starts:
            app.launches.drop(start)


def run():
    markers, signatures, scan = [], [], {}

    def inspect(home):
        if markers:
            scan.update(file_scan((home,), markers, spent={'telegram': signatures}))
            # Some links were never claimed. They were revoked before scanning.
            scan['revoked_or_spent'] = scan.pop('spent_launch')['telegram']

    with mini_lab(after_close=inspect) as (app, identity, lab):
        cases = [
            'parked',
            'late',
            'swap',
            'history_error',
            'ambiguous_swap',
            'empty_swap',
            'rapid_swap',
            'query',
            'fragment',
            'double_data',
            'double_start',
            'double_query',
        ]
        for case in cases:
            exercise(app, identity, lab, case, markers, signatures)
        assert not app.launches.pending
    assert scan['files_checked'] and not scan['unreadable_files']
    print(json.dumps(dict(cases=cases, input_and_grant_markers=len(markers), **scan)))


if __name__ == '__main__':
    run()
