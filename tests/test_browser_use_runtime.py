"""Check the distribution and CLI boundary without connecting to a browser."""
import json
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

    def test_reject_unrelated_daemon_and_replacement(self):
        engine = BrowserUse(sys.executable, Mock())
        engine.root = Path('/tmp')
        engine.proc = Mock(pid=42)
        engine.proc.poll.return_value = None
        with patch('original_engine.harness.socket.socket') as sock, patch('psutil.Process') as process:
            read = sock.return_value.__enter__.return_value.makefile.return_value.__enter__.return_value.readline
            read.return_value = json.dumps(dict(pid=100, browser_kind='cdp', pong=True))
            child = process.return_value
            child.pid = 100
            child.ppid.return_value = 41
            self.assertFalse(engine._owns_socket())
            self.assertIsNone(engine._transport)
            child.ppid.return_value = 42
            child.is_running.return_value = True
            self.assertTrue(engine._owns_socket())
            read.return_value = json.dumps(dict(pid=101, browser_kind='cdp', pong=True))
            self.assertFalse(engine._owns_socket())
            child.is_running.return_value = False
            read.return_value = json.dumps(dict(pid=100, browser_kind='cdp', pong=True))
            self.assertFalse(engine._owns_socket())
