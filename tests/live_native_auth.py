"""Observe the public passkey demo on original Chrome. Never approve or register a key."""
import os
import tempfile
import time
import unittest
from pathlib import Path

from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys


class NativeAuthentication(unittest.TestCase):
    def test_only_the_initiating_task_sees_the_passkey_prompt(self):
        self.addCleanup(verify_cleanup, window_keys(), 8)
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        home = Path(tmp) / 'home'
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        self.enterContext(test_host(home, source))
        owner, peer = Task(home), Task(home)
        for task in (owner, peer):
            self.addCleanup(task.end)
            task.select('Default')
            task.run("""goto_url('https://www.passkeys.io/')
assert wait_for_element('hanko-auth', timeout=25)
assert js('location.origin') == 'https://www.passkeys.io'""")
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
