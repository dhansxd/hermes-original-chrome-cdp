"""Atomic, explicit installs. Never run pip on the host or select ambient packages."""
import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

from .harness import EngineError

LOCK = Path(__file__).with_name('wheels.json')
try:
    PIN = hashlib.sha256(LOCK.read_bytes()).hexdigest()
except OSError:
    # A damaged/missing optional runtime must not prevent native provider import.
    PIN = None
_FORMAT = 1


def _lock_bytes():
    # A host process can outlive an in-place plugin update. Never build the new
    # wheel set under the old module's pin, or publish from stale code.
    try:
        data = LOCK.read_bytes()
    except OSError:
        raise EngineError('engine_lock_unavailable') from None
    if hashlib.sha256(data).hexdigest() != PIN:
        raise EngineError('engine_lock_changed')
    return data


def _check_root(root):
    if (not root.is_absolute() or root.is_symlink() or not root.is_dir() or
            root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077):
        raise EngineError('unsafe_runtime_directory')


def _environment(root):
    return dict(HOME=str(root), TMPDIR=str(root), PATH=os.defpath, LANG='en_US.UTF-8',
                PIP_CONFIG_FILE=os.devnull, BH_HOME=str(root), BH_TELEMETRY='0',
                BH_UPDATE_CHECK='0', BH_RECORD='0', DO_NOT_TRACK='1', ANONYMIZED_TELEMETRY='false')


def _artifacts():
    if (sys.platform != 'darwin' or platform.machine() != 'arm64'
            or sys.implementation.name != 'cpython' or sys.version_info.minor not in range(11, 15)):
        raise EngineError('unsupported_runtime_platform')
    tag = 'cp3' + str(sys.version_info.minor)
    for record in json.loads(_lock_bytes()):
        files = [f for f in record['files'] if f['name'].endswith(
            ('-py3-none-any.whl', '-py2.py3-none-any.whl', '-cp311-abi3-macosx_11_0_arm64.whl',
             f'-{tag}-{tag}-macosx_11_0_arm64.whl'))]
        if len(files) != 1 or not record['license']:
            raise EngineError('missing_runtime_artifact')
        wheel = files[0]
        yield dict(record, version=wheel.get('version', record['version'])), wheel


def _download(wheel, folder, offline):
    name = wheel['name']
    if not re.fullmatch(r'[A-Za-z0-9_.-]+\.whl', name):
        raise EngineError('invalid_wheel_name')
    dest = folder / name
    if offline is not None:
        try:
            source = (Path(offline) / name).open('rb')
        except FileNotFoundError:
            raise EngineError('wheel_missing') from None
    elif wheel['url'].startswith('https://files.pythonhosted.org/'):
        source = urlopen(wheel['url'], timeout=30)
    else:
        raise EngineError('untrusted_wheel_source')
    with source:
        data = source.read(wheel['size'] + 1)
    if len(data) != wheel['size'] or hashlib.sha256(data).hexdigest() != wheel['sha256']:
        raise EngineError('wheel_integrity_error')
    dest.write_bytes(data)


def _run(args, root):
    result = subprocess.run(args, env=_environment(root), cwd=root, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    if result.returncode:
        raise EngineError('engine_provision_failed')


def _build(slot, temp, offline):
    packages = {}
    requirements = []
    for record, wheel in _artifacts():
        _download(wheel, temp, offline)
        packages[record['package']] = record['version']
        requirements.append(record['package'] + '==' + record['version'] + ' --hash=sha256:' + wheel['sha256'])
    req = temp / 'requirements.txt'
    req.write_text('\n'.join(requirements) + '\n')
    _run([sys.executable, '-I', '-B', '-m', 'venv', '--copies', slot], temp)
    python = slot / 'bin/python'
    pip = [python, '-I', '-B', '-m', 'pip', '--isolated', '--disable-pip-version-check', '--no-cache-dir']
    _run(pip + ['install', '--no-index', '--only-binary=:all:', '--require-hashes', '--no-deps',
                '--no-compile', '--find-links', temp, '-r', req], temp)
    _run(pip + ['check'], temp)
    _run([python, '-I', '-B', '-c',
          'import sys, json, importlib.metadata as m; from browser_harness import helpers; '
          'from browser_use.cli import main; '
          'assert any(e.name=="browser-use" and e.group=="console_scripts" and e.load() is main '
          'for e in m.distribution("browser-use").entry_points); '
          'assert sys.prefix != sys.base_prefix; '
          'assert all(m.version(k)==v for k,v in json.loads(sys.argv[1]).items()); '
          'assert all(callable(getattr(helpers, k)) for k in ("switch_tab","current_tab","goto_url","new_tab","js"))',
          json.dumps(packages)], temp)


def _digest(slot):
    value = hashlib.sha256()
    for item in sorted(slot.rglob('*')):
        if item.is_symlink():
            raise EngineError('runtime_link_rejected')
        if not item.is_file():
            continue
        value.update(item.relative_to(slot).as_posix().encode() + b'\0')
        with item.open('rb') as source:
            value.update(hashlib.file_digest(source, 'sha256').digest())
    return value.hexdigest()


def _publish(root, data):
    fd, name = tempfile.mkstemp(dir=root)
    try:
        with os.fdopen(fd, 'w') as output:
            json.dump(data, output, sort_keys=True)
            output.flush()
            os.fsync(output.fileno())
        _lock_bytes()
        os.replace(name, root / 'active.json')
    finally:
        Path(name).unlink(missing_ok=True)


class Distribution:
    """Only publish a complete slot. Keep old immutable slots for in-flight jobs and rollback."""
    def __init__(self, root):
        self.root = Path(root)
        if not self.root.is_absolute():
            raise EngineError('invalid_runtime_path')

    @contextmanager
    def _write(self):
        import fcntl
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        _check_root(self.root)
        fd = os.open(self.root / '.update', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'r+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def _read(self):
        if not self.root.exists():
            return {}
        _check_root(self.root)
        pointer = self.root / 'active.json'
        try:
            fd = os.open(pointer, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return {}
        except OSError:
            raise EngineError('invalid_runtime_pointer') from None
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or not 0 < info.st_size <= 4096):
                raise EngineError('invalid_runtime_pointer')
            data = json.loads(os.read(fd, info.st_size))
        except (OSError, ValueError, RecursionError):
            raise EngineError('invalid_runtime_pointer') from None
        finally:
            os.close(fd)
        if (not isinstance(data, dict) or type(data.get('format')) is not int
                or data['format'] != _FORMAT or not isinstance(data.get('current'), dict)):
            raise EngineError('invalid_runtime_pointer')
        return data

    @staticmethod
    def _descriptor(item):
        if item is None:
            raise EngineError('engine_not_installed')
        if not isinstance(item, dict) or any(
                not isinstance(item.get(field), str)
                or not re.fullmatch('[a-f0-9]{%d}' % length, item[field])
                for field, length in (('slot', 32), ('lock', 64), ('digest', 64))):
            raise EngineError('invalid_runtime_pointer')

    def _verify(self, item):
        self._descriptor(item)
        slot = self.root / item['slot']
        _check_root(slot)
        python = slot / 'bin/python'
        if not python.is_file() or not os.access(python, os.X_OK) or _digest(slot) != item.get('digest'):
            raise EngineError('runtime_integrity_error')
        return python

    def _intact(self, *candidates):
        # Only retain a known working rollback pointer. Never pick an unrecorded directory,
        # nor delete a damaged slot that another process may still be using.
        for item in candidates:
            try:
                self._verify(item)
            except (EngineError, OSError):
                continue
            return item
        return None

    def python(self):
        _lock_bytes()
        item = self._read().get('current')
        self._descriptor(item)
        if item['lock'] != PIN:
            raise EngineError('engine_upgrade_required')
        python = self._verify(item)
        _lock_bytes()
        return python

    def _activate(self, item, before):
        # A rebuild of B after upgrading A -> B must preserve both the latest
        # intact B and one known A. Never search unrecorded directories.
        history = [entry for name in ('current', 'previous', 'other_lock')
                   if isinstance((entry := before.get(name)), dict) and entry.get('slot') != item['slot']]
        previous = self._intact(*history)
        data = dict(format=_FORMAT, current=item, previous=previous)
        if previous and previous['lock'] == item['lock']:
            other = self._intact(*(entry for entry in history if entry.get('lock') != item['lock']))
            if other:
                data['other_lock'] = other
        _publish(self.root, data)

    def install(self, *, offline=None, rebuild=False):
        with self._write():
            _lock_bytes()
            before = self._read()
            old = before.get('current')
            if old and old.get('lock') == PIN and not rebuild:
                self._verify(old)
                _lock_bytes()
                return 'already_current'
            slot = self.root / uuid.uuid4().hex
            slot.mkdir(mode=0o700)
            try:
                with tempfile.TemporaryDirectory(dir=self.root) as scratch:
                    _build(slot, Path(scratch), offline)
                new = dict(slot=slot.name, lock=PIN, digest=_digest(slot))
                self._verify(new)
                self._activate(new, before)
            except BaseException:
                # Never delete a published slot, including a signal just after replace().
                if self._read().get('current', {}).get('slot') != slot.name:
                    shutil.rmtree(slot)
                raise
            return 'installed'

    def rollback(self):
        with self._write():
            _lock_bytes()
            before = self._read()
            previous = before.get('previous')
            self._descriptor(previous)
            if previous['lock'] != PIN:
                other = before.get('other_lock')
                if not isinstance(other, dict) or other.get('lock') != PIN:
                    raise EngineError('engine_rollback_requires_matching_lock')
                previous = other
            self._verify(previous)
            self._activate(previous, before)
            return 'rolled_back'

    def status(self):
        try:
            self.python()
        except EngineError as error:
            return str(error)
        except (TypeError, ValueError, OSError, AttributeError):
            return 'invalid_runtime_pointer'
        return 'ready'
