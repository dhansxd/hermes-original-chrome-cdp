"""Opt-in V35/V45. Real isolated HTTPS pages and owner UI, synthetic Telegram identity."""

import base64
import json
import os
import secrets
import socket
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from urllib.parse import urlencode
from unittest.mock import patch

from isolated_chrome import Handler, browser, server
from private_chrome import local_tls
from private_window import wait
from test_private_identity import PrivateIdentity
from original_engine.channels import Channels
from original_engine.distribution import Distribution
from original_engine.task import Identity, Task
from original_engine.private_session import private_page
from original_engine.preview import LABELS
from original_engine.telegram_private import verify


class Page(Handler):
    marker = secrets.token_hex(22)

    def do_GET(self):
        body = f"""<!doctype html><title>{self.marker}</title>
        <style>body{{font:20px sans-serif;margin:0}}header{{padding:20px}}
        main{{padding:32px}}button{{padding:12px 28px}}p{{width:75%}}</style>
        <header><a href="/{self.marker}">Beranda</a></header>
        <main><h1>Laporan</h1><p>{self.marker}</p><p>Catatan bebas</p>
        <button>Detail</button> <button>{self.marker}</button>
        <button disabled>Berikutnya</button></main>
        <script>Element.prototype.getBoundingClientRect=()=>{{throw Error("page world")}}</script>""".encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def settings(pem):
    with socket.socket() as port:
        port.bind(('127.0.0.1', 0))
        origin = 'https://127.0.0.1:' + str(port.getsockname()[1])
    return dict(
        bot_id='123456',
        bot_username='test_bot',
        owner_id='42',
        origin=origin,
        listen='127.0.0.1',
        certificate=str(pem),
        private_key=str(pem),
    )


def check_updates(task, panel, chosen, slot, js, site, sibling):
    """Delay healthy HTTPS replies, not the state changes in Chrome."""
    control = panel.controller
    receive = control.receive
    original = task.engine.target
    canvas = "!!document.querySelector('canvas').width"
    caption = "document.querySelector('figcaption').textContent"
    fresh, waiting, release = (threading.Event() for _ in range(3))
    deliveries = []

    def hold(who, action, params=None):
        response = receive(who, action, params)
        if action == 'preview' and response != 'hidden':
            deliveries.append(time.monotonic())
            if len(deliveries) == 1:
                fresh.set()
            elif len(deliveries) == 2:
                waiting.set()
                release.wait(2)
            else:
                # No later good frame may accidentally satisfy the assertion.
                return 'hidden'
        return response

    with patch.object(control, 'receive', side_effect=hold):
        try:
            assert fresh.wait(3) and waiting.wait(3)
            assert js(canvas) and js(caption).endswith(site)
            wait(lambda: not js(canvas))
            assert time.monotonic() - deliveries[1] < 1.1, 'previous frame too old'
            release.set()
            until = time.monotonic() + 0.4
            while time.monotonic() < until and not js(canvas):
                time.sleep(0.01)
            assert js(canvas) and len(deliveries) == 2, 'expired frame discarded a newer preview'
        finally:
            release.set()

    fresh.clear()
    waiting.clear()
    release.clear()
    deliveries.clear()
    with patch.object(control, 'receive', side_effect=hold):
        try:
            assert fresh.wait(3)
            assert task.perform('inspect', target=chosen)['target'] == chosen
            assert waiting.wait(3)
            assert js(
                "document.querySelector('button.selected')?.textContent.startsWith('Tab " + str(slot) + "')"
            )
            assert not js(canvas) and site not in js(caption), 'previous tab displayed under new selection'
        finally:
            release.set()
        wait(lambda: js(canvas) and js(caption).endswith(sibling))
    assert task.perform('inspect', target=original)['target'] == original
    wait(lambda: js(canvas) and js(caption).endswith(site))


def run(runtime):
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable test environment required')
    with TemporaryDirectory() as folder:
        root = Path(folder)
        pem = root / 'endpoint.pem'
        auth = PrivateIdentity()
        auth.setUp()
        notices = []
        context = dict(platform='telegram', actor='42', chat_id='42', chat_type='dm')
        with (
            local_tls(export=pem) as (tls, pin),
            browser(local_cert_pin=pin) as lab,
            browser(local_cert_pin=pin) as phone,
            server(Page, tls=tls) as site,
            server(Page, tls=tls) as sibling,
            lab.task() as first,
            lab.task() as other,
            patch(
                'original_engine.telegram_private.verify',
                side_effect=lambda s, b, n: verify(s, b, n, public_key=auth.public),
            ),
        ):
            config = settings(pem)
            channels = Channels(lambda: config, lambda text: notices.append(text) or SimpleNamespace(ok=True))
            python = Distribution(runtime).python()
            task = Task(Identity(root, 'chat', 'a', 'local', 'Default'), python, first)
            peer = Task(Identity(root, 'peer', 'b', 'local', 'Default'), python, other)
            wire = phone.control
            unrelated = lab.pages()
            viewer = None
            try:
                peer.perform('open', url=sibling + '/peer')
                task.perform('open', url=site + '/' + Page.marker)
                assert channels.monitor(task, **context)['status'] == 'monitor_sent'
                assert channels.monitor(task, **context)['status'] == 'monitor_active'
                assert len(notices) == 1 and Page.marker not in notices[0]
                panel = task.panel
                for i in range(4):
                    task.perform('new_tab', url=(sibling if i == 0 else site) + '/tab/' + str(i))
                target = task.engine.target
                assert target == panel.target and len(first.owned_pages) == 5
                (chosen,) = [t for t in first.owned_pages if task._origins.get(t) == sibling]
                slot = next(t['slot'] for t in panel.view()['tabs'] if panel.slots[chosen] == t['slot'])
                viewer = wire.call('Target.createTarget', dict(url='about:blank', newWindow=True))['targetId']
                sid = wire.call('Target.attachToTarget', dict(targetId=viewer, flatten=True))['sessionId']
                wire.call(
                    'Emulation.setDeviceMetricsOverride',
                    dict(width=390, height=844, deviceScaleFactor=1, mobile=True),
                    sid,
                )

                def js(source):
                    response = wire.call('Runtime.evaluate', dict(expression=source, returnByValue=True), sid)
                    return response['result'].get('value')

                def change(source):
                    attached = lab.control.call('Target.attachToTarget', dict(targetId=chosen, flatten=True))[
                        'sessionId'
                    ]
                    try:
                        reply = lab.control.call(
                            'Runtime.evaluate', dict(expression=source, userGesture=True), attached
                        )
                        assert 'exceptionDetails' not in reply
                    finally:
                        lab.control.call('Target.detachFromTarget', dict(sessionId=attached))

                auth.start = notices[0].split('=')[-1]
                auth.now = int(time.time())
                wire.call(
                    'Page.navigate',
                    dict(url=config['origin'] + '/#' + urlencode({'tgWebAppData': auth.launch()})),
                    sid,
                )
                shown = "!!document.querySelector('canvas')?.width"
                wait(lambda: js(shown))
                assert js("document.querySelectorAll('[data-action=select]').length") == 5
                assert js('document.querySelector("figcaption").textContent').endswith(site)
                check_updates(task, panel, chosen, slot, js, site, sibling)
                js(f"document.querySelectorAll('[data-action=select]')[{slot - 1}].click()")
                wait(lambda: panel.selected == slot and js(shown))
                assert js('document.querySelector("figcaption").textContent').endswith(sibling)
                assert task.engine.target == target and not first.owned_pages & (
                    unrelated | other.owned_pages | {viewer}
                )
                controller = panel.controller

                def frame():
                    value = controller.receive('42', 'preview', dict(revision=panel.seq))
                    assert not any(
                        raw in value
                        for raw in (Page.marker, chosen, target, peer.engine.target, 'Catatan', '/tab/')
                    )
                    return value

                image = json.loads(frame())
                assert image['site'] == sibling and any(
                    item[5] == LABELS.index('Laporan') for item in image['boxes']
                )
                assert any(item[6] == 1 for item in image['boxes']) and not js(
                    'document.body.innerText.includes("Catatan")'
                )
                assert js("document.querySelector('canvas').width") == 900
                assert js(
                    'document.documentElement.scrollWidth<=innerWidth && !localStorage.length && !sessionStorage.length'
                )

                def inspect_ui(tag):
                    if os.getenv('OC_VIEW_AUDIT') == 'yes':
                        # Only the synthetic test Mini App, never a task or desktop screenshot.
                        assert js('location.origin') == config['origin']
                        path = Path.home() / ('view-' + tag + '.png')
                        with path.open('xb') as out:
                            out.write(base64.b64decode(wire.call('Page.captureScreenshot', {}, sid)['data']))

                inspect_ui('layout')
                change(
                    "document.querySelector('h1').textContent='Ringkasan';document.querySelector('button').disabled=true"
                )
                changed = json.loads(frame())
                assert any(b[5] == LABELS.index('Ringkasan') for b in changed['boxes']) and image != changed
                assert sum(b[6] == 1 for b in changed['boxes']) == 2
                with private_page(task):
                    assert frame() == 'hidden'
                    try:
                        wait(
                            lambda: (
                                not js(shown)
                                and js('document.body.innerText.includes("Privat · disembunyikan")')
                            )
                        )
                    except AssertionError:
                        print(
                            dict(
                                private=panel.view()['private'],
                                canvas=js(shown),
                                visible=js('!document.hidden'),
                                connected=js('document.body.innerText.includes("Terhubung")'),
                            )
                        )
                        inspect_ui('failed')
                        raise
                    inspect_ui('private')
                    assert task.engine.target == target
                wait(lambda: js(shown))
                for html in (
                    '<input type=password>',
                    '<textarea>' + Page.marker + '</textarea>',
                    '<iframe></iframe>',
                    '<dialog open>Pending</dialog>',
                    '<input autocomplete=one-time-code>',
                ):
                    change('document.body.insertAdjacentHTML("beforeend",' + json.dumps(html) + ')')
                    assert frame() == 'hidden'
                    change('document.body.lastElementChild.remove()')
                wait(lambda: frame() != 'hidden')
                change("window.open('/popup','_blank','popup')")
                wait(lambda: len(first.owned_pages) == 6)
                assert frame() == 'hidden'
                wait(
                    lambda: (
                        not js(shown) and js("document.querySelectorAll('[data-action=select]').length===6")
                    )
                )
                (popup,) = first.owned_pages - task._tabs
                lab.control.call('Target.closeTarget', dict(targetId=popup))
                wait(lambda: js(shown))
                # A delayed status POST must not swallow the user's Pause or
                # overwrite the fresh paused status when it finally arrives.
                seen = threading.Event()
                release = threading.Event()
                receive = controller.receive

                def delay(who, action, params=None):
                    response = receive(who, action, params)
                    if action == 'status' and not seen.is_set():
                        seen.set()
                        release.wait(3)
                    return response

                with patch.object(controller, 'receive', side_effect=delay):
                    try:
                        assert seen.wait(3)
                        js("document.querySelector('[data-action=pause]').click()")
                        until = time.monotonic() + 1
                        while task.phase != 'paused' and time.monotonic() < until:
                            time.sleep(0.02)
                        assert task.phase == 'paused'
                    finally:
                        release.set()
                wait(lambda: task.phase == 'paused' and js(shown))
                assert js("!!document.querySelector('[data-action=resume]')")
                assert task.engine.target == target
                lab.control.call('Target.closeTarget', dict(targetId=chosen))
                wait(lambda: not js(shown) and js("document.body.innerText.includes('Tab pilihan ditutup')"))
                assert frame() == 'hidden' and task.engine.target == target and task.phase == 'paused'
                assert js('document.querySelectorAll("button.selected").length') == 0
                js("document.querySelector('[data-action=select]').click()")
                wait(lambda: js(shown))
                assert task.engine.target == target
                # Hard disconnect, no browser offline event. The stale canvas must clear on its own.
                app = channels._app
                app._server.shutdown()
                wait(lambda: not js(shown))
                assert task.phase == 'paused'
                assert not js('document.body.innerText.includes(' + json.dumps(Page.marker) + ')')
                task.stop()
                assert not app.launches.pending and panel.closed and frame() == 'hidden'
                assert peer.perform('inspect')['success'] and unrelated <= lab.pages()
                print(
                    json.dumps(
                        dict(
                            owned_tabs=5,
                            tasks=2,
                            updates=1,
                            protected_documents=5,
                            private_phase=1,
                            popups=1,
                            lost_selection=1,
                            stale_cleared=True,
                            expired_while_refreshing=True,
                            previous_tab_cleared=True,
                            disconnected_phase='paused',
                            pause_during_poll=True,
                            notices=len(notices),
                            private_markers=0,
                        )
                    )
                )
            finally:
                channels.close()
                task.stop()
                peer.stop()
                if viewer and viewer in phone.pages():
                    wire.call('Target.closeTarget', dict(targetId=viewer))


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
