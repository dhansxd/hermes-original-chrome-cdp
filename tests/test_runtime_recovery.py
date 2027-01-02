"""A deliberate repair must preserve the previous *working* runtime for rollback."""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import contextmanager
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine import distribution
from original_engine.harness import EngineError


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.home / 'engine'
        self.runtime = distribution.Distribution(self.root)
        self.enterContext(patch.object(distribution, '_build', self.build))

    def test_first_use_installs_once_and_respects_the_selected_release(self):
        self.assertEqual(self.runtime.status(), 'engine_not_installed')
        self.assertFalse(self.root.exists())
        self.runtime.ensure_installed()
        self.assertEqual(self.runtime.status(), 'ready')
        self.runtime.install(version='1.0.11')
        selected = self.runtime.python()
        with patch.object(self.runtime, 'install') as install:
            self.runtime.ensure_installed()
            self.assertEqual(self.runtime.python(), selected)
            (self.root / 'active.json').write_text('broken')
            self.runtime.ensure_installed()
            self.assertEqual(self.runtime.status(), 'invalid_runtime_pointer')
            install.assert_not_called()

    @staticmethod
    def build(slot, scratch, offline, lock, version):
        path = slot / 'bin/python'
        path.parent.mkdir()
        path.write_bytes(b'test only, not launched')
        path.chmod(0o700)
        (slot / 'dependency').write_text('present')
        if version:
            records = json.loads(distribution.LOCK.read_bytes())
            next(p for p in records if p['package'] == 'browser-use')['version'] = version
            return json.dumps(records).encode()
        return lock

    def two_slots(self):
        self.runtime.install()
        a = self.runtime.python()
        self.runtime.install(rebuild=True)
        b = self.runtime.python()
        self.assertNotEqual(a, b)
        return a, b

    @contextmanager
    def next_release(self):
        lock = self.home / 'next.json'
        lock.write_bytes(distribution.LOCK.read_bytes() + b'\n')
        with (
            patch.object(distribution, 'LOCK', lock),
            patch.object(distribution, 'PIN', hashlib.sha256(lock.read_bytes()).hexdigest()),
        ):
            yield lock

    def test_same_size_file_change_invalidates_runtime_digest(self):
        source = self.home / 'runtime'
        source.write_bytes(b'one')
        first = distribution._digest(self.home)
        with patch.object(hashlib, 'file_digest', wraps=hashlib.file_digest) as read:
            self.assertEqual(distribution._digest(self.home), first)
            if os.name == 'posix' and source.stat().st_ctime_ns % 1_000_000_000:
                read.assert_not_called()
        source.write_bytes(b'two')
        self.assertNotEqual(distribution._digest(self.home), first)

    def test_old_process_cannot_bootstrap_another_releases_artifacts(self):
        lock = self.home / 'next.json'
        lock.write_bytes(distribution.LOCK.read_bytes() + b'\n')
        with patch.object(distribution, 'LOCK', lock):
            with self.assertRaisesRegex(EngineError, 'engine_lock_changed'):
                list(distribution._artifacts())
            with self.assertRaisesRegex(EngineError, 'engine_lock_changed'):
                self.runtime.install()

    def test_missing_runtime_lock_cannot_publish_or_forget_previous(self):
        a, b = self.two_slots()
        old = (self.root / 'active.json').read_bytes()
        for path in (a, b):
            (path.parent.parent / 'runtime-lock.json').unlink()
        self.assertEqual(self.runtime.status(), 'engine_lock_unavailable')
        for action in (self.runtime.rollback, self.runtime.install):
            with self.assertRaisesRegex(EngineError, 'engine_lock_unavailable'):
                action()
        self.assertEqual((self.root / 'active.json').read_bytes(), old)

    def test_missing_offline_artifact_never_falls_back_to_network(self):
        wheel = {'name': 'runtime-1-py3-none-any.whl'}
        with patch.object(distribution, 'urlopen', side_effect=AssertionError):
            with self.assertRaisesRegex(EngineError, '^wheel_missing$'):
                distribution._download(wheel, self.home, self.home / 'offline')

    def test_unverified_alternate_is_not_selected(self):
        self.runtime.install()
        a = self.runtime.python()
        self.runtime.install(version='1.0.11')
        a.unlink()
        old = (self.root / 'active.json').read_bytes()
        with self.assertRaisesRegex(EngineError, 'runtime_integrity_error'):
            self.runtime.rollback()
        self.assertEqual((self.root / 'active.json').read_bytes(), old)

    def test_runtime_lock_switch_during_slot_verification_is_rejected(self):
        self.runtime.install()
        lock = self.runtime.python().parent.parent / 'runtime-lock.json'
        saved = distribution.LOCK.read_bytes()
        verify = self.runtime._verify

        def switch(item):
            result = verify(item)
            lock.write_bytes(saved + b'\n')
            return result

        with patch.object(self.runtime, '_verify', switch):
            for op in (self.runtime.python, self.runtime.install):
                with self.subTest(op=op.__name__):
                    lock.write_bytes(saved)
                    with self.assertRaisesRegex(EngineError, 'engine_lock_changed'):
                        op()

    def test_lock_switch_during_build_does_not_publish_a_mixed_slot(self):
        pointer = self.root / 'active.json'
        with self.next_release() as lock:

            def replace_release(*args):
                data = self.build(*args)
                lock.write_bytes(b'[]')
                return data

            with patch.object(distribution, '_build', replace_release):
                with self.assertRaisesRegex(EngineError, 'engine_lock_changed'):
                    self.runtime.install()
        self.assertFalse(pointer.exists())
        self.assertEqual(self.runtime.status(), 'engine_not_installed')

    def test_update_rebuild_and_rollback_are_independent_of_plugin_release(self):
        self.runtime.install()
        a = self.runtime.python()
        self.runtime.install(version='1.0.11')
        b = self.runtime.python()
        with self.next_release():
            self.assertEqual(self.runtime.install(), 'already_current')
            self.assertEqual(self.runtime.python(), b)
            self.assertEqual(self.runtime.version(), '1.0.11')
            self.assertEqual(self.runtime.rollback(), 'rolled_back')
            self.assertEqual(self.runtime.python(), a)
        self.assertEqual(self.runtime.rollback(), 'rolled_back')
        self.assertEqual(self.runtime.python(), b)

    def test_same_release_rebuild_and_rollback_keep_distinct_release_selectable(self):
        self.runtime.install()
        a = self.runtime.python()
        self.runtime.install(version='1.0.11')
        self.runtime.install(rebuild=True)
        b = self.runtime.python()
        self.assertEqual(self.runtime.version(), '1.0.11')
        self.assertEqual(self.runtime.rollback(), 'rolled_back')
        self.assertEqual(self.runtime.python(), a)
        with self.next_release():
            self.assertEqual(self.runtime.rollback(), 'rolled_back')
            self.assertEqual(self.runtime.python(), b)

    def test_installed_legacy_slot_usable_and_recoverable(self):
        self.root.mkdir(mode=0o700)
        slot = self.root / ('1' * 32)
        slot.mkdir(mode=0o700)
        self.build(slot, None, None, None, None)
        data = dict(slot=slot.name, lock=distribution.PIN, digest=distribution._digest(slot))
        (self.root / 'active.json').write_text(json.dumps(dict(format=1, current=data)))
        self.assertEqual(self.runtime.python(), slot / 'bin/python')
        self.runtime.install(version='1.0.11')
        with self.next_release():
            self.runtime.rollback()
            self.assertEqual(self.runtime.python(), slot / 'bin/python')

    def test_rollback_cannot_select_an_old_harness_only_install(self):
        first, second = self.two_slots()
        lock = first.parent.parent / 'runtime-lock.json'
        lock.write_text(json.dumps([r for r in json.loads(lock.read_bytes()) if r['package'] != 'browser-use']))
        pointer = self.runtime._read()
        pointer['previous'].update(lock=hashlib.sha256(lock.read_bytes()).hexdigest(),
                                   digest=distribution._digest(first.parent.parent))
        (self.root / 'active.json').write_text(json.dumps(pointer))
        with self.assertRaisesRegex(EngineError, 'incompatible_engine_release'):
            self.runtime.rollback()
        self.assertEqual(self.runtime.python(), second)

    def test_latest_uses_exact_pypi_release_and_binary_only_resolution(self):
        import io
        with patch.object(distribution, 'urlopen', return_value=io.BytesIO(
                b'{"info":{"version":"1.0.12"}}')), patch.object(distribution, '_run') as run:
            (self.home / 'resolution.json').write_text('{"install":[]}')
            with self.assertRaisesRegex(EngineError, 'incompatible_engine_release'):
                distribution._resolve(['pip'], self.home, 'latest')
            self.assertIn('browser-use==1.0.12', run.call_args.args[0])
            self.assertIn('--only-binary=:all:', run.call_args.args[0])
            self.assertIn('--dry-run', run.call_args.args[0])

    def test_resolver_validates_version_source_and_hash(self):
        rows = []
        for p, wheel in distribution._artifacts():
            if p['package'] in ('browser-use', 'browser-harness'):
                rows.append(dict(metadata=dict(name=p['package'], version=p['version'], license=p['license']),
                                 download_info=dict(url=wheel['url'], archive_info=dict(hashes=dict(sha256=wheel['sha256'])))))
        version = next(r['metadata']['version'] for r in rows if r['metadata']['name'] == 'browser-use')
        result = distribution._resolved_lock(dict(install=rows), version)
        self.assertEqual(len(list(distribution._artifacts(result))), 2)
        with self.assertRaisesRegex(EngineError, 'incompatible_engine_release'):
            distribution._resolved_lock(dict(install=rows), '0.0.0')
        for bad in [dict(url='https://example.org/file.whl'), dict(archive_info={'hashes': {}})]:
            with patch.dict(rows[0]['download_info'], bad), self.assertRaisesRegex(EngineError, 'invalid_upstream'):
                distribution._resolved_lock(dict(install=rows), version)

    def test_update_failure_leaves_old_runtime_and_pointer(self):
        self.runtime.install()
        a = self.runtime.python()
        before = (self.root / 'active.json').read_bytes()
        with patch.object(distribution, '_build', side_effect=EngineError('engine_provision_failed')):
            with self.assertRaisesRegex(EngineError, 'engine_provision_failed'):
                self.runtime.install(version='1.0.11')
        self.assertEqual((self.root / 'active.json').read_bytes(), before)
        self.assertEqual(self.runtime.python(), a)
        self.assertEqual(list(self.root.glob('*/bin/python')), [a])

    def test_missing_dependency_repair_retains_older_healthy_slot(self):
        a, b = self.two_slots()
        (b.parent.parent / 'dependency').unlink()
        self.assertEqual(self.runtime.status(), 'runtime_integrity_error')
        with self.assertRaisesRegex(EngineError, 'runtime_integrity_error'):
            self.runtime.install()
        self.assertEqual(self.runtime.install(rebuild=True), 'installed')
        c = self.runtime.python()
        self.assertNotIn(c, (a, b))
        self.assertEqual(self.runtime.rollback(), 'rolled_back')
        self.assertEqual(self.runtime.python(), a)
        self.assertEqual(self.runtime.rollback(), 'rolled_back')
        self.assertEqual(self.runtime.python(), c)
        self.assertTrue(b.is_file())  # no arbitrary slot removal

    def test_failed_repair_does_not_forfeit_rollback(self):
        a, b = self.two_slots()
        b.unlink()
        old = (self.root / 'active.json').read_bytes()
        with patch.object(distribution, '_publish', side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                self.runtime.install(rebuild=True)
        self.assertEqual((self.root / 'active.json').read_bytes(), old)
        self.assertEqual(self.runtime.rollback(), 'rolled_back')
        self.assertEqual(self.runtime.python(), a)
        self.assertIsNone(self.runtime._read()['previous'])

    def test_broken_previous_slot_cannot_replace_current(self):
        a, b = self.two_slots()
        a.unlink()
        with self.assertRaisesRegex(EngineError, 'runtime_integrity_error'):
            self.runtime.rollback()
        self.assertEqual(self.runtime.python(), b)

    def test_bad_descriptor_is_rejected_before_path_use(self):
        self.root.mkdir(mode=0o700)
        pointer = self.root / 'active.json'
        for current in ([1], {'slot': int('1' * 32), 'lock': distribution.PIN}, {'slot': '1' * 32}):
            pointer.write_text(json.dumps({'format': 1, 'current': current}))
            with self.assertRaisesRegex(EngineError, 'invalid_runtime_pointer'):
                self.runtime.python()

    def test_nonregular_pointer_fails_without_read(self):
        self.root.mkdir(mode=0o700)
        pipe = self.root / 'active.json'
        os.mkfifo(pipe, 0o600)
        guard = os.open(pipe, os.O_RDWR | os.O_NONBLOCK)
        try:
            # Keep this regression test bounded on the old implementation too.
            with patch.object(Path, 'read_text', side_effect=AssertionError('unsafe path read')):
                self.assertEqual(self.runtime.status(), 'invalid_runtime_pointer')
        finally:
            os.close(guard)
