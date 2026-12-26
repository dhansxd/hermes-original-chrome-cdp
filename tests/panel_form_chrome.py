"""V29/V45. Two concurrent forms; observe the intended Telegram navigation, never contact it."""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from urllib.parse import parse_qs, urlencode

from channel_audit import file_scan
from isolated_chrome import browser, server
from private_chrome import Page, local_tls
from private_window import wait
from telegram_gestures import Touch
from telegram_visibility import mini_lab, signal
from original_engine.distribution import Distribution
from original_engine.panel import Panel
from original_engine.private_session import prompt
from original_engine.task import Identity, Task


BUTTON = '[data-action=open_form]'


def run(runtime):
    python = Distribution(runtime).python()
    grants, signatures, notices, scan = [], [], [], {}

    def closed(home):
        if len(grants) == 2:
            scan.update(file_scan((home,), grants, spent={'telegram': signatures}))
            # DM ids are public, not signed launches. Count their traces separately.
            links = file_scan((home,), grants, spent={'telegram': notices})
            scan['public_notices'] = links['spent_launch']['telegram']

    with (TemporaryDirectory() as folder, local_tls() as (tls, pin), server(Page, tls=tls) as origin,
          browser(local_cert_pin=pin) as lab, lab.task() as first, lab.task() as second,
          mini_lab(after_close=closed, graceful=True) as (app, auth, phone), ThreadPoolExecutor(2) as workers):
        task, peer = [
            Task(Identity(Path(folder), '42', name, 'local', 'Default'), python, relay)
            for name, relay in [('first', first), ('second', second)]
        ]
        messages, release = Queue(), Event()

        def post(message):
            messages.put(message.splitlines()[-1])
            return SimpleNamespace(ok=True)

        def delayed(message):
            result = post(message)
            assert release.wait(8)
            return result

        def ask(current, send):
            spec = dict(origin=origin, purpose='document', kind='passphrase', field='Document passphrase')
            return prompt(current, '42', spec, lambda r: app.present(r, send))

        def signed(link, owner=42):
            auth.start = link.partition('?startapp=')[2]
            auth.now = int(time.time())
            return auth.launch(owner)

        wire = phone.control.call
        viewer = wire('Target.createTarget', dict(url='about:blank', newWindow=True))['targetId']
        sid = wire('Target.attachToTarget', dict(targetId=viewer, flatten=True))['sessionId']

        def js(expression):
            reply = wire('Runtime.evaluate', dict(expression=expression, returnByValue=True), sid)
            return reply['result'].get('value')

        try:
            target = task.perform('open', url=origin)['target']
            peer.perform('open', url=origin)
            panel = Panel(task, '42', revoke=app.launches.revoke)
            app.announce(panel, post)
            panel.announced = True
            start = signed(messages.get(timeout=2))
            signatures.append(parse_qs(start)['signature'][0])
            wire('Network.enable', {}, sid)
            wire('Network.setBlockedURLs', {'urls': ['https://t.me/*']}, sid)
            wire('Page.navigate', dict(url=app.origin + '/#' + urlencode({'tgWebAppData': start})), sid)
            wait(lambda: js("!!document.querySelector('[data-action=pause]')"))
            grants.append(app.launches.pending[auth.start].session)
            touch = Touch(wire, sid, js)
            # The test intercepts the navigation intent before any external connection.
            # The disposable Chrome process also denies non-loopback DNS.
            assert js("""window.attempts=[];
              navigation.addEventListener('navigate',e=>{
                e.preventDefault();attempts.push(e.destination.url);
              });true""")
            other = workers.submit(ask, peer, post)
            other_link = messages.get(timeout=4)
            pending = workers.submit(ask, task, delayed)
            link = messages.get(timeout=4)
            assert link != other_link
            notices.extend(item.partition('?startapp=')[2] for item in (link, other_link))
            wait(lambda: js("document.body.innerText.includes('Privat · disembunyikan')"))
            assert js(f"!document.querySelector('{BUTTON}')")
            release.set()
            ready = f"!!document.querySelector('{BUTTON}')"
            wait(lambda: js(ready))
            assert js("""document.body.innerText.includes('Menunggu input privat') &&
                !document.querySelector('canvas').width && document.querySelector('form').hidden &&
                !document.body.innerText.includes('Document passphrase')""")
            assert js("!document.querySelector('main').outerHTML.includes('startapp=')")
            assert 'form_link' not in panel.view()
            assert not app.launches.request(link.partition('?startapp=')[2])
            signal(js, False)
            assert not js(ready)
            signal(js, True)
            wait(lambda: js(ready))
            touch.tap(BUTTON)
            wait(lambda: js('attempts.length===1'))
            assert js('attempts[0]') == link
            assert task.pending.status == peer.pending.status == 'waiting'
            assert panel.controller.receive('42', 'preview', {'revision': panel.seq}) == 'hidden'
            # The DM link is not an input grant. A second device still needs a fresh
            # signed launch for this owner, and the first claim retires the shortcut.
            try:
                app.launches.claim(signed(link, 43))
            except ValueError:
                pass
            else:
                raise AssertionError('forwarded link accepted')
            touch.start(BUTTON)
            form = app.launches.claim(signed(link))['access']
            grants.append(form.partition('.')[2])
            touch.end()
            wait(lambda: js("document.body.innerText.includes('Formulir privat sudah dibuka')"))
            assert js(f"!document.querySelector('{BUTTON}')") and js(
                'attempts.length===1 && !localStorage.length && !sessionStorage.length'
            )
            assert app.launches.request(form) is task.pending
            assert task.engine.target == target and not other.done() and not pending.done()
            assert app.launches.request(form).receive('42', 'cancel') == 'cancelled'
            assert pending.result(timeout=5)['status'] == 'cancelled'
            assert app.launches.request(form) is None and not other.done()
            assert peer.pending.receive('42', 'cancel') == 'cancelled'
            assert other.result(timeout=5)['status'] == 'cancelled'
            wait(lambda: js("document.body.innerText.includes('Hasil belum terverifikasi')"))
            assert js(f"!document.querySelector('{BUTTON}')") and js('attempts.length===1')
            assert js("!performance.getEntriesByType('resource').some(e=>e.name.startsWith('https://t.me/'))")
            touch.tap('[data-action=stop]')
            wait(lambda: task.phase == 'stopped')
            assert not app.launches.pending and messages.empty()
            print(json.dumps(dict(tasks=2, exact_link=1, stale_opens=0, forwarded_denied=True,
                                  pending_forms_cancelled=2, navigation_intercepted=True)))
        finally:
            release.set()
            task.stop()
            peer.stop()
            wire('Target.closeTarget', {'targetId': viewer})
    assert scan['files_checked'] and not scan['unreadable_files']
    print(json.dumps(dict(grants=len(grants), **scan)))
    if scan['spent_launch']['telegram']['found']:
        print('V35: GAGAL (jejak pembuka panel uji)')


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
