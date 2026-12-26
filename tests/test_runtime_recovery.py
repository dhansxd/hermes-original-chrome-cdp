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

    @staticmethod
    def build(slot, scratch, offline):
        path = slot / 'bin/python'
        path.parent.mkdir()
        path.write_bytes(b'test only, not launched')
        path.chmod(0o700)
        (slot / 'dependency').write_text('present')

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

    def test_old_process_cannot_load_another_releases_artifacts(self):
        lock = self.home / 'next.json'
        lock.write_bytes(distribution.LOCK.read_bytes() + b'\n')
        self.runtime.install()
        with patch.object(distribution, 'LOCK', lock):
            with self.assertRaisesRegex(EngineError, 'engine_lock_changed'):
                list(distribution._artifacts())
            self.assertEqual(self.runtime.status(), 'engine_lock_changed')
            with self.assertRaisesRegex(EngineError, 'engine_lock_changed'):
                self.runtime.install()

    def test_missing_lock_cannot_publish_or_forget_previous(self):
        self.two_slots()
        old = (self.root / 'active.json').read_bytes()
        with patch.object(distribution, 'LOCK', self.home / 'missing.json'):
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
        with self.next_release():
            self.two_slots()
        a.unlink()
        old = (self.root / 'active.json').read_bytes()
        with self.assertRaisesRegex(EngineError, 'runtime_integrity_error'):
            self.runtime.rollback()
        self.assertEqual((self.root / 'active.json').read_bytes(), old)

    def test_lock_switch_during_slot_verification_requires_reload(self):
        self.runtime.install()
        lock = self.home / 'mounted.json'
        saved = distribution.LOCK.read_bytes()
        verify = self.runtime._verify

        def switch(item):
            result = verify(item)
            lock.write_bytes(saved + b'\n')
            return result

        with patch.object(distribution, 'LOCK', lock), patch.object(self.runtime, '_verify', switch):
            for op in (self.runtime.python, self.runtime.install):
                with self.subTest(op=op.__name__):
                    lock.write_bytes(saved)
                    with self.assertRaisesRegex(EngineError, 'engine_lock_changed'):
                        op()

    def test_lock_switch_during_build_does_not_publish_a_mixed_slot(self):
        self.runtime.install()
        pointer = self.root / 'active.json'
        baseline = pointer.read_bytes()
        with self.next_release() as lock:

            def replace_release(*args):
                self.build(*args)
                lock.write_bytes(b'[]')

            with patch.object(distribution, '_build', replace_release):
                with self.assertRaisesRegex(EngineError, 'engine_lock_changed'):
                    self.runtime.install()
        self.assertEqual(pointer.read_bytes(), baseline)
        self.assertEqual(self.runtime.status(), 'ready')

    def test_cross_release_rollback_requires_matching_plugin_and_keeps_active_usable(self):
        self.runtime.install()
        a = self.runtime.python()
        with self.next_release():
            self.runtime.install()
            b = self.runtime.python()
            with self.assertRaisesRegex(EngineError, 'engine_rollback_requires_matching_lock'):
                self.runtime.rollback()
            self.assertEqual(self.runtime.python(), b)
        self.assertEqual(self.runtime.status(), 'engine_upgrade_required')
        self.assertEqual(self.runtime.rollback(), 'rolled_back')
        self.assertEqual(self.runtime.python(), a)

    def test_same_release_rebuild_and_rollback_keep_distinct_release_selectable(self):
        self.runtime.install()
        a = self.runtime.python()
        with self.next_release():
            self.runtime.install()
            b = self.runtime.python()
            self.runtime.install(rebuild=True)
            self.assertEqual(self.runtime.rollback(), 'rolled_back')
            self.assertEqual(self.runtime.python(), b)
        self.assertEqual(self.runtime.rollback(), 'rolled_back')
        self.assertEqual(self.runtime.python(), a)
        with self.next_release():
            self.assertEqual(self.runtime.rollback(), 'rolled_back')
            self.assertEqual(self.runtime.python(), b)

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
