"""A deliberate repair must preserve the previous *working* runtime for rollback."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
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
