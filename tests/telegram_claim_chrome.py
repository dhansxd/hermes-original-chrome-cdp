"""V29/V30/V35: late Mini App access over loopback HTTPS with real elapsed time."""

import json
import secrets
import threading
import time
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode

from channel_audit import file_scan
from private_window import edit_test_marker, wait
from telegram_visibility import CLEARED, SHOWN, mini_lab
from original_engine.private import Request


def exercise(app, identity, lab, case, markers, launches):
    gate, release = threading.Event(), threading.Event()
    wire = lab.control.call
    tabs, deliveries = [], []
    marker = secrets.token_urlsafe(24)

    def consume(destination, value, save):
        deliveries.append(destination == identity.d and value == marker and not save)
        return deliveries[-1]

    request = Request(identity.d, lambda: identity.d, consume, ttl=2 if case == 'expiry' else 130)
    identity.start = app.launches.add(request)
    item = app.launches.pending[identity.start]
    deadline = request.deadline
    describe = request.describe

    def delayed():
        details = describe()
        if not gate.is_set():
            gate.set()
            if not release.wait(8):
                raise TimeoutError
        return details

    def open_view():
        tab = wire('Target.createTarget', dict(url='about:blank', newWindow=True))['targetId']
        tabs.append(tab)
        sid = wire('Target.attachToTarget', dict(targetId=tab, flatten=True))['sessionId']
        identity.now = int(time.time())
        signed = identity.launch(query_id=secrets.token_urlsafe(16))
        launches.append(parse_qs(signed)['signature'][0])
        address = app.origin + '/#' + urlencode({'tgWebAppData': signed})
        if case == 'age' and len(tabs) == 1:
            # Open just before the existing limit. Neither clock nor auth_date
            # is replaced; only the preparation of the HTTP reply is delayed.
            time.sleep(max(0, identity.now + 87 - time.time()))
        wire('Page.navigate', dict(url=address), sid)

        def js(source):
            reply = wire('Runtime.evaluate', dict(expression=source, returnByValue=True), sid)
            return reply.get('result', {}).get('value')

        return sid, js

    try:
        with patch.object(request, 'describe', delayed):
            _, first = open_view()
            assert gate.wait(4) and first(CLEARED)
            if case == 'age':
                assert time.time() - identity.now < 90
                time.sleep(max(0, identity.now + 90.15 - time.time()))
                assert time.time() - identity.now > 90 and request.status == 'waiting'
            elif case == 'expiry':
                assert time.monotonic() < deadline
                time.sleep(max(0, deadline + 0.1 - time.monotonic()))
                assert request.status == 'expired'
            elif case == 'cancel':
                assert request.receive('42', 'cancel') == 'cancelled'
            else:
                assert case == 'competing'
                sid, current = open_view()
                wait(lambda: current(SHOWN))
            release.set()
            wait(lambda: first("document.querySelector('#scope')?.textContent.includes('tidak tersedia')"))
            assert first(CLEARED) and not deliveries
            assert first('!location.hash && !localStorage.length && !sessionStorage.length')
            if case != 'competing':
                assert item.session is None
            if case == 'age':
                sid, current = open_view()
                wait(lambda: current(SHOWN))
            if case in ('age', 'competing'):
                assert item.session and request.deadline == deadline and current(SHOWN)
                markers.extend([item.session, marker])
                edit_test_marker(lab, sid, current, marker)
                current("document.querySelector('[value=use]').click()")
                wait(request.done.is_set)
                assert deliveries == [True] and request.status == 'used'
                assert request.receive('42', 'use', marker) == 'inactive'
                assert current(CLEARED)
            else:
                assert not deliveries and not item.session
        print(json.dumps(dict(case=case, views=len(tabs), first_hidden=True,
                              status=request.status, deliveries=len(deliveries))), flush=True)
    finally:
        release.set()
        app.launches.drop(identity.start)
        for tab in tabs:
            wire('Target.closeTarget', dict(targetId=tab))


def run():
    markers, launches, audit = [], [], {}

    def closed(home):
        if markers:
            audit.update(file_scan((home,), markers, spent={'telegram': launches}))

    with mini_lab(after_close=closed, graceful=True) as (app, identity, lab):
        before = lab.pages()
        for case in ('age', 'expiry', 'cancel', 'competing'):
            exercise(app, identity, lab, case, markers, launches)
            wait(lambda: lab.pages() == before)
            assert not app.launches.pending
    assert len(markers) == 4 and len(launches) == 6
    assert audit['files_checked'] and not audit['unreadable_files']
    print(json.dumps(audit))


if __name__ == '__main__':
    run()
