"""Profile-local upstream Peekaboo CLI. Only an explicit management command installs it."""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import uuid
from pathlib import Path
from urllib.request import urlopen

from .distribution import Distribution, _check_root, _digest, _environment, _run
from .harness import EngineError


def _asset(version):
    if sys.platform != 'darwin' or platform.machine() not in ('arm64', 'x86_64'):
        raise EngineError('peekaboo_requires_macos')
    if version != 'latest' and not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise EngineError('invalid_peekaboo_version')
    tag = 'latest' if version == 'latest' else 'tags/v' + version
    with urlopen('https://api.github.com/repos/openclaw/Peekaboo/releases/' + tag, timeout=30) as response:
        release = json.load(response)
    actual = release['tag_name']
    name = f'peekaboo-macos-{platform.machine()}.tar.gz'
    if not re.fullmatch(r'v\d+\.\d+\.\d+', actual) or version not in (
        'latest',
        actual[1:],
    ):
        raise EngineError('invalid_peekaboo_release')
    for item in release['assets']:
        if item['name'] == name and re.fullmatch('sha256:[0-9a-f]{64}', item.get('digest') or ''):
            return (
                actual[1:],
                f'https://github.com/openclaw/Peekaboo/releases/download/{actual}/{name}',
                item['digest'][7:],
            )
    raise EngineError('peekaboo_asset_unavailable')


def _unpack(url, digest, slot):
    with tempfile.TemporaryFile(dir=slot) as archive:
        with urlopen(url, timeout=90) as response:
            shutil.copyfileobj(response, archive)
        archive.seek(0)
        if hashlib.file_digest(archive, 'sha256').hexdigest() != digest:
            raise EngineError('peekaboo_checksum_mismatch')
        archive.seek(0)
        with tarfile.open(fileobj=archive, mode='r:gz') as package:
            for member in package:
                name = Path(member.name).name
                if not member.isfile() or not (name == 'peekaboo' or name.endswith('.dylib')):
                    continue
                path = slot / name
                with package.extractfile(member) as source, path.open('xb') as output:
                    shutil.copyfileobj(source, output)
                path.chmod(0o700)
                _run(
                    ['/usr/bin/codesign', '--verify', '--strict', str(path)],
                    slot,
                    'peekaboo_invalid_signature',
                )


class PeekabooRuntime(Distribution):
    """Reuse the engine's lock, atomic pointer, immutable releases and rollback."""

    def _manifest(self, item):
        self._descriptor(item)
        if not re.fullmatch(r'\d+\.\d+\.\d+', item.get('version', '')):
            raise EngineError('invalid_runtime_pointer')
        return item['version']

    def version(self):
        return self._manifest(self._read().get('current'))

    def _verify(self, item):
        self._descriptor(item)
        slot = self.root / item['slot']
        _check_root(slot)
        binary = slot / 'peekaboo'
        if not binary.is_file() or not os.access(binary, os.X_OK) or _digest(slot) != item['digest']:
            raise EngineError('runtime_integrity_error')
        return binary

    def executable(self):
        return self._verify(self._read().get('current'))

    def status(self):
        try:
            self.executable()
        except EngineError as error:
            return str(error)
        return 'ready'

    def install(self, *, offline=None, rebuild=False, version=None):
        if offline is not None:
            raise EngineError('wheelhouse_only_for_browser_use')
        with self._write():
            before = self._read()
            old = before.get('current')
            if old and not rebuild and version is None:
                self._verify(old)
                return 'already_current'
            release, url, digest = _asset(version or (self._manifest(old) if old else 'latest'))
            if old and old['lock'] == digest and not rebuild:
                self._verify(old)
                return 'already_current'
            slot = self.root / uuid.uuid4().hex
            slot.mkdir(mode=0o700)
            try:
                _unpack(url, digest, slot)
                with tempfile.TemporaryDirectory(dir=self.root) as scratch:
                    output = subprocess.check_output(
                        [slot / 'peekaboo', '--version'],
                        cwd=scratch,
                        env=_environment(scratch),
                        timeout=15,
                        text=True,
                    )
                if output.split()[:2] != ['Peekaboo', release]:
                    raise EngineError('peekaboo_version_mismatch')
                item = {
                    'slot': slot.name,
                    'lock': digest,
                    'version': release,
                    'digest': _digest(slot),
                }
                self._verify(item)
                self._activate(item, before)
            except BaseException:
                if self._read().get('current', {}).get('slot') != slot.name:
                    shutil.rmtree(slot)
                raise
            return 'installed'
