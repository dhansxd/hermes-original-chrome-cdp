"""V45: actual Hermes tool, public page, signed TLS request. No delivery to Telegram."""

import http.client
import json
import os
import ssl
import sys
import time
from functools import partial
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


def reading_roundtrip(lab, root, post, access, task, client, owner, target):
    """One genuine scroll only; an independent, non-visible AppKit peer supplies the AX tree."""
    from native_surface_chrome import ax_peer

    relay = task.engine.relay
    wire = lab.control
    sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']

    def cmd(action, revision, **kwargs):
        code, data = post(access, action, dict(revision=revision, **kwargs))
        assert code == 200
        return data

    def position():
        return wire.call('Runtime.evaluate', dict(expression='scrollY', returnByValue=True), sid)['result'][
            'value'
        ]

    def next_step(revision):
        raw = cmd('preview', revision)
        assert raw != 'hidden'
        assert not any(k in raw for k in ('Example Domain', 'Learn more', target, 'salt', 'stamp'))
        data = json.loads(raw)
        assert data['site'] == 'https://example.com'
        return dict(index=data['choices'].index(['down', 0]), serial=data['serial'])

    try:
        wire.call(
            'Emulation.setDeviceMetricsOverride',
            dict(width=300, height=120, deviceScaleFactor=1, mobile=False),
            sid,
        )
        assert position() == 0
        assert cmd('pause', 2) == 'paused'
        # No window can be proven from headless alone.
        assert cmd('takeover', 3) == 'reconcile'
        with ax_peer(root, relay, target) as update:
            assert cmd('takeover', 4) == 'taken'
            offer = next_step(5)
            update(b's')
            assert cmd('read_step', 5, **offer) == 'reconcile'
            assert cmd('preview', 6) == 'hidden' and position() == 0
            assert cmd('preview', 6, notice=True) == 'native_dialog_pending' and position() == 0
            assert cmd('resume', 6) == 'reconcile'
            update(b'd')
            assert cmd('preview', 7) == 'hidden' and position() == 0
            assert cmd('preview', 7, notice=True) == 'native_surface_unverified' and position() == 0
            update(b'c')
            offer = next_step(7)
            assert cmd('read_step', 7, **offer) == 'view_changed'
            after = position()
            assert after > 0 and cmd('read_step', 7, **offer) == 'stale'
            assert call(client, owner, dict(action='inspect')).get('error') == 'task_paused'
            assert cmd('resume', 8) == 'resumed'
            assert call(client, owner, dict(action='inspect'))['target'] == target
            assert position() == after
    finally:
        wire.call('Emulation.clearDeviceMetricsOverride', {}, sid)
        wire.call('Target.detachFromTarget', dict(sessionId=sid))


def link_roundtrip(lab, root, post, access, task, client, owner, target, labels):
    """Only the visible, predetermined IANA Domains link; never follow a changed destination."""
    from native_surface_chrome import ax_peer
    from main_public_catalog import check_source, history, ORIGIN, START
    from overlays_chrome import evaluate

    def command(action, revision, **kwargs):
        code, body = post(access, action, dict(revision=revision, **kwargs))
        assert code == 200
        return body

    with ax_peer(root, task.engine.relay, target):
        assert command('pause', 2) == 'paused'
        assert command('takeover', 3) == 'taken'
        start, source = history(lab, task)
        assert source == ORIGIN + START
        check_source(lab, task, 'Domains', '/domains', False)
        raw = command('preview', 4)
        assert raw != 'hidden' and not any(
            s in raw for s in (target, START, '/domains', 'stamp', 'salt', 'receipt')
        )
        frame = json.loads(raw)
        item = ['follow', labels.index('Domains')]
        assert frame['site'] == ORIGIN and frame['choices'].count(item) == 1
        offer = dict(index=frame['choices'].index(item), serial=frame['serial'])
        assert command('read_step', 4, url=ORIGIN, **offer) == 'stale'
        result = command('read_step', 4, **offer)
        assert result in ('view_changed', 'reconcile'), result
        assert command('read_step', 4, **offer) == 'stale'
        wait(lambda: history(lab, task) == (start + 1, ORIGIN + '/domains'))
        wait(
            lambda: evaluate(
                lab,
                task,
                "document.readyState==='complete' && document.querySelector('h1')?.innerText.trim()==='Domain Name Services'",
            )
        )
        assert call(client, owner, dict(action='inspect')).get('error') == 'task_paused'
        assert task.router.catalog.list(ORIGIN) == []
        assert command('resume', 5) == 'resumed'
        assert call(client, owner, dict(action='inspect'))['target'] == target
        assert history(lab, task) == (start + 1, ORIGIN + '/domains')
        assert task._handoff is None and task.router.catalog.list(ORIGIN) == []
        return result


def run(runtime, reading=False, links=False, *, turn=None, mobile=None, local=False, window=None):
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires dedicated host')
    if window is not None and not local:
        raise ValueError('visible monitor test requires local TLS')
    if local and (turn is None or links or reading or mobile is not None):
        raise ValueError('local turn requires the loopback harness only')
    if reading and links:
        raise ValueError('run one mode per clean profile')
    origin = 'https://www.iana.org' if links else 'https://example.com'
    address = origin + '/help/example-domains' if links else origin
    link_result = None
    source = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as tmp:
        home = Path(tmp) / 'host'
        pem = Path(tmp) / 'app.pem'
        notices = Queue()
        owner = dict(platform='telegram', chat_id='42', user_id='42', chat_type='dm')
        with (
            local_tls(export=pem) as (site_tls, pin),
            browser(
                initialized=window is None, paired=window is not None, visible=window is not None,
                public_example=not (links or local), public_iana=links,
                local_cert_pin=pin if local else None,
            ) as lab,
            transport(notices),
        ):
            wait(lambda: (lab.data / 'Local State').is_file())
            config = settings(pem)
            url = config['origin']
            tls = ssl.create_default_context(cafile=str(pem))
            if mobile is not None:
                assert links and turn is None
                turn = partial(mobile, endpoint=url, pin=pin)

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
            if turn:
                if local:
                    turn = partial(turn, site_tls=site_tls)
                else:
                    assert links and not reading
                config['site_wait_seconds'] = 18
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
                    window(adapter, lab) if window else patch.object(adapter, 'ChromeSession', factory),
                    patch.object(
                        tg,
                        'verify',
                        side_effect=lambda raw, bot, now: verify(raw, bot, now, public_key=identity.public),
                    ),
                ):
                    if turn:
                        try:
                            result = turn(home, provider, lab, post, identity, notices)
                            assert not provider.sessions and not provider.independent and lab.pages() == before
                            print(json.dumps(result))
                        finally:
                            identity.doCleanups()
                        return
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
                        info = call(client, owner, dict(action='open', url=address))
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
                        assert parsed['site'] == origin and parsed['boxes']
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
                        if links:
                            link_result = link_roundtrip(
                                lab,
                                Path(tmp),
                                post,
                                access,
                                task,
                                client,
                                owner,
                                info['target'],
                                json.loads(body)['labels'],
                            )
                        if reading:
                            reading_roundtrip(
                                lab, Path(tmp), post, access, task, client, owner, info['target']
                            )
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
                read_changes=int(reading),
                ax_peer=reading or links,
                link_state=link_result,
                verified_owner_links=int(links),
                cleanup=True,
            )
        )
    )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), '--reading' in sys.argv[2:], '--links' in sys.argv[2:])
