"""Exercise two complete isolated installs, corruption, rollback and failed upgrade."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine import distribution as package
from original_engine.harness import EngineError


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
        assert engine.install(offline=wheels, rebuild=True) == 'installed'
        b = engine.python()
        assert b != a and a.exists()
        (b.parent / 'unexpected').touch()
        assert engine.status() == 'runtime_integrity_error'
        assert engine.rollback() == 'rolled_back'
        assert engine.python() == a
        next(wheels.glob('browser_harness-*.whl')).write_bytes(b'corrupt')
        try:
            engine.install(offline=wheels, rebuild=True)
        except EngineError as e:
            assert str(e) == 'wheel_integrity_error'
        else:
            raise AssertionError('corrupt artifact accepted')
        assert engine.python() == a
        print(json.dumps(dict(offline_install=True, active_preserved=True,
                              failed_upgrade=True, rollback=True, corrupt_wheel_rejected=True)))


if __name__ == '__main__':
    run()
