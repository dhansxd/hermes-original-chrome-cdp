"""Regression checks on public pages through native Hermes and installed Chrome."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from live_catalog_transfer import Task, test_host
from native_windows import verify_cleanup, window_keys


class PublicActions(unittest.TestCase):
    def setUp(self):
        before = window_keys()
        self.addCleanup(verify_cleanup, before)
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.home = Path(root) / 'home'
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        self.enterContext(test_host(self.home, source))

    def task(self):
        task = Task(self.home)
        self.addCleanup(task.end)
        return task

    def test_offscreen_footer_reused_by_second_task(self):
        for source in ('dom', 'catalog'):
            task = self.task()
            task.browser('navigate', url='https://www.python.org/about/')
            result = task.browser('click', target='Privacy Notice')
            self.assertEqual(result['source'], source)
            observed = task.call('browser_exec', code='print(js("location.pathname"))')
            self.assertEqual(observed['output'].strip(), '/python.org/Privacy-Notice/')

    def test_multiline_input_round_trip(self):
        task = self.task()
        task.browser('navigate', url='https://httpbin.org/forms/post')
        value = 'السطر الأول\n\nBaris ketiga'
        task.browser('type', selector='textarea', text=value)
        observed = task.call('browser_exec', code="""import json
print(json.dumps(js("document.querySelector('textarea').value")))""")
        self.assertEqual(json.loads(observed['output']), value)
