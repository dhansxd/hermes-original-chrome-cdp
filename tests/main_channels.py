"""Private channels through a real Main dispatcher. No production users, keys, gateway or OS windows."""

import asyncio
import json
import os
import pty
import secrets
import select
import socket
import sys
import termios
import threading
import time
import uuid
from itertools import product
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode

from hermes_agent.compat import install

install()

from channel_audit import Audit, audit_exports, check as check_markers, file_scan
from isolated_chrome import browser, server, TestSession
from native_host import Task, test_host
from private_chrome import local_tls
from private_outcome_chrome import Site, finish_on_site
from private_window import covered, edit_test_marker, no_old_edits, wait
from telegram_visibility import CLEARED, signal as host_visibility
from test_private_identity import PrivateIdentity
from gateway.plugin_messages import bind_live_source
from gateway.session_context import set_session_vars, clear_session_vars
from gateway.config import Platform
from hermes_constants import set_hermes_home_override
from model_tools import handle_function_call


def telegram_delivery(notices, payloads):
    """Use the installed Hermes adapter; intercept only at Bot.send_message, with no token."""
    from gateway.config import PlatformConfig
    from plugins.platforms.telegram.adapter import TelegramAdapter
    from telegram.constants import ParseMode
    from telegram.helpers import escape_markdown

    adapter = TelegramAdapter(PlatformConfig(enabled=True, typing_indicator=False))

    async def capture(**fields):
        payloads.append(json.dumps(fields, default=str))
        assert str(fields['chat_id']) == '42'
        assert fields['parse_mode'] == ParseMode.MARKDOWN_V2
        text = fields['text']
        # Plain notices and one URL only. Require a lossless MarkdownV2 round trip
        # before letting the UI open the launch id from this actual outbound text.
        plain = text.replace('\\', '')
        assert escape_markdown(plain, version=2) == text
        assert plain.count('https://t.me/test_bot?startapp=') == 1
        notices.put(plain)
        return SimpleNamespace(message_id=len(payloads))

    adapter._bot = SimpleNamespace(send_message=capture)
    return adapter


@contextmanager
def transport(notices, *, adapter=None):
    """Only final delivery and the live runner are local doubles, not Hermes's plugin post API."""
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()

    async def deliver(chat_id, text, metadata):
        assert chat_id == '42'
        notices.put(text)
        return SimpleNamespace(success=True, message_id='1')

    if adapter is None:
        adapter = SimpleNamespace(send=deliver)
    runner = SimpleNamespace(
        session_store=SimpleNamespace(lookup_by_session_key=lambda key: None),
        _session_key_for_source=lambda route: route.key,
        _plugin_messaging_session_owned=lambda *a, **kw: True,
        _delivery_adapter_for=lambda source: adapter,
        _thread_metadata_for_source=lambda source: {},
    )
    try:
        with patch('hermes_cli.plugin_messages._gateway_loop', return_value=(runner, loop)):
            yield
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join(4)
        loop.close()


def call(client, route, params, tool='original_chrome'):
    with set_hermes_home_override(client.home):
        bound = set_session_vars(session_key=client.id, session_id=client.id, **route)
        try:
            source = SimpleNamespace(platform=Platform.TELEGRAM, chat_id=route.get('chat_id'), key=client.id)
            with bind_live_source(source if route.get('platform') == 'telegram' else None):
                outcome = handle_function_call(
                    tool,
                    {'session': 'work', **params},
                    task_id=client.id,
                    session_id=client.id,
                    turn_id=client.turn_id,
                    tool_call_id=uuid.uuid4().hex,
                )
                return json.loads(outcome) if isinstance(outcome, str) else outcome
        finally:
            clear_session_vars(bound)


def binding(wire, page):
    info = wire.call('Target.getTargetInfo', {'targetId': page})
    return info['targetInfo']['browserContextId']


def run(runtime, local_model=(), *, interruptions=False, exports=False, ephemeral=False, webkit=False,
        site_first=False, telegram_adapter=False):
    if telegram_adapter and (not exports or local_model):
        raise ValueError('Telegram adapter check requires the transport-only export audit')
    if site_first and (local_model or interruptions or ephemeral or not exports):
        raise ValueError('site-first check uses only the isolated UI and export audit')
    if (ephemeral or webkit) and not site_first and (local_model or not exports or not interruptions):
        raise ValueError('control requires the full transport-only export run')
    if exports and local_model:
        raise ValueError('export audit runs without inference')
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('isolated test home required')
    with TemporaryDirectory() as directory:
        root = Path(directory)
        pem = root / 'test.pem'
        cases = {'verified': '/idle' if site_first else '/login'}
        if interruptions:
            cases.update(cancelled='/idle', account_mismatch='/changed', expired='/idle')
        # One per task plus a distinct abandoned input per browser form.
        markers = [secrets.token_urlsafe(23) for _ in range(5 * len(cases))]
        observed = markers.copy()
        audit = Audit(observed)
        flushed = {}
        spent = {'desktop': [], 'telegram': []}

        def observe_claim(original):
            # Synthetic test home only. Count session grants separately from user
            # inputs. Preserve the real verifier, ticket exchange and HTTP response.
            def wrapper(*args):
                reply = original(*args)
                # A Telegram token also contains a public launch id; look for the
                # secret part alone so a separated session value is detected too.
                access = reply['access'].partition('.')[2] if isinstance(reply, dict) else reply
                if access:
                    audit.watch(access)
                    observed.append(access)
                return reply

            return wrapper

        def after_close(owned_home):
            flushed.update(file_scan((owned_home,), observed, spent=spent))

        with (
            audit.launches(),
            local_tls(export=pem) as (tls, pin),
            browser(initialized=True, local_cert_pin=pin, after_close=after_close) as lab,
            server(Site, tls=tls) as origin,
        ):
            with socket.socket() as s:
                s.bind(('127.0.0.1', 0))
                surface = 'https://127.0.0.1:' + str(s.getsockname()[1])
            settings = dict(
                execution_mode='independent',
                engine_runtime=str(runtime),
                site_wait_seconds=8,
                private_telegram=dict(
                    bot_username='test_bot',
                    owner_id='42',
                    bot_id='123456',
                    origin=surface,
                    listen='127.0.0.1',
                    certificate=str(pem),
                    private_key=str(pem),
                ),
            )
            home = root / ('.hermes' if exports else 'host')
            package = Path(__file__).resolve().parents[1]
            wait(lambda: (lab.data / 'Local State').is_file())
            notices = Queue()
            private_windows = Queue()

            def opened(ticket):
                audit.watch(ticket)
                private_windows.put(ticket)

            @contextmanager
            def link_control(origin, ticket):
                # Explicit historical link comparison, not the native Desktop window.
                audit.watch(ticket)
                private_windows.put(origin + '/#' + ticket)
                yield SimpleNamespace(poll=lambda: None)

            public = []
            done = []
            denials = 0
            storage_checks = 0
            retired = 0
            homes = []
            payloads = []
            with (
                test_host(home, package, settings=settings) as provider,
                transport(notices, adapter=telegram_delivery(notices, payloads) if telegram_adapter else None),
                audit.host(package, home),
            ):
                provider.data = lab.data
                adapter = sys.modules[type(provider).__module__]

                def factory(data, profile, *, profile_identity, desktop, check_device):
                    assert data == lab.data and desktop is None and profile == 'Default'
                    session = TestSession(lab)
                    session.profile_identity = profile_identity
                    session.check_device = check_device
                    return session

                with (
                    patch.object(adapter, 'ChromeSession', factory),
                    ThreadPoolExecutor(max_workers=1) as pool,
                ):
                    routes = {
                        'desktop': dict(source='desktop'),
                        'cli': dict(source='cli'),
                        'telegram': dict(platform='telegram', chat_id='42', chat_type='dm', user_id='42'),
                    }
                    for (expected, path), (name, route) in product(cases.items(), routes.items()):
                        client = Task(home)
                        auth = PrivateIdentity()
                        auth.setUp()
                        marker = markers[len(done)]
                        master, slave = pty.openpty()
                        pane = context = None
                        try:
                            state = call(client, route, dict(action='inspect'))
                            assert state.get('success'), state.get('error')
                            (task,) = provider.independent.values()
                            first_client = task.engine.fixed.process
                            audit.sample()
                            target = state['target']
                            base = type(task).__module__.rsplit('.', 1)[0]
                            channels = sys.modules[base + '.channels']
                            tg = sys.modules[base + '.telegram_private']
                            check = tg.verify
                            wire = lab.control
                            sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))[
                                'sessionId'
                            ]
                            # The test user opens a local test document on their existing tab.
                            # No changes to the host's URL policy or plugin navigation.
                            wire.call('Page.navigate', dict(url=origin + path), sid)
                            wait(
                                lambda: wire.call(
                                    'Runtime.evaluate',
                                    dict(
                                        expression="!!document.querySelector('form input[type=password]')",
                                        returnByValue=True,
                                    ),
                                    sid,
                                )['result'].get('value')
                            )
                            wire.call('Target.detachFromTarget', dict(sessionId=sid))
                            args = dict(
                                action='private_input',
                                private=dict(
                                    origin=origin,
                                    field='Primary',
                                    kind='password',
                                    account='Example',
                                    purpose='login',
                                ),
                                proof=dict(origin=origin, account='Example', expect='Dashboard'),
                            )
                            if expected == 'expired':
                                args['proof']['seconds'] = 1
                            if name == 'telegram':
                                for bad in [dict(route, actor_id='43'), dict(route, chat_type='group')]:
                                    denied = call(client, bad, args)
                                    assert denied.get('error') == 'owner_dm_required', denied.get('error')
                                assert notices.empty()
                            public.extend([state, args])
                            native_view = webkit and name == 'desktop'
                            if native_view:
                                from desktop_webkit import viewer as apple_window

                                waiting = threading.Event() if site_first else None
                                surface_window = apple_window(
                                    channels, marker, markers[3 * len(cases) + storage_checks],
                                    'site_first' if site_first else 'cancel' if expected == 'cancelled' else 'use',
                                    opened, audit.markers, homes, waiting=waiting,
                                )
                            else:
                                surface_window = patch.object(channels, '_open_window', link_control)
                            with (
                                os.fdopen(os.dup(slave), 'r') as terminal,
                                patch.object(sys, 'stdin', terminal),
                                surface_window,
                                patch.object(
                                    channels.LocalForm, '_claim', observe_claim(channels.LocalForm._claim)
                                ),
                                patch.object(tg.Launches, 'claim', observe_claim(tg.Launches.claim)),
                                patch.object(
                                    tg,
                                    'verify',
                                    side_effect=lambda raw, b, n: check(raw, b, n, public_key=auth.public),
                                ),
                            ):
                                job = pool.submit(call, client, route, args)
                                until = time.monotonic() + 10
                                while (
                                    not job.done()
                                    and private_windows.empty()
                                    and notices.empty()
                                    and not select.select([master], [], [], 0.05)[0]
                                ):
                                    assert time.monotonic() < until, 'channel did not open'
                                if job.done():
                                    raise AssertionError((name, job.result().get('error', 'ended')))
                                assert task.engine.relay.private_phase and not task.engine.relay.clients
                                assert first_client.poll() is not None
                                audit.sample()
                                if name == 'cli':
                                    assert private_windows.empty() and notices.empty()
                                    assert not termios.tcgetattr(slave)[3] & termios.ECHO
                                    public.append(os.read(master, 4096).decode())
                                    if site_first:
                                        finish_on_site(wire, target, origin)
                                        assert not job.done() and not termios.tcgetattr(slave)[3] & termios.ECHO
                                    # EOF on a partial line must cancel; no value is delivered.
                                    os.write(
                                        master,
                                        (marker + ('\x04' if expected == 'cancelled' else '\n')).encode(),
                                    )
                                elif native_view:
                                    assert notices.empty()
                                    spent[name].append(private_windows.get(timeout=1))
                                    storage_checks += 1
                                    if site_first:
                                        pending = task.pending
                                        assert waiting.wait(8) and pending.status == 'waiting'
                                        finish_on_site(wire, target, origin)
                                        if not pending.done.wait(5):
                                            pending.receive(pending.destination.owner, 'cancel')
                                            raise AssertionError('WebKit still waiting after site success')
                                else:
                                    if name == 'desktop':
                                        address = private_windows.get(timeout=1)
                                        opening = address.partition('#')[2]
                                        assert notices.empty() and address.startswith('http://127.0.0.1:')
                                    else:
                                        notice = notices.get(timeout=1)
                                        assert (
                                            'https://t.me/test_bot?startapp=' in notice
                                            and private_windows.empty()
                                        )
                                        public.append(notice)
                                        auth.start = notice.partition('?startapp=')[2].strip()
                                        auth.now = int(time.time())
                                        signed = auth.launch()
                                        opening = parse_qs(signed)['signature'][0]
                                        audit.watch(opening)
                                        address = surface + '/#' + urlencode({'tgWebAppData': signed})
                                    viewer = {'url': address, 'newWindow': True}
                                    if ephemeral:
                                        # Counterfactual only: the task never receives this context.
                                        context = wire.call(
                                            'Target.createBrowserContext', {'disposeOnDetach': True}
                                        )['browserContextId']
                                        viewer['browserContextId'] = context
                                    pane = wire.call('Target.createTarget', viewer)['targetId']
                                    if ephemeral:
                                        assert binding(wire, pane) == context
                                        assert binding(wire, target) != context
                                    ui = wire.call(
                                        'Target.attachToTarget', dict(targetId=pane, flatten=True)
                                    )['sessionId']

                                    def js(src):
                                        res = wire.call(
                                            'Runtime.evaluate',
                                            dict(expression=src, returnByValue=True, awaitPromise=True),
                                            ui,
                                        )
                                        return res.get('result', {}).get('value')

                                    wait(lambda: js("document.querySelector('form')?.hidden===false"))
                                    spent[name].append(opening)
                                    assert pane not in task.engine.relay.owned
                                    assert js(
                                        "document.querySelector('input').type==='password' && !location.hash"
                                    )
                                    old = markers[3 * len(cases) + storage_checks]
                                    edit_test_marker(lab, ui, js, old)
                                    pending = task.pending
                                    deadline = pending.deadline
                                    if name == 'telegram':
                                        host_visibility(js, False)
                                        assert js('!document.hidden') and js(CLEARED)
                                    with covered(lab, pane, ui, js, freeze=name == 'telegram'):
                                        if name == 'telegram':
                                            host_visibility(js, True)
                                            assert js(CLEARED)
                                        assert not job.done() and pending.status == 'waiting'
                                        assert (
                                            task.engine.relay.private_phase and not task.engine.relay.clients
                                        )
                                    wait(lambda: js("!document.querySelector('form').hidden"))
                                    assert js("""!document.querySelector('input').value &&
                                        !document.querySelector('input').disabled &&
                                        !document.querySelector('dl').hidden""")
                                    assert task.pending is pending and pending.deadline == deadline
                                    assert task.engine.target == target and not job.done()
                                    no_old_edits(js)
                                    edit_test_marker(lab, ui, js, marker)
                                    public.append(js('document.documentElement.outerHTML'))
                                    if site_first:
                                        finish_on_site(wire, target, origin)
                                        if not pending.done.wait(5):
                                            pending.receive(pending.destination.owner, 'cancel')
                                            raise AssertionError('private UI still waiting after site success')
                                        wait(lambda: js(CLEARED))
                                    else:
                                        submit = 'cancel' if expected == 'cancelled' else 'use'
                                        js(f"document.querySelector('[value={submit}]').click()")
                                    wait(lambda: js("document.querySelector('input').value===''"))
                                    assert js("""(async () =>
                                        !localStorage.length && !sessionStorage.length && !document.cookie &&
                                        !(await indexedDB.databases()).length && !(await caches.keys()).length &&
                                        !(await navigator.serviceWorker.getRegistrations()).length
                                    )()"""), 'unexpected storage on disposable private UI origin'
                                    resources = js("performance.getEntriesByType('resource').map(x=>x.name)")
                                    assert isinstance(resources, list)
                                    check_markers(json.dumps(resources), observed)
                                    storage_checks += 1
                                outcome = job.result(15)
                                public.append(outcome)
                                assert outcome.get('status') == expected and outcome.get('submits', 0) == 0, (
                                    name,
                                    outcome.get('error'),
                                    outcome.get('status'),
                                )
                                assert outcome['success'] == (expected == 'verified')
                                if site_first:
                                    assert outcome.get('input_status') == 'not_used'
                                    assert outcome.get('storage') == 'not_requested'
                                    assert task.phase == 'active' and task.pending is None and notices.empty()
                                if expected in ('expired', 'account_mismatch'):
                                    assert task.phase == 'unconfirmed' and task.engine.relay.private_residue
                                    state = call(client, route, dict(action='inspect'))
                                    assert state['state'] == dict(interruption='private_pending')
                                    blocked = call(client, route, dict(action='capabilities'))
                                    assert blocked.get('error') == 'private_pending'
                                    refused = call(client, route, dict(code='print(1)'), tool='browser_exec')
                                    assert not refused.get('success') and 'writer' in str(refused)
                                    assert not task.engine.relay.clients and task.engine.proc is None
                                    public.extend((state, blocked, refused))
                                    denials += 1
                                if name == 'cli':
                                    assert not select.select([master], [], [], 0.03)[0]
                                if name == 'telegram':
                                    assert notices.qsize() <= 1
                                    if not notices.empty():
                                        public.append(notices.get())
                                assert not task.engine.relay.private_phase and task.engine.target == target
                                audit.capture(client, name, expected)
                                audit.sample()
                                done.append(name)
                        finally:
                            if context:
                                lab.control.call('Target.disposeBrowserContext', {'browserContextId': context})
                                all_contexts = lab.control.call('Target.getBrowserContexts')['browserContextIds']
                                assert context not in all_contexts and pane not in lab.pages()
                                retired += 1
                            elif pane:
                                lab.control.call('Target.closeTarget', dict(targetId=pane))
                            client.end()
                            auth.doCleanups()
                            os.close(slave)
                            os.close(master)
                        assert not provider.sessions
            assert Site.submissions == 0 and Site.loaded == (6 if interruptions else 3)
            assert denials == (6 if interruptions else 0)
            assert len(done) + storage_checks == len(markers) and storage_checks == 2 * len(cases)
            assert len(observed) == len(markers) + storage_checks
            assert all(len(group) == len(cases) for group in spent.values())
            host_markers = observed + spent['desktop'] + spent['telegram']
            assert len(audit.markers) == len(host_markers) and set(audit.markers) == set(host_markers)
            check_markers(json.dumps(public), host_markers)
            if telegram_adapter:
                assert len(payloads) == sum(
                    isinstance(text, str) and 'https://t.me/test_bot?startapp=' in text for text in public
                )
                assert len(payloads) >= len(cases)
                for payload in payloads:
                    check_markers(payload, host_markers)
            exported = audit_exports(home, host_markers, audit.events) if exports else {}
            assert not file_scan((root,), host_markers)['unreadable_files']
            checked = observed + spent['desktop'] if webkit else observed
            files = file_scan((root, lab.data), host_markers if ephemeral else checked)
            results = audit.finish(
                local_model, cases=3 * len(cases), events=8 * len(cases) + 2 * denials, native=denials
            )
        assert flushed['files_checked'] and files['files_checked']
        assert len(homes) == (len(cases) if webkit else 0)
        if webkit:
            assert not flushed['spent_launch']['desktop']['found'], 'Desktop launch residue'
        assert retired == (storage_checks - len(homes) if ephemeral else 0)
        if ephemeral:
            assert all(row['found'] == 0 for row in flushed['spent_launch'].values()), 'launch residue'
        assert not (flushed['unreadable_files'] or files['unreadable_files'])
        print(
            json.dumps(
                dict(
                    channels=sorted(set(done)),
                    cases=list(cases),
                    native_denials=denials,
                    independent_denials=denials,
                    site_evidence=Site.loaded,
                    settled_without_input=len(done) if site_first else 0,
                    plugin_submits=0,
                    host_launch_events=dict(audit.launch_events),
                    ui_storage_checks=storage_checks,
                    fresh_forms=storage_checks,
                    ephemeral_viewers_retired=retired,
                    undo_redo_checks=storage_checks - len(homes),
                    webkit_homes=homes,
                    watched_markers=len(audit.markers),
                    markers=len(markers),
                    session_grants=len(observed) - len(markers),
                    closed_chrome_files=flushed['files_checked'],
                    spent_launch=flushed['spent_launch'],
                    **files,
                    **exported,
                    **results,
                    raw_markers=0,
                    real_host_dispatch=True,
                    telegram_adapter_payloads=len(payloads),
                )
            )
        )


if __name__ == '__main__':
    args = sys.argv[2:]
    site_first = '--site-first' in args
    if site_first:
        args.remove('--site-first')
    interruptions = '--interruptions' in args
    if interruptions:
        args.remove('--interruptions')
    exports = '--exports' in args
    if exports:
        args.remove('--exports')
    ephemeral = '--ephemeral-viewer' in args
    if ephemeral:
        args.remove('--ephemeral-viewer')
    webkit = '--webkit' in args
    if webkit:
        args.remove('--webkit')
    telegram_adapter = '--telegram-adapter' in args
    if telegram_adapter:
        args.remove('--telegram-adapter')
    run(Path(sys.argv[1]).resolve(), args, interruptions=interruptions, exports=exports,
        ephemeral=ephemeral, webkit=webkit, site_first=site_first, telegram_adapter=telegram_adapter)
