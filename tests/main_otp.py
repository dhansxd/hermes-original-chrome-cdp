"""V27/V30. Signed Mini App protocol, test owner, loopback HTTPS and isolated Hermes only."""

import json
import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from channel_audit import check
from isolated_chrome import server
from main_channels import Task, call
from main_monitor import run
from private_otp_chrome import Site


def exercise(home, provider, lab, post, identity, notices, *, site_tls):
    route = dict(platform='telegram', chat_id='42', user_id='42', chat_type='dm')
    before = lab.pages()
    markers = set()

    def claim():
        notice = notices.get(timeout=4)
        check(notice, markers)
        assert 'Example' not in notice
        identity.start = notice.split('=')[-1]
        identity.now = int(time.time())
        status, body = post(identity.launch(), 'describe')
        assert status == 200
        return json.loads(body)

    def scenario(path, change, expected):
        client = Task(home)
        marker = secrets.token_urlsafe(20)
        markers.add(marker)

        def ask(action, **args):
            return call(client, route, dict(action=action, **args))

        try:
            assert ask('inspect')['success']
            (task,) = provider.independent.values()
            relay = task.engine.relay
            target = task.perform('open', url=origin + path)['target']
            assert ask('monitor')['status'] == 'monitor_sent'
            panel = claim()['access']
            spec = dict(origin=origin, purpose='verification', kind='otp', field='Code')
            proof = dict(origin=origin, expect='Ready', account='Example', seconds=3)
            job = worker.submit(ask, 'private_input', private=spec, proof=proof)
            try:
                form = claim()
                assert form['kind'] == 'otp' and form['account_hint'] == 'E•••e'
                assert 0 < form['remaining_ms'] <= 90000 and not form['save'] and not form['stored']
                access = form['access']
                assert panel != access and relay.private_phase and not relay.clients
                assert post(panel, 'preview', {'revision': 0}) == (200, 'hidden')
                assert post(access, 'save', marker) == (200, 'invalid_action')
                if change:
                    done = relay.wire.call('Runtime.evaluate', dict(expression=change + ';true', returnByValue=True),
                                           relay.private_observer)
                    assert done['result']['value'] is True
                assert post(access, 'use', marker) == (200, 'destination_changed' if change else 'used')
                outcome = job.result(timeout=6)
                assert outcome['status'] == expected and outcome['success'] == (expected == 'verified')
                assert outcome['storage'] == 'not_requested' and not outcome.get('submits')
                assert task.pending is None and task.engine.target == target and not relay.private_phase
                assert post(access, 'use', marker)[0] == 403
                check(json.dumps(outcome), markers)
                assert notices.empty()
            finally:
                if not job.done():
                    task.stop()
                    job.result(timeout=5)
        finally:
            client.end()
        assert not provider.sessions and not provider.independent and lab.pages() == before

    with server(Site, tls=site_tls) as origin, ThreadPoolExecutor(1) as worker:
        scenario('/right', None, 'verified')
        scenario('/both', "document.getElementById('who').textContent='Other'", 'destination_changed')
        scenario('/both', "document.getElementById('who').remove()", 'destination_changed')
        scenario('/both', "document.querySelector('[autocomplete=one-time-code]').name='otherEntry'", 'destination_changed')
        scenario('/wrong-result', None, 'account_mismatch')
    assert not Site.posts and len(markers) == 5
    return dict(verified=1, changed=3, wrong_result=1, revoked=5, hidden=5, storage=0, posts=0)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), turn=exercise, local=True)
