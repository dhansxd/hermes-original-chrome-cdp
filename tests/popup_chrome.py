"""V07, disposable Chrome. The two loopback origins are part of the test, not real accounts."""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import Handler, browser, server
from original_engine.continuity import wait_for
from original_engine.distribution import Distribution
from original_engine.panel import Panel
from original_engine.task import Identity, Task
from private_chrome import local_tls
from private_window import wait
from relay import CDPError


class Site(Handler):
    def html(self, page):
        body = ('<!doctype html>' + page).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/':
            return self.html(f"""<h1>Signed out</h1><button id="login">Sign in</button>
              <form action="/session" method="post"></form><script>
              const service={json.dumps(Site.service)};
              let active=null;
              document.querySelector('button').onclick=()=>{{
                active=window.open(service+'/choose','_blank','popup,width=400,height=370')
              }};
              addEventListener('message',e=>{{
                if(active && e.origin===service && e.source===active && e.data==='accept'){{
                    active=null;
                    document.querySelector('form').submit();
                }}
              }});
              </script>""")
        if self.path == '/member' and self.headers.get('Cookie') == 'demo=member':
            Site.members += 1
            return self.html('<h1>Overview</h1><span aria-label="Account">Test user</span>')
        self.send_error(404)

    def do_POST(self):
        if self.path != '/session' or self.headers.get('Origin') != Site.origin:
            return self.send_error(403)
        Site.issued += 1
        self.send_response(303)
        self.send_header('Set-Cookie', 'demo=member; Path=/member; HttpOnly; Secure; SameSite=Strict')
        self.send_header('Location', '/member')
        self.end_headers()


class Choice(Site):
    def do_GET(self):
        if self.path != '/choose':
            return self.send_error(404)
        self.html(f"""<h1>Overview</h1><span aria-label="Account">Test user</span>
         <button id="cancel" onclick="window.close()">Cancel</button>
         <button id="accept">Test user</button>
         <script>document.querySelector('#accept').onclick=()=>{{
           opener.postMessage('accept',{json.dumps(Site.origin)}); window.close();
         }};</script>""")

    def do_POST(self):
        self.send_error(405)


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        server(Choice, tls=tls) as service,
        server(Site, tls=tls) as origin,
        browser(local_cert_pin=pin) as lab,
    ):
        Site.origin, Site.service = origin, service
        Site.members = Site.issued = 0
        before = lab.pages()
        wire = lab.control

        def click(target, button):
            # External user of this disposable site only. No plugin action or password.
            sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
            try:
                expr = f'document.getElementById({json.dumps(button)})'

                def evaluate(source):
                    return wire.call(
                        'Runtime.evaluate', dict(expression=source, returnByValue=True, userGesture=True), sid
                    )['result'].get('value')

                wait(lambda: evaluate('!!' + expr))
                evaluate(expr + '.click()')
            finally:
                try:
                    wire.call('Target.detachFromTarget', dict(sessionId=sid))
                except CDPError as exc:
                    # The popup can have already closed and released this attachment.
                    if button == 'login' or 'No session with given id' not in str(exc):
                        raise
                    wait(lambda: target not in lab.pages())

        def window(target):
            return wire.call('Browser.getWindowForTarget', dict(targetId=target))['windowId']

        def task(relay, name):
            return Task(Identity(Path(folder), name, name, 'local', 'Default'), python, relay)

        with lab.task() as a, lab.task() as b, ThreadPoolExecutor(1) as pool:
            primary, peer = task(a, 'primary'), task(b, 'peer')
            try:
                other = peer.perform('open', url=origin)['target']
                target = primary.perform('open', url=origin)['target']
                wire.call('Target.activateTarget', dict(targetId=target))
                manual = wire.call('Target.createTarget', dict(url=origin, newWindow=False))['targetId']
                assert window(target) == window(manual) and window(target) != window(other)
                assert (
                    'openerId' not in wire.call('Target.getTargetInfo', dict(targetId=manual))['targetInfo']
                )
                proof = dict(origin=origin, account='Test user', expect='Overview', seconds=15)
                result = pool.submit(wait_for, primary, proof, interval=0.075)
                wait(lambda: primary.phase == 'observing')
                panel = Panel(primary, 'owner')
                for button in ('cancel', 'accept'):
                    click(target, 'login')
                    wait(lambda: len(a.owned_pages - {target}) == 1)
                    (child,) = a.owned_pages - {target}
                    assert child not in (manual, other)
                    assert window(child) != window(target)
                    wait(lambda: primary.observation_signal == 'child_pending')
                    view = panel.view()
                    assert view['attention'] == 'child_pending' and len(view['tabs']) == 2
                    assert not any(
                        k in json.dumps(view) for k in (manual, target, other, child, origin, service)
                    )
                    assert b.owned_pages == {other} and peer.perform('inspect')['target'] == other
                    assert not result.done() and not Site.issued
                    click(child, button)
                    wait(lambda: child not in lab.pages() and child not in a.owned_pages)
                    if button == 'cancel':
                        wait(lambda: primary.observation_signal == 'not_ready')
                        time.sleep(0.25)
                        assert not result.done() and Site.issued == Site.members == 0
                outcome = result.result(5)
                assert outcome['success'] and outcome['site_result'] == 'verified'
                assert outcome['submits'] == 0 and Site.issued == Site.members == 1
                assert primary.engine.target == target and a.owned_pages == {target}
                assert lab.pages() == before | {manual, target, other}
                assert panel.status == 'inactive'
            finally:
                primary.stop()
                peer.stop()
        assert lab.pages() == before | {manual}
        print(
            json.dumps(
                dict(
                    owned_popups=2,
                    closed_without_proof=1,
                    session_posts=Site.issued,
                    verified=1,
                    plugin_submits=0,
                    peer_isolated=True,
                    manual_same_window_preserved=True,
                    cleanup=True,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
