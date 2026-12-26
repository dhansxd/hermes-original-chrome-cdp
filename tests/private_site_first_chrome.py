"""A site can finish without using any open private form. Loopback TLS, disposable Chrome."""

import json
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from isolated_chrome import browser, server
from private_chrome import local_tls
from private_outcome_chrome import Site, finish_on_site
from private_window import wait
from test_receipt import Store

from original_engine.distribution import Distribution
from original_engine.private_session import prompt
from original_engine.task import Identity, Task
from original_engine.vault import Vault


def render_in_place(wire, target, case):
    """Replace the test site's form in the original document; never trigger a submit."""
    panels = {
        'same_document': '',
        'modal': '<dialog open aria-modal="true"><button>Close</button></dialog>',
        'ambiguous': '<h2>Dashboard</h2>',
        'password_visible': '<input type="password">',
        'frame_pending': '<iframe src="/otp"></iframe>',
    }
    html = '<h1>Dashboard</h1><p aria-label="Account">Example</p>' + panels[case]
    sid = wire.call('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
    try:
        frame = wire.call('Page.getFrameTree', {}, sid)['frameTree']['frame']
        expression = (
            "location.hostname==='127.0.0.1' && location.pathname==='/idle' && "
            "!!document.querySelector('form') && !!(document.body.innerHTML=" + json.dumps(html) + ")"
        )
        reply = wire.call('Runtime.evaluate', {'expression': expression, 'returnByValue': True}, sid)
        assert reply['result'].get('value') is True
        if case == 'frame_pending':
            wait(lambda: wire.call('Runtime.evaluate', {
                'expression': "frames[0]?.document.querySelector('input')?.checkVisibility()",
                'returnByValue': True,
            }, sid)['result'].get('value'))
        assert wire.call('Page.getFrameTree', {}, sid)['frameTree']['frame']['loaderId'] == frame['loaderId']
    finally:
        wire.call('Target.detachFromTarget', {'sessionId': sid})


def check_case(lab, origin, root, python, index, case, expected):
    with lab.task() as relay:
        identity = Identity(root, 'owner', 'settled' + str(index), 'local', 'Default')
        task = Task(identity, python, relay)
        try:
            spec = {
                'origin': origin, 'account': 'Example', 'kind': 'password', 'purpose': 'login',
                'field': 'Primary', 'label': 'Test',
            }
            proof = {'origin': origin, 'account': 'Example', 'expect': 'Dashboard', 'seconds': 3}
            path = '/idle'
            if case == 'generate':
                spec.update(purpose='signup', confirmation='Repeat')
                path = '/signup'
            elif case in ('otp', 'missing_account'):
                path = '/otp'
                spec.update(purpose='verification', kind='otp')
                del spec['label']
                if case == 'missing_account':
                    del spec['account'], proof['account']
            elif case == 'no_proof':
                proof = None
            target = task.perform('open', url=origin + path)['target']
            marker = secrets.token_urlsafe(18)
            store = Mock(spec=Store)
            alerts = []
            seen = []

            def present(request):
                seen.append(request)
                assert task.pending is request and relay.private_phase and not relay.clients
                if case in ('same_document', 'modal', 'ambiguous', 'password_visible', 'frame_pending'):
                    render_in_place(lab.control, target, case)
                elif case != 'no_result':
                    finish_on_site(lab.control, target, origin, '/wrong' if case == 'wrong' else '/done')
                if case == 'cancel_first':
                    assert request.receive('owner', 'cancel') == 'cancelled'
                if case in ('save', 'stored', 'generate', 'resume_input'):
                    assert request.receive('owner', case, marker if case == 'save' else '') == 'site_changed'
                else:
                    request.poll_site()
                if case in ('no_result', 'no_proof', 'missing_account', 'modal', 'password_visible'):
                    assert request.status == 'waiting'
                    request.receive('owner', 'cancel')
                if case == 'frame_pending':
                    assert request.status == 'waiting' and not request.done.is_set()
                    finish_on_site(lab.control, target, origin)
                    wait(lambda: request.poll_site() or request.done.is_set())
                    assert request.status == 'site_changed'
                if case == 'changed_again':
                    assert request.status == 'site_changed'
                    finish_on_site(lab.control, target, origin, '/wrong')
                assert request.done.is_set() and task.engine.target == target
                assert request.receive('owner', 'use', marker) == 'inactive'
                return request.status

            result = prompt(
                task, 'owner', spec, present, vault=Vault(root, store), proof=proof, announce=alerts.append
            )
            assert result['status'] == expected and result['success'] == (expected == 'verified'), case
            assert result['storage'] == 'not_requested' and not alerts and not store.mock_calls
            assert len(seen) == 1 and task.pending is None and not relay.private_phase
            assert task.engine.target == target and marker not in json.dumps(result)
            assert not any(marker.encode() in p.read_bytes() for p in root.rglob('*') if p.is_file())
            if expected != 'cancelled':
                assert result['input_status'] == 'not_used' and result['submits'] == 0
            assert task.phase == ('active' if expected == 'verified' else 'unconfirmed')
            if expected == 'verified':
                assert task.perform('inspect')['target'] == target
        finally:
            task.stop()


def run(runtime):
    scenarios = {
        'idle': 'verified',
        'same_document': 'verified',
        'frame_pending': 'verified',
        'modal': 'cancelled',
        'password_visible': 'cancelled',
        'ambiguous': 'ambiguous',
        'otp': 'verified',
        'save': 'verified',
        'stored': 'verified',
        'generate': 'verified',
        'resume_input': 'verified',
        'wrong': 'account_mismatch',
        'changed_again': 'account_mismatch',
        'no_proof': 'cancelled',
        'missing_account': 'cancelled',
        'no_result': 'cancelled',
        'cancel_first': 'cancelled',
    }
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as origin,
    ):
        root = Path(folder).resolve()
        for index, (case, expected) in enumerate(scenarios.items()):
            check_case(lab, origin, root, python, index, case, expected)
    assert Site.submissions == 0
    print(json.dumps({'scenarios': len(scenarios), 'submits': Site.submissions, 'storage_calls': 0,
                      'verified': list(scenarios.values()).count('verified')}))


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
