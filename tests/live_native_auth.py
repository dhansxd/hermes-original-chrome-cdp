"""Observe the public passkey demo on original Chrome. Never approve or register a key."""
import os
import tempfile
import time
import unittest
import uuid
from pathlib import Path

from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys


class NativeAuthentication(unittest.TestCase):
    def open_login_pages(self):
        self.addCleanup(verify_cleanup, window_keys(), 8)
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        home = Path(tmp) / 'home'
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        self.enterContext(test_host(home, source))
        owner, peer = Task(home), Task(home)
        for task in (owner, peer):
            self.addCleanup(task.end)
            task.select('Default')
            navigation = task.call('browser_exec', code="goto_url('https://www.passkeys.io/')",
                                   expect_success=False)
            if not navigation.get('success'):
                # Chrome can complete navigation after the native helper's reply deadline.
                self.assertIn('Page.navigate timed out', navigation.get('stderr', ''))
            task.run("""assert wait_for_element('hanko-auth', timeout=25)
assert js('location.origin') == 'https://www.passkeys.io'""")
        return owner, peer

    def test_resume_login_after_using_another_tab_in_the_same_window(self):
        owner, peer = self.open_login_pages()
        document = "print(current_tab()['targetId'], js('performance.timeOrigin'))"
        original, other = owner.run(document), peer.run(document)
        target = original.split()[0]
        owner.run("new_tab('https://www.iana.org/domains')")
        self.assertNotEqual(owner.run(document).split()[0], target)
        kept = owner.call('chrome_profiles', action='keep_window', target=target)
        owner.end()
        owner.turn_id = uuid.uuid4().hex

        self.assertEqual(peer.call('chrome_profiles', action='list_windows')['windows'], [])
        window, = owner.call('chrome_profiles', action='list_windows')['windows']
        self.assertEqual(window['session'], kept['session'])
        self.assertEqual(window.get('target'), target)
        resumed = owner.call('browser_exec', session=window['session'], code=f"""target = {window['target']!r}
assert target in [tab['targetId'] for tab in list_tabs()]
switch_tab(target)
{document}""")
        self.assertEqual(resumed['output'], original)
        self.assertEqual(owner.call('chrome_profiles', action='close_window', session=window['session'])['state'],
                         'closed')
        self.assertEqual(peer.run(document), other)

    def test_only_the_initiating_task_sees_the_passkey_prompt(self):
        owner, peer = self.open_login_pages()
        target, other = [t.run("print(current_tab()['targetId'])").strip() for t in (owner, peer)]
        self.assertNotEqual(target, other)
        owner.run("""import time
for _ in range(60):
    point = js('''(() => {
        const node = document.querySelector('hanko-auth')
        const buttons = [...(node.shadowRoot || node).querySelectorAll('button')]
          .filter(b => !b.disabled && b.textContent.trim() === 'Sign in with a passkey')
        if (buttons.length !== 1) return null
        buttons[0].scrollIntoView({block: 'center'})
        const b = buttons[0].getBoundingClientRect()
        return [b.x + b.width/2, b.y + b.height/2]
    })()''')
    if point: break
    time.sleep(.25)
assert point
click_at_xy(*point)""")
        deadline = time.monotonic() + 10
        while True:
            response = owner.call('chrome_profiles', action='auth_prompt', target=target)
            if response['state'] != 'no_prompt' or time.monotonic() >= deadline:
                break
            time.sleep(.25)
        self.assertEqual(response.get('kind'), 'passkey', response)
        self.assertEqual(response['state'], 'user_action_required')
        self.assertFalse(peer.call('chrome_profiles', action='auth_prompt',
                                   target=target, expect_success=False)['success'])
        self.assertEqual(peer.call('chrome_profiles', action='auth_prompt', target=other)['state'],
                         'no_prompt')
        owner.end()
        self.assertEqual(peer.run("print(current_tab()['targetId'])").strip(), other)
