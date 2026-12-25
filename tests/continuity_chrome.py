"""Read-only verification and owner progress in two actual, non-personal Chrome tasks."""

import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from isolated_chrome import Handler, browser, server
from private_chrome import local_tls
from original_engine.task import Identity, Task
from original_engine.harness import EngineError
from original_engine.continuity import page_status, wait_for
from unittest.mock import patch
from original_engine.distribution import Distribution
from original_engine.panel import Panel
from original_engine.receipt import Creation, provision
from original_engine.vault import Vault
from test_receipt import Issuer, Store
from dataclasses import replace


class Page(Handler):
    def do_GET(self):
        body = b'<!doctype html><title>Private label</title><p aria-label="Account">Example</p>'
        if self.path == '/cookies':
            body += b"""<dialog open aria-label="Cookies"><button onclick="this.closest('dialog').remove();
              document.querySelector('h1').innerText='Preference saved'">Only necessary</button></dialog><h1></h1>"""
        elif self.path == '/complete':
            body += b'<h1>Done</h1>'
        else:
            body += b'<dialog open>Cookie options</dialog><h1>Pending</h1>'
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as space,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Page, tls=tls) as origin,
    ):

        def new(name, relay):
            return Task(Identity(Path(space), name, name, 'local', 'Default'), python, relay)

        with lab.task() as a, lab.task() as b, ThreadPoolExecutor(1) as pool:
            primary, peer = new('primary', a), new('peer', b)

            def test_input(expr):
                client = lab.control
                sid = client.call(
                    'Target.attachToTarget', dict(targetId=primary.engine.target, flatten=True)
                )['sessionId']
                try:
                    client.call('Runtime.evaluate', dict(expression=expr, userGesture=True), sid)
                finally:
                    client.call('Target.detachFromTarget', dict(sessionId=sid))

            try:
                peer.perform('open', url=origin + '/cookies')
                intent = dict(
                    origin=origin,
                    area='Cookies',
                    action='dialog.choose',
                    label='Only necessary',
                    expect='Preference saved',
                )
                assert peer.perform('act', intent=intent)['status'] == 'dialog_needs_decision'
                peer.router.dialog_preferences = {
                    origin: {'Cookies': dict(button=intent['label'], expect=intent['expect'])}
                }
                assert (
                    peer.perform('act', intent=dict(intent, label='All'))['status'] == 'dialog_needs_decision'
                )
                assert peer.perform('act', intent=intent)['status'] == 'verified'
                assert peer.perform('act', intent=intent)['status'] == 'verified'
                peer.perform('open', url=origin + '/complete')
                for i in range(5):
                    primary.perform('new_tab' if i else 'open', url=origin + ('/complete' if i < 4 else ''))
                target = primary.engine.target
                panel = Panel(primary, 'owner')
                try:
                    Panel(primary, 'owner')
                except EngineError as e:
                    assert str(e) == 'controller_busy'
                else:
                    raise AssertionError('parallel controllers')
                assert panel.receive('other', 'status') == 'not_authorized'
                view = panel.receive('owner', 'status')
                assert len(json.loads(view)['tabs']) == 5 and not any(
                    item in view for item in (target, peer.engine.target, 'Private label', origin)
                )

                def control(action, seq, **kwargs):
                    return panel.receive('owner', action, dict(revision=seq, **kwargs))

                assert control('select', 0, slot=1) == 'selected' and primary.engine.target == target

                def denied(status, action, **args):
                    try:
                        primary.perform(action, **args)
                    except EngineError as exc:
                        assert str(exc) == status, str(exc)
                    else:
                        raise AssertionError('action should have waited')

                denied('dialog_pending', 'open', url=origin + '/complete')
                test_input("window.open('/complete','_blank','popup')")
                deadline = time.monotonic() + 3
                while not primary.popup() and time.monotonic() < deadline:
                    time.sleep(0.05)
                denied('child_pending', 'capabilities')
                (child,) = a.owned_pages - primary._tabs
                with_popup = panel.view()
                assert with_popup['attention'] == 'child_pending'
                assert len(with_popup['tabs']) == 6 and sum(t['child'] for t in with_popup['tabs']) == 1
                assert child not in json.dumps(with_popup)
                lab.control.call('Target.closeTarget', dict(targetId=child))
                seen = []
                ready = threading.Event()

                def announce(state):
                    seen.append(state)
                    ready.set()

                spec = dict(origin=origin, account='Example', expect='Done', seconds=12)
                wait = pool.submit(wait_for, primary, spec, announce=announce, interval=0.1)
                assert ready.wait(5)
                assert peer.perform('inspect')['success']
                assert panel.view()['private']
                assert panel.view()['attention'] == 'dialog_pending'
                denied('task_observing', 'inspect')
                test_input("document.querySelector('dialog').remove()")
                time.sleep(0.4)
                assert not wait.done()
                assert panel.view()['attention'] == 'not_ready'
                assert control('pause', 1) == 'paused' and control('resume', 1) == 'stale'
                test_input("location.href='/complete'")
                time.sleep(0.45)
                assert primary.phase == 'paused' and not wait.done()
                assert control('resume', 2) == 'resumed'
                result = wait.result(4)
                assert result['success'] and not result['submits'] and len(seen) == 1, (result, seen)
                assert primary.engine.target == target and primary.phase == 'active'
                assert primary.perform('capabilities')['success']
                issuer = Issuer()
                store = Store()
                vault = Vault(primary.identity.workspace, store)
                order = Creation('primary', origin, 'Example', 'Done', 'new request', 'service', 'Key')
                for bad in [
                    replace(order, project='Other'),
                    replace(order, account='Other'),
                    replace(order, owner='peer'),
                ]:
                    assert not provision(primary, bad, issuer, vault=vault)['success']
                assert issuer.calls == 0
                for _ in range(2):
                    receipt = provision(primary, order, issuer, vault=vault)
                    assert receipt['success'] and issuer.marker not in json.dumps(receipt)
                assert receipt['current_storage'] == 'not_rechecked'
                assert vault.remove(store.item[0]) == 'deleted'
                stale = provision(primary, order, issuer, vault=vault)
                assert not stale['success'] and stale['current_storage'] == 'binding_changed'
                assert stale['creation'] == stale['storage'] == 'verified'
                assert issuer.marker not in json.dumps(stale)
                assert issuer.calls == store.count == 1
                # Hold one real negative site observation across a manual pause. The
                # owner corrects the test account before the old reply can be applied.
                test_input("document.querySelector('p').textContent='Other'")
                reading, release = threading.Event(), threading.Event()
                samples = []

                def delay(*args):
                    observed = page_status(*args)
                    samples.append(observed[0])
                    if len(samples) == 1:
                        reading.set()
                        release.wait(5)
                    return observed

                with patch('original_engine.continuity.page_status', side_effect=delay):
                    pending = pool.submit(wait_for, primary, spec, announce=announce, interval=0.1)
                    try:
                        assert reading.wait(4) and samples == ['account_mismatch'], samples
                        assert control('pause', 3) == 'paused'
                        test_input("document.querySelector('p').textContent='Example'")
                        assert peer.perform('inspect')['success']
                        assert control('resume', 4) == 'resumed'
                    finally:
                        release.set()
                    recovered = pending.result(4)
                    assert recovered['success'] and recovered['submits'] == 0, recovered
                    assert samples == ['account_mismatch', 'verified', 'verified'], samples
                    assert len(seen) == 1 and primary.engine.target == target
                wrong = wait_for(primary, dict(spec, account='Other'))
                assert not wrong['success'] and wrong['status'] == 'account_mismatch'
                assert primary.phase == 'unconfirmed'
                assert control('stop', 5) == 'stopped' and control('resume', 6) == 'inactive'
                assert peer.perform('inspect')['success']
                print(
                    json.dumps(
                        dict(
                            tabs=5,
                            peer=1,
                            popup=True,
                            modal=True,
                            notifications=1,
                            stopped=True,
                            wrong_account_denied=True,
                            submits=0,
                            synthetic_receipts=issuer.calls,
                            stale_delivery_denied=True,
                            stale_account_result_ignored=True,
                            auto_resume=True,
                        )
                    )
                )
            finally:
                primary.stop()
                peer.stop()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
