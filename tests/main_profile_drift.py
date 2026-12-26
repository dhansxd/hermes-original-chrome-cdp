"""V05/V29/V45/V47: a profile can change without another agent tool admission.

Use only fresh, test-owned Chrome data. The actual browser holds the original
page open. Swap its disposable profile directory for the duration of the check.
No personal Chrome, password store, OS input, Telegram service or model.
"""

import http.client
import json
import os
import ssl
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from unittest.mock import patch

from isolated_chrome import different_profile
from main_channels import (
    PrivateIdentity,
    Site,
    Task,
    TestSession,
    browser,
    call,
    local_tls,
    server,
    test_host,
    transport,
    wait,
)
from viewport_chrome import settings


def run(runtime):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable host required')
    identity = PrivateIdentity()
    identity.setUp()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        home = root / 'host'
        pem = root / 'loopback.pem'
        notices = Queue()
        route = {'platform': 'telegram', 'chat_id': '42', 'chat_type': 'dm', 'user_id': '42'}
        with (
            local_tls(export=pem) as (tls, pin),
            browser(initialized=True, local_cert_pin=pin, public_example=True) as lab,
            server(Site, tls=tls) as site,
            transport(notices),
        ):
            wait(lambda: (lab.data / 'Local State').is_file())
            config = settings(pem)
            endpoint = config['origin']
            context = ssl.create_default_context(cafile=str(pem))

            def post(key, action, **fields):
                conn = http.client.HTTPSConnection(
                    '127.0.0.1', int(endpoint.rsplit(':', 1)[1]), context=context, timeout=5
                )
                try:
                    body = {'action': action}
                    if fields:
                        body['value'] = fields
                    conn.request(
                        'POST',
                        '/input',
                        json.dumps(body),
                        {'Origin': endpoint, 'Content-Type': 'application/json', 'X-Private-Request': key},
                    )
                    response = conn.getresponse()
                    assert response.status == 200 and response.headers['Cache-Control'] == 'no-store'
                    return response.read().decode()
                finally:
                    conn.close()

            def claim():
                message = notices.get(timeout=10)
                assert message.count('?startapp=') == 1 and notices.empty()
                identity.start = message.partition('?startapp=')[2].strip()
                identity.now = int(time.time())
                return json.loads(post(identity.launch(), 'describe'))['access']

            config = {
                'execution_mode': 'independent',
                'engine_runtime': str(runtime),
                'private_telegram': config,
            }
            with test_host(home, Path(__file__).resolve().parents[1], settings=config) as provider:
                provider.data = lab.data
                adapter = sys.modules[type(provider).__module__]
                tg = sys.modules[adapter.__package__ + '.original_engine.telegram_private']
                verify = tg.verify

                def factory(data, profile, *, profile_identity, desktop, check_device):
                    assert data == lab.data and profile == 'Default' and desktop is None
                    relay = TestSession(lab)
                    relay.profile_identity = profile_identity
                    relay.check_device = check_device
                    return relay

                with (
                    patch.object(adapter, 'ChromeSession', factory),
                    patch.object(
                        tg, 'verify', side_effect=lambda s, b, n: verify(s, b, n, public_key=identity.public)
                    ),
                    ThreadPoolExecutor(max_workers=1) as pool,
                ):
                    before = lab.pages()
                    client = Task(home)

                    def ask(action, **kw):
                        return call(client, route, {'action': action, **kw})

                    try:
                        result = ask('open', url='https://example.com')
                        assert result.get('success'), result.get('error')
                        target = result['target']
                        (task,) = provider.independent.values()
                        relay = task.engine.relay
                        assert ask('monitor')['status'] == 'monitor_sent'
                        access = claim()
                        assert json.loads(post(access, 'preview', revision=0))['boxes']
                        assert post(access, 'pause', revision=0) == 'paused'
                        assert json.loads(post(access, 'preview', revision=1))['boxes']
                        with different_profile(lab):
                            hidden = post(access, 'preview', revision=1) == 'hidden'
                            refused = post(access, 'resume', revision=1) == 'reconcile'
                            lost = json.loads(post(access, 'status'))
                            offline = not lost['connected'] and not lost['tabs'] and lost['private']
                            print(
                                json.dumps(
                                    {'preview_hidden': hidden, 'resume_refused': refused, 'offline': offline}
                                )
                            )
                            assert offline and lost['attention'] == 'disconnected'
                        assert hidden and refused and task.phase == 'paused'
                        assert post(access, 'resume', revision=1) == 'stale'
                        current = json.loads(post(access, 'status'))
                        assert current['connected'] and len(current['tabs']) == 1
                        assert current['phase'] == 'paused' and current['revision'] > lost['revision']
                        assert post(access, 'resume', revision=lost['revision']) == 'stale'
                        assert post(access, 'resume', revision=current['revision']) == 'resumed'
                        assert ask('inspect')['target'] == target
                        assert relay.owned_pages == {target}
                        assert post(access, 'cancel') == 'closed'

                        # Operator opens the test site without changing Hermes URL policy.
                        wire = lab.control.call
                        sid = wire('Target.attachToTarget', {'targetId': target, 'flatten': True})[
                            'sessionId'
                        ]
                        wire('Page.navigate', {'url': site + '/idle'}, sid)

                        def empty():
                            result = wire(
                                'Runtime.evaluate',
                                {
                                    'expression': "document.querySelector('input[type=password]')?.value===''",
                                    'returnByValue': True,
                                },
                                sid,
                            )
                            return result['result'].get('value')

                        wait(empty)
                        spec = {
                            'origin': site,
                            'account': 'Example',
                            'field': 'Primary',
                            'kind': 'password',
                            'purpose': 'login',
                        }
                        job = pool.submit(ask, 'private_input', private=spec)
                        try:
                            key = claim()
                            assert relay.private_phase and not relay.clients
                            assert post(key, 'resume_input') == 'waiting'
                            with different_profile(lab):
                                changed = post(key, 'resume_input')
                            assert changed == 'destination_changed', 'form reopened on replaced profile'
                        finally:
                            if pending := task.pending:
                                pending.receive('42', 'cancel')
                        answer = job.result(timeout=10)
                        assert not answer['success'] and answer['status'] == 'destination_changed'
                        assert empty() and not Site.submissions and task.engine.target == target
                        wire('Target.detachFromTarget', {'sessionId': sid})
                    finally:
                        client.end()
                        identity.doCleanups()
                    assert not provider.sessions and not provider.independent and lab.pages() == before
                    print(
                        json.dumps(
                            {
                                'signed_checks': 2,
                                'stale_resume': 2,
                                'same_target': True,
                                'form_retired': True,
                                'inputs': 0,
                                'cleanup': True,
                            }
                        )
                    )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
