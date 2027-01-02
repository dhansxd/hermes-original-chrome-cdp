"""Profile-local installs and explicit updates. Never run pip on the host."""
from functools import lru_cache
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
import urllib.error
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


def _artifacts(lock=None):
    if (sys.platform != 'darwin' or platform.machine() != 'arm64'
            or sys.implementation.name != 'cpython' or sys.version_info.minor not in range(11, 15)):
        raise EngineError('unsupported_runtime_platform')
    tag = 'cp3' + str(sys.version_info.minor)
    for record in json.loads(_lock_bytes() if lock is None else lock):
        # A resolver report already selected one wheel for this interpreter.
        files = record['files'] if record.get('resolved') else [f for f in record['files'] if f['name'].endswith(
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
        data = source.read(wheel['size'] + 1) if 'size' in wheel else source.read()
    if len(data) != wheel.get('size', len(data)) or hashlib.sha256(data).hexdigest() != wheel['sha256']:
        raise EngineError('wheel_integrity_error')
    dest.write_bytes(data)


def _run(args, root, error='engine_provision_failed'):
    try:
        result = subprocess.run(args, env=_environment(root), cwd=root, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    except subprocess.TimeoutExpired:
        raise EngineError(error) from None
    if result.returncode:
        raise EngineError(error)


def _resolved_lock(report, version):
    records = []
    for item in report['install']:
        meta, download = item['metadata'], item['download_info']
        name = re.sub(r'[-_.]+', '-', meta['name'].lower())
        url = download['url']
        digest = download['archive_info'].get('hashes', {}).get('sha256', '')
        license_id = meta.get('license_expression') or meta.get('license') or next(
            (c for c in meta.get('classifier', []) if c.startswith('License :: ')), None)
        if (item.get('is_direct') or item.get('is_yanked') or not license_id
                or not re.fullmatch(r'[a-z0-9][a-z0-9-]*', name)
                or not re.fullmatch(r'[A-Za-z0-9_.!+~-]+', meta['version'])
                or not url.startswith('https://files.pythonhosted.org/')
                or not re.fullmatch('[0-9a-f]{64}', digest)):
            raise EngineError('invalid_upstream_artifact')
        wheel = dict(name=url.rsplit('/', 1)[-1], url=url, sha256=digest)
        records.append(dict(package=name, version=meta['version'], license=license_id,
                            files=[wheel], resolved=True))
    versions = {r['package']: r['version'] for r in records}
    if len(versions) != len(records) or versions.get('browser-use') != version:
        raise EngineError('incompatible_engine_release')
    return json.dumps(sorted(records, key=lambda r: r['package']), sort_keys=True).encode()


def _resolve(pip, temp, version):
    if version == 'latest':
        try:
            with urlopen('https://pypi.org/pypi/browser-use/json', timeout=30) as response:
                version = json.load(response)['info']['version']
        except (OSError, KeyError, ValueError):
            raise EngineError('engine_resolution_failed') from None
    if not re.fullmatch(r'[0-9][A-Za-z0-9_.!+~-]*', version):
        raise EngineError('invalid_engine_version')
    report = temp / 'resolution.json'
    _run(pip + ['install', '--dry-run', '--ignore-installed', '--only-binary=:all:',
                '--index-url', 'https://pypi.org/simple/', '--report', report,
                'browser-use==' + version], temp, 'engine_resolution_failed')
    return _resolved_lock(json.loads(report.read_bytes()), version)


def _build(slot, temp, offline, lock, version):
    _run([sys.executable, '-I', '-B', '-m', 'venv', '--copies', slot], temp)
    python = slot / 'bin/python'
    pip = [python, '-I', '-B', '-m', 'pip', '--isolated', '--disable-pip-version-check', '--no-cache-dir']
    if version is not None:
        lock = _resolve(pip, temp, version)
    packages = {}
    requirements = []
    for record, wheel in _artifacts(lock):
        try:
            _download(wheel, temp, offline)
        except (urllib.error.URLError, TimeoutError):
            raise EngineError('wheel_download_failed') from None
        packages[record['package']] = record['version']
        requirements.append(record['package'] + '==' + record['version'] + ' --hash=sha256:' + wheel['sha256'])
    req = temp / 'requirements.txt'
    req.write_text('\n'.join(requirements) + '\n')
    _run(pip + ['install', '--no-index', '--only-binary=:all:', '--require-hashes', '--no-deps',
                '--no-compile', '--find-links', temp, '-r', req], temp)
    _run(pip + ['check'], temp, 'engine_dependency_check_failed')
    _run([python, '-I', '-B', '-c',
          'import sys, json, importlib.metadata as m; '
          'from browser_use.cli import main; '
          'assert any(e.name=="browser-use" and e.group=="console_scripts" and e.load() is main '
          'for e in m.distribution("browser-use").entry_points); '
          'assert sys.prefix != sys.base_prefix; '
          'assert all(m.version(k)==v for k,v in json.loads(sys.argv[1]).items())',
          json.dumps(packages)], temp, 'incompatible_engine_release')
    return lock


def _stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@lru_cache(maxsize=16384)
def _file_digest(item, stamp):
    with item.open('rb') as source:
        digest = hashlib.file_digest(source, 'sha256').digest()
        if _stamp(os.fstat(source.fileno())) != stamp:
            raise EngineError('runtime_integrity_error')
        return digest


def _digest(slot):
    value = hashlib.sha256()
    for item in sorted(slot.rglob('*')):
        info = item.lstat()
        if stat.S_ISLNK(info.st_mode):
            raise EngineError('runtime_link_rejected')
        if not stat.S_ISREG(info.st_mode):
            continue
        value.update(item.relative_to(slot).as_posix().encode() + b'\0')
        # Rewalk the slot every time. Reuse only unchanged files on systems
        # where ctime tracks modifications, not file creation.
        read = _file_digest if os.name == 'posix' and info.st_ctime_ns % 1_000_000_000 else _file_digest.__wrapped__
        value.update(read(item, _stamp(info)))
    return value.hexdigest()


def _write_atomic(root, destination, content):
    fd, name = tempfile.mkstemp(dir=root)
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        os.replace(name, destination)
    finally:
        Path(name).unlink(missing_ok=True)


def _publish(root, data):
    _write_atomic(root, root / 'active.json', json.dumps(data, sort_keys=True).encode())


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

    def _manifest(self, item):
        self._descriptor(item)
        if item.get('manifest'):
            slot = self.root / item['slot']
            _check_root(slot)
            path = slot / 'runtime-lock.json'
        else:
            # Slots predating per-installation manifests must remain immutable.
            path = self.root / (item['lock'] + '.json')
            if not path.exists():
                if item['lock'] != PIN:
                    raise EngineError('engine_lock_unavailable')
                return _lock_bytes()
        if path.is_symlink() or not path.is_file():
            raise EngineError('engine_lock_unavailable')
        lock = path.read_bytes()
        if hashlib.sha256(lock).hexdigest() != item['lock']:
            raise EngineError('engine_lock_changed')
        if not any(row['package'] == 'browser-use' for row in json.loads(lock)):
            raise EngineError('incompatible_engine_release')
        return lock

    def version(self):
        lock = self._manifest(self._read().get('current'))
        return next(r['version'] for r in json.loads(lock) if r['package'] == 'browser-use')

    def _intact(self, *candidates):
        # Only retain a known working rollback pointer. Never pick an unrecorded directory,
        # nor delete a damaged slot that another process may still be using.
        for item in candidates:
            try:
                self._manifest(item)
                self._verify(item)
            except (EngineError, OSError):
                continue
            return item
        return None

    def python(self):
        item = self._read().get('current')
        self._manifest(item)
        python = self._verify(item)
        self._manifest(item)
        return python

    def ensure_installed(self):
        """Complete a fresh manager install. Never replace a selected or broken release."""
        if not os.path.lexists(self.root / 'active.json'):
            self.install()  # rechecks under the existing cross-process lock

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

    def install(self, *, offline=None, rebuild=False, version=None):
        if version is not None and (offline is not None or rebuild):
            raise EngineError('invalid_update_options')
        with self._write():
            before = self._read()
            old = before.get('current')
            if old and not old.get('manifest'):
                self._descriptor(old)
                path = self.root / (old['lock'] + '.json')
                if not path.exists():
                    _write_atomic(self.root, path, self._manifest(old))
            if old and version is None and not rebuild:
                self.python()
                return 'already_current'
            lock = None
            if version is None:
                lock = self._manifest(old) if old else _lock_bytes()
            slot = self.root / uuid.uuid4().hex
            slot.mkdir(mode=0o700)
            try:
                with tempfile.TemporaryDirectory(dir=self.root) as scratch:
                    lock = _build(slot, Path(scratch), offline, lock, version)
                (slot / 'runtime-lock.json').write_bytes(lock)
                new = dict(slot=slot.name, lock=hashlib.sha256(lock).hexdigest(),
                           digest=_digest(slot), manifest=True)
                self._verify(new)
                if version is None and not old:
                    _lock_bytes()
                self._activate(new, before)
            except BaseException:
                # Never delete a published slot, including a signal just after replace().
                if self._read().get('current', {}).get('slot') != slot.name:
                    shutil.rmtree(slot)
                raise
            return 'installed'

    def rollback(self):
        with self._write():
            before = self._read()
            previous = before.get('other_lock') or before.get('previous')
            self._manifest(previous)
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
