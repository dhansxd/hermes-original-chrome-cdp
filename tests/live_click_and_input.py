"""Regression checks through native Hermes and installed Chrome."""
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from native_host import NAVIGATION_TIMEOUT, Task, test_host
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

    def open_page(self, task, url):
        # A native navigation can still commit after the helper's 5s reply deadline.
        result = task.call('browser_exec', code=f'goto_url({url!r})', expect_success=False)
        if not result.get('success'):
            self.assertRegex(result.get('stderr', ''), NAVIGATION_TIMEOUT)
        origin = urlsplit(url).netloc
        location = task.run(f"""import time
for _ in range(30):
    host = js("new URL(document.documentURI).host")
    if host == {origin!r}: break
    time.sleep(.5)
print(host)""")
        self.assertEqual(location.strip(), origin)
        return result['session']

    def test_reselect_profile_continues_exact_document(self):
        import uuid

        task = self.task()
        task.select('Default')
        self.open_page(task, 'https://developer.mozilla.org/en-US/docs/Web/HTML')
        document = "print((current_tab()['targetId'], js('location.hostname'), js('performance.timeOrigin')))"
        before = task.run(document)
        self.assertIn('developer.mozilla.org', before)
        kept = task.call('chrome_profiles', action='keep_window')['session']
        task.end()
        task.turn_id = uuid.uuid4().hex
        task.call('chrome_profiles', action='list')
        selected = task.call('chrome_profiles', action='select', profile='Default')
        after = task.call('browser_exec', code=document)
        self.assertEqual(after['output'], before)
        self.assertEqual(selected['session'], kept)
        self.assertEqual(after['session'], kept)

    def test_closed_id_cannot_reopen_or_follow_a_replacement(self):
        import uuid

        original = window_keys()
        task = self.task()
        task.select('Default')
        self.open_page(task, 'https://news.ycombinator.com/newest')
        kept = task.call('chrome_profiles', action='keep_window')['session']
        task.call('chrome_profiles', action='close_window', session=kept)

        def check_closed():
            before = window_keys()
            reply = task.call('browser_exec', session=kept, code='print(page_info())', expect_success=False)
            self.assertFalse(reply.get('success'), 'An expired ID silently opened a page')
            self.assertIn('closed', json.dumps(reply).lower())
            self.assertEqual(window_keys(), before)

        # Chrome can acknowledge CDP close while the native window is still retiring.
        verify_cleanup(original)
        check_closed()
        fresh = task.call('browser_exec', code='print(page_info())')
        self.assertNotEqual(fresh['session'], kept)
        check_closed()
        task.end()
        verify_cleanup(original)
        task.turn_id = uuid.uuid4().hex
        check_closed()

    def test_explicit_profile_switch_keeps_the_owners_route_and_excludes_a_peer(self):
        task = self.task()
        inventory = task.call('chrome_profiles', action='list')['profiles']
        alternate = next((row['id'] for row in inventory if row['id'] != 'Default'), None)
        if alternate is None:
            self.skipTest('A second original Chrome profile is needed for this comparison')
        task.select('Default')
        old = self.open_page(task, 'https://www.kernel.org/')
        task.select(alternate)
        self.open_page(task, 'https://www.jpl.nasa.gov/')
        document = "print(current_tab()['targetId'], js('location.hostname'), js('performance.timeOrigin'))"
        current = task.run(document)
        self.assertIn('jpl.nasa.gov', current)
        routed = task.call('browser_exec', session=old, code=document)
        self.assertNotEqual(routed['session'], old)
        self.assertEqual(routed['output'], current)
        peer = self.task()
        foreign = peer.call('browser_exec', session=old, code=document, expect_success=False)
        self.assertFalse(foreign.get('success'), 'An ID issued to another agent was accepted')
        self.assertEqual(task.run(document), current)

    def test_manually_closed_kept_window_allows_device_selection(self):
        from unittest.mock import patch

        original_windows = window_keys()
        task = self.task()
        self.open_page(task, 'https://www.loc.gov/')
        task.call('chrome_profiles', action='keep_window')
        task.end()
        relay, = self.provider.sessions.values()
        relay.wire.call('Target.closeTarget', {'targetId': relay.kept_target})
        # Chrome acknowledges the request before the native window disappears.
        verify_cleanup(original_windows)
        with patch.object(self.provider, 'configured_devices', return_value={'test-device': {}}):
            task.turn_id = 'next'
            remote = task.call('chrome_profiles', action='set_device', chrome_device='test-device')
            self.assertEqual(remote['selected_device'], 'test-device')
            local = task.call('chrome_profiles', action='set_device', chrome_device='local')
            self.assertEqual(local['selected_device'], 'local')
        self.assertFalse(self.provider.owners)
        self.assertFalse(self.provider.sessions)
        self.open_page(task, 'https://www.iana.org/domains')

    def test_navigation_timeout_keeps_the_tab_for_one_offscreen_click(self):
        # Hold the response until the native Page.navigate call returns.
        release = threading.Event()
        visits = []

        class Page(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path != '/slow':
                    return self.send_error(404)
                visits.append(self.path)
                if not release.wait(20):
                    return self.send_error(504)
                self.send_response(200)
                self.send_header('Content-Type', 'text/html')
                self.end_headers()
                self.wfile.write(b"""<!doctype html><div id="area" style="margin:170vh 0"></div>
<script>
const root = document.querySelector('#area').attachShadow({mode:'open'});
root.innerHTML = '<button><span>Details</span></button>';
window.hits = [];
document.addEventListener('click', e => {
    hits.push(e.isTrusted && e.composedPath().includes(root.querySelector('button')));
});
</script>""")

        server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Page))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        url = f'http://127.0.0.1:{server.server_port}/slow'
        config = self.home / 'config.yaml'
        config.write_text(config.read_text().replace('browser:\n', 'browser:\n  allow_private_urls: true\n'))
        task = self.task()
        tab = task.run("print(current_tab()['targetId'])").strip()
        try:
            reply = task.call('browser_exec', code=f'goto_url({url!r})', expect_success=False)
        finally:
            release.set()
        self.assertFalse(reply['success'])
        self.assertRegex(reply['stderr'], NAVIGATION_TIMEOUT)
        check = task.call('browser_exec', code=f"""import json
assert 'dialog' not in page_info()
assert wait_for_element('#area', timeout=10)
assert page_info()['url'] == {url!r} and current_tab()['targetId'] == {tab!r}
point = js('''(() => {{
    const root = document.querySelector('#area').shadowRoot;
    const button = root.querySelector('button');
    if (button.getBoundingClientRect().top < innerHeight) throw Error('Expected an offscreen button');
    button.scrollIntoView({{block:'center', behavior:'instant'}});
    const r = button.getBoundingClientRect();
    const x = r.left + r.width/2, y = r.top + r.height/2;
    return button.contains(root.elementFromPoint(x, y)) ? [x, y] : null;
}})()''')
assert point
click_at_xy(*point)
print(json.dumps(js('window.hits')))""")
        self.assertEqual(check['session'], reply['session'])
        self.assertEqual(json.loads(check['output']), [True])
        self.assertEqual(visits, ['/slow'])

    def test_offscreen_footer_with_native_input(self):
        task = self.task()
        self.open_page(task, 'https://www.python.org/about/')
        task.run("""selector = 'footer a[href*="Privacy-Notice"]'
wait_for_element(selector, timeout=20)
point = js("(()=>{const e=document.querySelector('footer a[href*=Privacy-Notice]');e.scrollIntoView({block:'center'});const b=e.getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2]})()")
click_at_xy(*point)
wait_for_load()
print(js("location.pathname"))""")
        self.assertEqual(task.run('print(js("location.pathname"))').strip(), '/python.org/Privacy-Notice/')

    def test_multiline_input_round_trip(self):
        task = self.task()
        self.open_page(task, 'https://httpbin.org/forms/post')
        task.run("wait_for_element('textarea', timeout=20)")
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
