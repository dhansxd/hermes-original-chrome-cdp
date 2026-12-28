"""Exercise isolated installs, process interruption, dependency loss and repair."""

import json
import multiprocessing
import os
import signal
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine import distribution as package
from original_engine.harness import EngineError


def interrupt(root, wheels, after):
    # Only the isolated build child is terminated. Dependencies are already installed
    # and verified in a fresh slot before the active pointer can change.
    replace = os.replace

    def publish(source, destination):
        if Path(destination) != root / 'active.json':
            return replace(source, destination)
        if after:
            replace(source, destination)
        os.kill(os.getpid(), signal.SIGKILL)

    with patch.object(package.os, 'replace', publish):
        package.Distribution(root).install(offline=wheels, rebuild=True)


def interrupted_build(engine, wheels, after):
    child = multiprocessing.get_context('spawn').Process(target=interrupt, args=(engine.root, wheels, after))
    child.start()
    child.join(240)
    if child.is_alive():
        child.terminate()
        child.join(10)
        raise AssertionError('isolated runtime test worker timed out')
    assert child.exitcode == -signal.SIGKILL
    child.close()
    return package.Distribution(engine.root)


def run():
    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        wheels = root / 'wheels'
        wheels.mkdir()
        for _, wheel in package._artifacts():
            package._download(wheel, wheels, None)
        engine = package.Distribution(root / 'independent runtime')
        assert engine.install(offline=wheels) == 'installed'
        a = engine.python()
        assert engine.install(offline=wheels) == 'already_current'
        assert a == engine.python()
        with patch.object(package, '_publish', side_effect=InterruptedError):
            try:
                engine.install(offline=wheels, rebuild=True)
            except InterruptedError:
                pass
            else:
                raise AssertionError('interrupted update succeeded')
        assert engine.python() == a
        engine = interrupted_build(engine, wheels, False)
        assert engine.python() == a
        engine = interrupted_build(engine, wheels, True)
        b = engine.python()
        assert b != a and a.exists()
        dependency = next((b.parent.parent / 'lib').glob('python*/site-packages/browser_harness/__init__.py'))
        dependency.unlink()
        assert engine.status() == 'runtime_integrity_error'
        assert engine.install(offline=wheels, rebuild=True) == 'installed'
        c = engine.python()
        assert c not in (a, b)
        assert engine.rollback() == 'rolled_back'
        assert engine.python() == a
        assert engine.rollback() == 'rolled_back' and engine.python() == c
        assert engine.rollback() == 'rolled_back' and engine.python() == a
        # Exercise the actual CLI entry point and core imports in the restored
        # slot, without the Hermes interpreter, configuration or credentials.
        package._run([a, '-I', '-B', '-c', """
import importlib.metadata as metadata
import sys
from browser_harness import helpers, run
from browser_use.cli import main
assert any(e.name == 'browser-use' and e.group == 'console_scripts' and e.load() is main
           for e in metadata.distribution('browser-use').entry_points)
sys.path.insert(0, sys.argv[1])
from original_engine import task, router, jobs, windows
assert not any(name.split('.')[0] in {'hermes_agent', 'hermes_cli', 'gateway', 'hermes_constants'}
               for name in sys.modules)
""", str(package.LOCK.parents[1])], root)
        next(wheels.glob('browser_harness-*.whl')).write_bytes(b'corrupt')
        try:
            engine.install(offline=wheels, rebuild=True)
        except EngineError as e:
            assert str(e) == 'wheel_integrity_error'
        else:
            raise AssertionError('corrupt artifact accepted')
        assert engine.python() == a
        print(
            json.dumps(
                dict(
                    offline_install=True,
                    active_preserved=True,
                    interrupted_publications=2,
                    missing_dependency=True,
                    repaired=True,
                    rollback_roundtrip=True,
                    failed_upgrade=True,
                    rollback=True,
                    restored_cli_without_hermes=True,
                    corrupt_wheel_rejected=True,
                )
            )
        )


if __name__ == '__main__':
    run()
