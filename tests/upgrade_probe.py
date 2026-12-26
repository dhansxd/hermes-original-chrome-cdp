"""One clean process on the shared V36 test profile. Run only from upgrade_path.py."""

import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch
from urllib.parse import urlsplit

import psutil


def run(work, host, version, operation, url, first):
    if (
        not __debug__
        or os.environ.get('OC_DISPOSABLE_TEST') != 'yes'
        or work.parent != Path('/tmp').resolve()
        or not work.name.startswith('oc-upgrade-')
        or work.stat().st_uid != os.getuid()
        or work.stat().st_mode & 0o077
        or Path(sys.prefix).resolve() != work / 'venv'
        or Path(os.environ['HERMES_HOME']) != work / 'bootstrap'
        or urlsplit(url).hostname != '127.0.0.1'
    ):
        raise RuntimeError('Requires an isolated migration lab')

    from hermes_agent.compat import install

    install()
    import hermes_agent
    from isolated_chrome import browser, TestSession
    from native_host import Task, test_host
    from private_window import wait
    from hermes_cli.plugins import get_plugin_manager

    pin = Path(hermes_agent.__file__).resolve().parents[1]
    assert pin == work / host
    package = work / 'plugin'
    home = work / 'profile'
    engine = work / 'engine'
    settings = dict(execution_mode='independent', engine_runtime=str(engine))
    with test_host(home, package, settings=settings, reuse=not first) as provider:
        adapter = sys.modules[type(provider).__module__]
        assert Path(adapter.__file__).resolve().parent == package
        entry = get_plugin_manager()._cli_commands['original-chrome-engine']

        def cli(name, *, failure=None):
            parser = argparse.ArgumentParser()
            entry['setup_fn'](parser)
            args = parser.parse_args([name, '--wheelhouse', str(work / 'wheels')])
            stream = io.StringIO()
            try:
                with contextlib.redirect_stdout(stream):
                    entry['handler_fn'](args)
            except SystemExit as exc:
                if failure is None:
                    raise
                result = json.loads(stream.getvalue())['engine'] if exc.code == 1 else str(exc)
                assert result == failure, result
                return
            assert failure is None, 'unexpected success: ' + name
            return json.loads(stream.getvalue())['engine']

        pointer = engine / 'active.json'
        if operation == 'install' and not first:
            # Incomplete offline update on the same root; no new active pointer.
            before = pointer.read_bytes()
            cli('status', failure='engine_upgrade_required')
            (wheel,) = (work / 'wheels').glob(f'browser_harness-{version}-*.whl')
            hidden = wheel.rename(wheel.with_suffix('.withheld'))
            try:
                cli('install', failure='wheel_missing')
            finally:
                hidden.rename(wheel)
            assert pointer.read_bytes() == before
        if operation == 'repair':
            assert cli('status') == 'ready'
            before = pointer.read_bytes()
            current = engine / json.loads(before)['current']['slot']
            (dependency,) = (current / 'lib').glob('python*/site-packages/browser_harness/__init__.py')
            assert dependency.resolve().is_relative_to(work / 'engine')
            dependency.unlink()
            cli('status', failure='runtime_integrity_error')
            cli('install', failure='runtime_integrity_error')
            assert pointer.read_bytes() == before
            operation = 'rebuild'
        if operation != 'status':
            assert cli(operation) == ('rolled_back' if operation == 'rollback' else 'installed')
        assert cli('status') == 'ready'
        if operation == 'install' and not first:
            old = pointer.read_bytes()
            cli('rollback', failure='engine_rollback_requires_matching_lock')
            assert pointer.read_bytes() == old and cli('status') == 'ready'

        with browser(initialized=True) as lab:
            provider.data = lab.data

            def factory(data, profile, *, profile_identity, desktop, check_device):
                assert data == lab.data and profile == 'Default' and desktop is None
                session = TestSession(lab)
                session.profile_identity = profile_identity
                session.check_device = check_device
                return session

            wait(lambda: (lab.data / 'Local State').is_file())
            before = lab.pages()
            with patch.object(adapter, 'ChromeSession', factory):
                client = Task(home)
                try:
                    first_call = client.call('original_chrome', action='inspect')
                    (task,) = provider.independent.values()
                    assert task.engine.target == first_call['target']
                    assert task.engine.python.parent.parent.parent == engine
                    slot = task.engine.python.parent.parent.name
                    actual = subprocess.check_output(
                        [
                            task.engine.python,
                            '-I',
                            '-B',
                            '-c',
                            'import importlib.metadata as m;print(m.version("browser-harness"))',
                        ],
                        env=task.engine.env,
                        text=True,
                        timeout=10,
                    ).strip()
                    assert actual == version
                    # A user-opened page in the disposable browser. Never alter Main URL policy.
                    wire = lab.control
                    sid = wire.call('Target.attachToTarget', dict(targetId=task.engine.target, flatten=True))[
                        'sessionId'
                    ]
                    try:
                        wire.call('Page.navigate', dict(url=url), sid)
                        wait(
                            lambda: wire.call(
                                'Runtime.evaluate',
                                dict(
                                    expression="document.readyState==='complete' && !!document.getElementById('view')",
                                    returnByValue=True,
                                ),
                                sid,
                            )['result'].get('value')
                        )
                    finally:
                        wire.call('Target.detachFromTarget', dict(sessionId=sid))
                    answer = client.call(
                        'original_chrome',
                        action='act',
                        intent=dict(origin=url, action='reports.open', label='Report', expect='Report ready'),
                    )
                    assert answer['route'] == ('dom' if first else 'learned'), answer['route']
                    assert answer['status'] == 'verified'
                    state = task.identity.prepare_workspace()
                    assert state.is_relative_to(home / 'plugin-data')
                    effects = sys.modules[type(task).__module__.rsplit('.', 1)[0] + '.effects']
                    emissions = []

                    def submit():
                        assert first, 'prior effect replayed'
                        emissions.append(True)

                    outcome = effects.effect(
                        state,
                        url,
                        'team',
                        'submit',
                        'pending',
                        'event',
                        inspect=lambda: 'ready',
                        act=submit,
                        active=lambda: True,
                    )
                    assert outcome['status'] == 'held' and len(emissions) == int(first)
                    files = [state / 'automations.sqlite3', state / 'catalog.sqlite3', home / 'config.yaml']
                    ids = [f.stat().st_ino for f in files]
                    proc = task.engine.proc
                    fixed = task.engine.fixed.process
                finally:
                    client.end()
                assert not provider.independent and not provider.sessions
                assert proc.poll() is not None and fixed.poll() is not None and lab.pages() == before
    parent = psutil.Process()
    until = time.monotonic() + 4
    while parent.children(recursive=True) and time.monotonic() < until:
        time.sleep(0.05)
    assert not parent.children(recursive=True)
    print(
        'V36 '
        + json.dumps(
            dict(
                route=answer['route'],
                slot=slot,
                inodes=ids,
                emissions=len(emissions),
                host_source=hashlib.sha256((pin / 'agent/agent_init.py').read_bytes()).hexdigest(),
            )
        )
    )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), *sys.argv[2:6], sys.argv[6] == 'first')
