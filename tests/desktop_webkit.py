"""Exercise the Mac viewer in an invisible, non-interactive window. Synthetic loopback forms only."""

import json
import os
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import psutil
from channel_audit import check, file_scan

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine import channels
from original_engine.private import Destination, Request

ACTIONS = (
    'use',
    'save',
    'stored',
    'generate',
    'cancel',
    'close',
    'loss',
    'update',
    'delete',
    'changed',
    'expired',
)


@contextmanager
def viewer(module, marker, old, action, opened, observed, scans, *, waiting=None):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes' or sys.platform != 'darwin':
        raise RuntimeError('requires isolated Mac host')
    delivery = action in ('redirect', 'delivered')
    assert (action == 'site_first' and waiting is not None) or (
        (action in ACTIONS or delivery) and waiting is None
    )
    root = Path(__file__).resolve().parents[1]
    source = root / 'original_engine' / 'desktop_view.js'
    probe = Path(__file__).with_name('desktop_probe.js').read_text()
    # Input values are synthetic, supplied over a pipe and never placed in script files.
    js = source.read_text()
    for before, after in [
        ('function present(window) {', 'function present(window) {\n    prepare(window);'),
        ('const launch = JSON.parse(', 'const lines = ('),
        (
            'const app = $.NSApplication.sharedApplication;',
            r"""
        const [test, launch] = lines.split('\n').map(JSON.parse);
        const app = $.NSApplication.sharedApplication;""",
        ),
        ('while (window.visible &&', 'while ((window.visible || phase === 1) &&'),
        ('app.updateWindows;', 'app.updateWindows;\n        probe(window, view, app, test);'),
    ]:
        assert js.count(before) == 1
        js = js.replace(before, after)
    wrapped = module._open_window
    children = []
    tickets = []
    homes = []

    with TemporaryDirectory() as folder:
        script = Path(folder) / 'viewer.js'
        script.write_text(js + '\n' + probe)

        def stop_after_edit(child):
            assert child.stdout.readline(20) == b'edited\n'
            child.kill()

        def alert_after_edit(child):
            for event in (b'edited\n', b'cleared\n', b'pending\n'):
                assert child.stdout.readline(20) == event
            waiting.set()

        def spawn(argv, **kwargs):
            assert argv[:3] == ['/usr/bin/osascript', '-l', 'JavaScript'] and len(argv) == 4
            assert Path(argv[3]).read_bytes() == source.read_bytes()
            assert kwargs['stdout'] == kwargs['stderr'] == subprocess.DEVNULL
            env = kwargs['env']
            assert set(env) == {'HOME', 'CFFIXED_USER_HOME', 'TMPDIR', 'LANG'}
            assert env['HOME'] == env['CFFIXED_USER_HOME'] == env['TMPDIR']
            assert Path(env['HOME']).resolve().is_relative_to(Path(os.environ['TMPDIR']).resolve())
            assert not (Path(env['HOME']).stat().st_mode & 0o077)
            kwargs['stdout'] = subprocess.PIPE
            command = [*argv[:3], str(script)]
            child = subprocess.Popen(command, **kwargs)
            children.append(child)
            # Before the child can consume its pipe or exit, check this exact process.
            args = psutil.Process(child.pid).cmdline()
            check(json.dumps(args), observed + tickets)
            assert args == command, 'unexpected viewer command'
            if action == 'loss':
                events.append(pool.submit(stop_after_edit, child))
            elif action == 'site_first':
                events.append(pool.submit(alert_after_edit, child))
            test = {'marker': marker, 'old': old, 'action': action}
            child.stdin.write(json.dumps(test).encode() + b'\n')
            return child

        @contextmanager
        def home(**kwargs):
            with TemporaryDirectory(**kwargs) as directory:
                homes.append(Path(directory))
                yield directory
                result = file_scan((Path(directory),), observed + tickets)
                assert not result['unreadable_files']
                scans.append(result['files_checked'])

        def opening(origin, ticket):
            tickets.append(ticket)
            opened(ticket)
            return wrapped(origin, ticket)

        helper = SimpleNamespace(
            Popen=spawn,
            PIPE=subprocess.PIPE,
            DEVNULL=subprocess.DEVNULL,
            TimeoutExpired=subprocess.TimeoutExpired,
            SubprocessError=subprocess.SubprocessError,
        )
        events = []
        with (
            ThreadPoolExecutor(max_workers=1) as pool,
            patch.object(module, '_open_window', opening),
            patch.object(module, 'subprocess', helper),
            patch.object(module, 'TemporaryDirectory', home),
        ):
            try:
                yield
            finally:
                for child in children:
                    if child.poll() is None:
                        child.kill()
                        child.wait(timeout=3)
                    if events:
                        events[0].result(timeout=3)
                    with child.stdout:
                        report = child.stdout.read(100)
        assert len(children) == len(homes) == len(tickets) == 1 and not homes[0].exists()
        check(script.read_bytes(), observed + tickets)
        if action == 'loss':
            assert child.returncode == -9 and not report
            return
        if action == 'site_first':
            assert waiting.is_set() and not report and child.returncode is not None
            return
        final = b'settled\n' if delivery else b'closed\n' if action == 'close' else b''
        assert report == b'edited\ncleared\n' + final, (
            action,
            child.returncode,
            len(report),
        )


def exercise(action, states, observed, tickets, scans):
    dest = Destination('owner', 'task', 'lab', 'tab', 'doc', 'https://app.example', 'signup', 'password')
    marker, old = secrets.token_urlsafe(23), secrets.token_urlsafe(23)
    observed.extend((marker, old))
    accepted = []
    checks = []

    def consume(where, value, save):
        assert where == dest and value == marker and save == (action == 'save')
        accepted.append('save' if save else 'use')
        return True

    def choose(where, how):
        assert where == dest
        accepted.append(how)
        return True

    def manage(where, command, value):
        assert where == dest and command == action
        assert value == (marker if command == 'update' else None)
        accepted.append(command)
        return 'updated' if command == 'update' else 'deleted'

    def current():
        checks.append(1)
        if len(checks) == 2:
            if action == 'changed':
                return None
            if action == 'expired':
                req.deadline = req._clock() - 1
        return dest

    req = Request(
        dest,
        current,
        consume,
        ttl=10,
        allow_save=True,
        choose=choose,
        manage=manage,
        field='Kata sandi baru',
        account='Example',
        label='Portal lab',
        project='Example',
    )
    original = channels.LocalForm._claim

    def claim(window, ticket):
        value = original(window, ticket)
        if value:
            observed.append(value)
        return value

    with (
        viewer(channels, marker, old, action, tickets.append, observed, scans),
        patch.object(channels.LocalForm, '_claim', claim),
    ):
        states[action] = channels.desktop(req)
    if action == 'loss':
        assert states[action] == 'channel_offline' and req.status == 'cancelled'
        assert not accepted and len(checks) == 1
        return
    if action in ('changed', 'expired'):
        assert states[action] == req.status == ('expired' if action == 'expired' else 'destination_changed')
        assert not accepted and len(checks) == 2
        return
    if action in ('update', 'delete'):
        assert states[action] == req.status == ('updated' if action == 'update' else 'deleted')
        assert accepted == [action] and len(checks) == 3
        return
    cancelled = action in ('cancel', 'close')
    assert states[action] == req.status == ('cancelled' if cancelled else 'used')
    assert accepted == ([] if cancelled else [action]) and len(checks) >= 2


def run():
    tickets = []
    observed = []
    states = {}
    scans = []
    for action in ACTIONS:
        exercise(action, states, observed, tickets, scans)
    assert len(set(observed)) == 3 * len(ACTIONS) and len(set(tickets)) == len(ACTIONS)
    check(json.dumps(states), observed + tickets)
    assert len(scans) == len(tickets)
    print(
        json.dumps(
            {
                'states': states,
                'claims': len(tickets),
                'closed': len(scans),
                'viewer_argv': len(scans),
                'home_files': scans,
            }
        )
    )


if __name__ == '__main__':
    run()
