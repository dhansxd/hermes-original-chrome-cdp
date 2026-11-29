"""Keep, resume and close the exact window across real Hermes turns."""
import json
import tempfile
import unittest
import uuid
from pathlib import Path

from live_catalog_transfer import Task, test_host
from native_windows import verify_cleanup, window_keys


class KeptWindow(unittest.TestCase):
    def test_resume_same_document_without_affecting_peer(self):
        before = window_keys()
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / 'home'
            with test_host(home, Path(__file__).resolve().parents[1]):
                task, peer = Task(home), Task(home)
                task.browser('navigate', url='https://www.iana.org/about')
                original = task.call('browser_exec', code='print(js("performance.timeOrigin"))')['output']
                kept = task.browser('keep_window')
                self.assertEqual(kept['state'], 'kept')
                task.end()
                task.turn_id = uuid.uuid4().hex
                self.assertEqual(task.browser('list_windows')['windows'][0]['state'], 'parked')
                self.assertEqual(peer.browser('list_windows')['windows'], [])
                result = task.call('browser_exec', session=kept['session'], code='print(js("performance.timeOrigin"))')
                self.assertEqual(result['output'], original)
                closed = task.call('browser_exec', session=kept['session'], site_control=json.dumps({'action':'close_window'}))
                self.assertEqual(closed['state'], 'closed')
                task.end()
        verify_cleanup(before)
