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
        self.provider = self.enterContext(test_host(self.home, source))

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

    def test_owned_popup_and_regular_tab_survive_keep_and_close_together(self):
        import uuid

        task, peer = self.task(), self.task()
        for agent in (task, peer):
            agent.select('Default')
            agent.run("goto_url('https://www.iana.org/about')")
        inventory = """import json
print(json.dumps({p['targetId']: cdp('Browser.getWindowForTarget', targetId=p['targetId'])['windowId']
                  for p in list_tabs()}))"""
        peer_pages = set(json.loads(peer.run(inventory)))
        original = json.loads(task.run(inventory))
        self.assertEqual(len(original), 1)
        task.run("new_tab('https://www.iana.org/domains')")
        tabs = json.loads(task.run(inventory))
        self.assertEqual(len(tabs), 2)
        self.assertEqual(set(tabs.values()), set(original.values()))
        task.run("""cdp('Runtime.evaluate', expression="window.open('https://www.iana.org/about', '_blank', 'popup,width=540,height=420') !== null", userGesture=True)""")
        pages = json.loads(task.run(inventory))
        self.assertEqual(len(pages), 3)
        self.assertEqual(len(set(pages.values())), 2)
        self.assertTrue(peer_pages.isdisjoint(pages))
        kept = task.call('chrome_profiles', action='keep_window')['session']
        task.end()
        task.turn_id = uuid.uuid4().hex
        resumed = task.call('browser_exec', session=kept, code=inventory)
        self.assertEqual(json.loads(resumed['output']), pages)
        self.assertEqual(task.call('chrome_profiles', action='close_window', session=kept)['state'], 'closed')
        self.assertEqual(set(json.loads(peer.run(inventory))), peer_pages)

    def test_kept_task_resumes_popup_after_original_page_is_closed(self):
        import uuid

        task = self.task()
        task.run("goto_url('https://www.iana.org/about')")
        task.run("""cdp('Runtime.evaluate', expression="window.open('https://www.iana.org/domains', '_blank', 'popup,width=540,height=420') !== null", userGesture=True)""")
        session = task.call('chrome_profiles', action='keep_window')['session']
        task.end()
        relay, = self.provider.sessions.values()
        anchor = relay.kept_target
        survivor, = [p['targetId'] for p in relay._inventory() if p['type'] == 'page' and p['targetId'] != anchor]
        # Model the user closing one of the kept pages in Chrome between turns.
        relay.wire.call('Target.closeTarget', {'targetId': anchor})
        task.turn_id = uuid.uuid4().hex
        resumed = task.call('browser_exec', session=session, code="ensure_real_tab(); print(current_tab()['targetId'])")
        self.assertEqual(resumed['output'].strip(), survivor)
        self.assertEqual(task.call('chrome_profiles', action='close_window', session=session)['state'], 'closed')

    def test_turn_end_closes_site_popup_and_preserves_peer(self):
        peer, task = self.task(), self.task()
        for agent in (peer, task):
            agent.select('Default')
        peer.run("goto_url('https://www.iana.org/about')")
        before = window_keys()
        task.run("goto_url('https://www.iana.org/domains')")
        task.run("""cdp('Runtime.evaluate', expression="window.open('https://www.iana.org/about', '_blank', 'popup,noopener,width=540,height=420')", userGesture=True)""")
        self.assertEqual(len(window_keys() - before), 2)
        self.assertEqual(task.run("print(len(list_tabs()))").strip(), '2')
        task.end()
        verify_cleanup(before)
        self.assertEqual(peer.run('print(js("location.pathname"))').strip(), '/about')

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
        task.end()
        task.turn_id = uuid.uuid4().hex
        resumed = task.call('browser_exec', session='work', code='print(js("performance.timeOrigin"))')
        self.assertEqual(resumed['session'], session)
        self.assertEqual(resumed['output'].strip(), marker)
        closed = task.call('chrome_profiles', action='close_window', session=session)
        self.assertEqual(closed['state'], 'closed')
        self.assertEqual(task.call('chrome_profiles', action='list_windows')['windows'], [])
