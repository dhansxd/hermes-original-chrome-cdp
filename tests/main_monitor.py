"""V45: actual Hermes tool, public page, signed TLS request. No delivery to Telegram."""

import http.client
import json
import os
import ssl
import sys
import time
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from unittest.mock import patch

from main_channels import (
    Task,
    call,
    transport,
    test_host,
    TestSession,
    browser,
    local_tls,
    wait,
    PrivateIdentity,
)
from viewport_chrome import settings


def run(runtime):
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires dedicated host')
    source = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as tmp:
        home = Path(tmp) / 'host'
        pem = Path(tmp) / 'app.pem'
        notices = Queue()
        owner = dict(platform='telegram', chat_id='42', user_id='42', chat_type='dm')
        with local_tls(export=pem), browser(initialized=True, public_example=True) as lab, transport(notices):
            wait(lambda: (lab.data / 'Local State').is_file())
            config = settings(pem)
            url = config['origin']
            tls = ssl.create_default_context(cafile=str(pem))

            def post(access, action, value=None):
                conn = http.client.HTTPSConnection(
                    '127.0.0.1', int(url.rsplit(':', 1)[-1]), context=tls, timeout=5
                )
                try:
                    params = dict(action=action) if value is None else dict(action=action, value=value)
                    conn.request(
                        'POST',
                        '/input',
                        json.dumps(params),
                        {'Origin': url, 'Content-Type': 'application/json', 'X-Private-Request': access},
                    )
                    res = conn.getresponse()
                    assert res.headers['Cache-Control'] == 'no-store'
                    return res.status, res.read().decode()
                finally:
                    conn.close()

            config = dict(execution_mode='independent', engine_runtime=str(runtime), private_telegram=config)
            before = lab.pages()
            with test_host(home, source, settings=config, discover=True) as provider:
                provider.data = lab.data
                adapter = sys.modules[type(provider).__module__]
                tg = sys.modules[adapter.__package__ + '.original_engine.telegram_private']
                verify = tg.verify
                identity = PrivateIdentity()
                identity.setUp()

                def factory(data, profile, *, profile_identity, desktop, check_device):
                    assert data == lab.data and profile == 'Default' and desktop is None
                    session = TestSession(lab)
                    session.profile_identity = profile_identity
                    session.check_device = check_device
                    return session

                with (
                    patch.object(adapter, 'ChromeSession', factory),
                    patch.object(
                        tg,
                        'verify',
                        side_effect=lambda raw, bot, now: verify(raw, bot, now, public_key=identity.public),
                    ),
                ):
                    client = Task(home)

                    def monitor(route):
                        result = call(client, route, dict(action='monitor'))
                        assert 'https://' not in str(result)
                        return result

                    try:
                        assert (
                            not monitor(owner).get('success')
                            and not provider.sessions
                            and not provider.profile_choices
                        )
                        info = call(client, owner, dict(action='open', url='https://example.com'))
                        assert info.get('success'), info.get('error')
                        (task,) = provider.independent.values()
                        for route in (
                            dict(owner, user_id='43'),
                            dict(owner, chat_type='group'),
                            dict(platform='cli'),
                        ):
                            assert not monitor(route).get('success')
                            assert not task.panel and notices.empty()
                        assert monitor(owner) == dict(
                            success=True, executor='independent', status='monitor_sent'
                        )
                        assert monitor(owner)['status'] == 'monitor_active'
                        message = notices.get(timeout=3)
                        assert 'https://t.me/test_bot?startapp=' in message and notices.empty()
                        identity.start = message.split('=')[-1]
                        identity.now = int(time.time())
                        assert post(identity.launch(43), 'describe')[0] == 403
                        raw = identity.launch()
                        code, body = post(raw, 'describe')
                        assert code == 200 and post(raw, 'describe')[0] == 403
                        access = json.loads(body)['access']
                        code, status = post(access, 'status')
                        assert code == 200 and json.loads(status)['tabs'] == [
                            dict(slot=1, current=True, child=False, view=True)
                        ]
                        code, frame = post(access, 'preview', dict(revision=0))
                        assert code == 200 and frame != 'hidden'
                        parsed = json.loads(frame)
                        assert parsed['site'] == 'https://example.com' and parsed['boxes']
                        assert not any(
                            s in frame + status
                            for s in ('Example Domain', 'Learn more', info['target'], identity.start)
                        )
                        assert post(access, 'preview', dict(revision=0, target='other'))[1] == 'stale'
                        assert post(access, 'pause', dict(revision=0))[1] == 'paused'
                        assert post(access, 'preview', dict(revision=0))[1] == 'hidden'
                        assert call(client, owner, dict(action='inspect')).get('error') == 'task_paused'
                        assert post(access, 'resume', dict(revision=1))[1] == 'resumed'
                        assert call(client, owner, dict(action='inspect'))['target'] == info['target']
                    finally:
                        client.end()
                    assert task.panel is None and task.phase == 'stopped'
                    assert (
                        post(access, 'status')[0] == 403
                        and post(access, 'preview', dict(revision=2))[0] == 403
                    )
                    assert not provider.sessions and not provider.independent and lab.pages() == before
    print(
        json.dumps(
            dict(
                tool='monitor',
                site_verified=True,
                duplicate_notices=0,
                rejected_channels=3,
                rejected_claims=2,
                stale_denials=2,
                after_end=2,
                cleanup=True,
            )
        )
    )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
