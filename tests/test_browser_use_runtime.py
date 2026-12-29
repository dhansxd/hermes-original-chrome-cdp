"""Check the distribution and CLI boundary without connecting to a browser."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine import distribution
from original_engine.harness import BrowserUse
from original_engine.task import Identity, Task


class BrowserUseRuntime(unittest.TestCase):
    def test_release_lock_has_one_artifact_per_supported_interpreter(self):
        for minor in range(11, 15):
            with self.subTest(minor=minor), patch.object(distribution.sys, 'platform', 'darwin'), \
                    patch.object(distribution.platform, 'machine', return_value='arm64'), \
                    patch.object(distribution.sys, 'version_info', Mock(minor=minor)):
                rows = list(distribution._artifacts())
                names = [package['package'] for package, _ in rows]
                self.assertEqual(len(names), len(set(names)))
                self.assertIn('browser-use', names)
                self.assertIn('browser-harness', names)
                for package, file in rows:
                    self.assertTrue(file['url'].endswith('/' + file['name']))
                    self.assertIn('-' + package['version'] + '-', file['name'])
                    self.assertRegex(file['sha256'], '^[0-9a-f]{64}$')

    def test_task_and_replacement_use_browser_use(self):
        t = Task(Identity(Path('/tmp'), 'turn', 'task', 'local', 'Default'), sys.executable, Mock())
        for engine in (t.engine, t.engine.replacement('owned')):
            self.assertIsInstance(engine, BrowserUse)
            self.assertIn('from browser_use.cli import main', engine._entry)
            self.assertNotIn('browser_harness.run', engine._entry)

    def test_cli_must_confirm_the_named_cdp_connection_before_becoming_ready(self):
        import os
        import socket
        from original_engine.fixed import _PROGRAM

        for name, kind, current, expected in [('other','cdp',True,b''), ('test','local',True,b''),
                                               ('test','cdp',False,b''), ('test','cdp',True,b'R')]:
            with self.subTest(name=name, kind=kind, current=current):
                parent, child = socket.socketpair()
                with parent, patch.dict(os.environ, OC_COMMAND_PIPE=str(child.detach()), BU_NAME='test'):
                    parent.shutdown(socket.SHUT_WR)
                    exec(_PROGRAM, dict(list_browsers=lambda: [dict(name=name, kind=kind, current=current)]))
                    self.assertEqual(parent.recv(1), expected)
