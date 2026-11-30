"""Regression checks on public pages through native Hermes and installed Chrome."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from native_host import Task, test_host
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

    def test_offscreen_footer_with_native_input(self):
        task = self.task()
        task.run("goto_url('https://www.python.org/about/')")
        task.run("""selector = 'footer a[href*="Privacy-Notice"]'
wait_for_element(selector, timeout=20)
point = js("(()=>{const e=document.querySelector('footer a[href*=Privacy-Notice]');e.scrollIntoView({block:'center'});const b=e.getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2]})()")
click_at_xy(*point)
wait_for_load()
print(js("location.pathname"))""")
        self.assertEqual(task.run('print(js("location.pathname"))').strip(), '/python.org/Privacy-Notice/')

    def test_multiline_input_round_trip(self):
        task = self.task()
        task.run("goto_url('https://httpbin.org/forms/post'); wait_for_element('textarea', timeout=20)")
        value = 'السطر الأول\n\nBaris ketiga'
        task.run(f"""js("document.querySelector('textarea').focus()")
type_text({value!r})""")
        observed = task.run("""import json
print(json.dumps(js("document.querySelector('textarea').value")))""")
        self.assertEqual(json.loads(observed), value)

    def test_kept_window_resumes_then_closes_in_same_conversation(self):
        import uuid

        task = self.task()
        task.run("goto_url('https://www.iana.org/about'); wait_for_load()")
        marker = task.run('print(js("performance.timeOrigin"))').strip()
        kept = task.call('chrome_profiles', action='keep_window')
        session = kept['session']
        task.end()

        task.turn_id = uuid.uuid4().hex
        windows = task.call('chrome_profiles', action='list_windows')['windows']
        self.assertEqual([row['session'] for row in windows], [session])
        resumed = task.call('browser_exec', session=session, code='print(js("performance.timeOrigin"))')
        self.assertEqual(resumed['output'].strip(), marker)
        closed = task.call('chrome_profiles', action='close_window', session=session)
        self.assertEqual(closed['state'], 'closed')
        self.assertEqual(task.call('chrome_profiles', action='list_windows')['windows'], [])
