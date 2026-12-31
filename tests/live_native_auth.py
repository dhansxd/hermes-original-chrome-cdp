"""Check the Hermes skill index and observe passkey prompts without approving or registering a key."""
import json
import os
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from native_host import NAVIGATION_TIMEOUT, Task, test_host
from native_windows import verify_cleanup, window_keys


class SignInSkill(unittest.TestCase):
    def test_sign_in_guidance_with_direct_and_deferred_profile_controls(self):
        from agent.prompt_builder import build_skills_system_prompt
        from tools.registry import registry
        from tools.skills_tool import skill_view

        home = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'home'
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        name = 'original-chrome-default:chrome-profiles'

        def rows(*tools):
            prompt = build_skills_system_prompt(available_tools={'skill_view', *tools},
                                                skills_dir_override=home / 'skills')
            return [line for line in prompt.splitlines() if name in line]

        with test_host(home, source):
            (home / 'skills').mkdir(exist_ok=True)
            for control in ('chrome_profiles', 'tool_call'):
                with self.subTest(control=control):
                    visible = rows('browser_exec', control)
                    self.assertEqual(len(visible), 1)
                    # Hermes shows the short registration before skill_view can load the file.
                    key, _, description = visible[0].strip().removeprefix('- ').partition(': ')
                    self.assertEqual(key, name)
                    for term in ('sign-in', 'sign-up', '2FA', 'passkeys', 'CAPTCHA'):
                        self.assertIn(term, description)
                    self.assertIn('catalog', description.lower())
                    self.assertFalse(visible[0].endswith('...'), visible[0])
            skill = json.loads(skill_view(name))
            self.assertTrue(skill['success'])
            guide = skill['content'].replace('`', '')
            with self.subTest(topic='password supplied for this task'):
                self.assertIn('fill_registration', guide)
                self.assertRegex(guide, r'password and (?:the )?(?:exact )?origin[^.]*without a handle')
                self.assertIn('ambiguous_password_form', guide)
                self.assertIn('fill_reverted', guide)
            with self.subTest(topic='Hermes without the registration action'):
                self.assertRegex(guide, r'(?i)without fill_registration[^.]*manager')
                self.assertNotIn('passwords and codes in chat cannot replace its prompts', guide)
            for term in ('fill_input', 'new-password', 'current-password', 'identifier_filled',
                         'prompt_unavailable', 'code_declined', 'list_controls(js)', 'resolve_control(',
                         'click_at_xy', 'read_site(js, account_id, item_id)', 'no_agent=True',
                         'list_automation_profiles(', 'set_automation_profiles(',
                         'context.process_new(', 'context.complete(', 'original_chrome_automation',
                         'list_sites()', 'install_site(js,', 'restore_site(js,', 'disable_site(', 'remove_site(',
                         'source revision', 'license', 'current tab', 'run_site_step(js,', 'context.js('):
                with self.subTest(term=term):
                    self.assertIn(term, skill['content'])
            control = registry.get_entry('chrome_profiles').schema['description']
            for source, guide in [('skill', skill['content']), ('chrome_profiles', control)]:
                with self.subTest(source=source):
                    self.assertIn('fill_registration', guide)
                    self.assertIn('TOTP', guide)
                    self.assertRegex(guide, r'email or SMS[^.]*without (?:a )?`?handle')
                text = guide.replace('`', '')
                with self.subTest(source=source, topic='split sign-in with a saved password'):
                    self.assertRegex(text, r'identifier-only [^.]*fill_input')
                    self.assertRegex(text, r'empty password field[^.]*picker')
                with self.subTest(source=source, topic='missing picker after account selection'):
                    self.assertRegex(text, r'no_prompt[^.]*edit[^.]*fill_input')
                for topic in ('SecurityAgent', 'request=password_display', 'request=password_autofill', 'user_action_required', 'verification_pending',
                              'verification_submitted', 'wait_for_verification', 'scope=tab', 'scope=chrome',
                              'captcha_status', 'wait_for_prompt'):
                    with self.subTest(source=source, topic=topic):
                        self.assertIn(topic, text)
                with self.subTest(source=source, topic='keep working after a verification observation'):
                    self.assertRegex(text, r'user_action_required[^.]*resolve the macOS dialog yourself')
                    self.assertRegex(text, r'Kredensial Mini App')
                    self.assertRegex(text, r'(?i)wait expires[^.]*original page')
                    self.assertIn('verification_keychain', text)
                    self.assertIn('verification_secret', text)
                with self.subTest(source=source, topic='window retention'):
                    self.assertRegex(text, r'keep_window only (?:when|if) the user (?:asks|requests)')
                    self.assertNotIn('or the task needs one to stay available', text)
            self.assertEqual(rows('read_file', 'tool_call'), [])
        self.assertEqual(rows('browser_exec', 'chrome_profiles'), [])


class NativeAuthentication(unittest.TestCase):
    def open_login_pages(self):
        self.addCleanup(verify_cleanup, window_keys(), 8)
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        home = Path(tmp) / 'home'
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        self.provider = self.enterContext(test_host(home, source))
        owner, peer = Task(home), Task(home)
        for task in (owner, peer):
            self.addCleanup(task.end)
            task.select('Default')
            navigation = task.call('browser_exec', code="goto_url('https://www.passkeys.io/')",
                                   expect_success=False)
            if not navigation.get('success'):
                # Chrome can complete navigation after the native helper's reply deadline.
                self.assertRegex(navigation.get('stderr', ''), NAVIGATION_TIMEOUT)
            task.run("""assert wait_for_element('hanko-auth', timeout=25)
assert js('location.origin') == 'https://www.passkeys.io'""")
        return owner, peer

    def test_system_verification_clears_without_parking_the_login_tab(self):
        owner, peer = self.open_login_pages()
        document = "print(current_tab()['targetId'], js('performance.timeOrigin'))"
        original, other = owner.run(document), peer.run(document)
        # Only the macOS visibility signal is simulated. Both tasks use real Chrome.
        plugin = sys.modules[type(self.provider).__module__]
        auth = sys.modules[plugin.auth_prompt.__module__]
        with patch.object(auth, '_chrome_dialog', side_effect=[{'request': None}, {'request': None}, False]):
            visible = owner.call('chrome_profiles', action='auth_prompt')
            self.assertEqual((visible['scope'], visible['state']), ('chrome', 'visible'))
            cleared = owner.call('chrome_profiles', action='auth_prompt', wait_for_verification=True)
            self.assertEqual((cleared['scope'], cleared['state']), ('chrome', 'no_prompt'))
        self.assertEqual(owner.run(document), original)
        self.assertEqual(owner.call('chrome_profiles', action='list_windows')['windows'], [])
        self.assertEqual(peer.run(document), other)

    def test_resume_login_after_using_another_tab_in_the_same_window(self):
        owner, peer = self.open_login_pages()
        document = "print(current_tab()['targetId'], js('performance.timeOrigin'))"
        original, other = owner.run(document), peer.run(document)
        target = original.split()[0]
        owner.run("new_tab('https://www.iana.org/domains')")
        self.assertNotEqual(owner.run(document).split()[0], target)
        kept = owner.call('chrome_profiles', action='keep_window', target=target)
        original_turn = owner.turn_id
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
        # Same task, session and tab. Only the resumed turn may inspect the prompt.
        plugin = sys.modules[type(self.provider).__module__]
        with patch.object(plugin, 'auth_prompt', return_value={'success': True, 'state': 'no_prompt'}) as inspect:
            with patch.object(owner, 'turn_id', original_turn):
                stale = owner.call('chrome_profiles', action='auth_prompt', target=target, expect_success=False)
            self.assertFalse(stale.get('success'))
            inspect.assert_not_called()
            owner.call('chrome_profiles', action='auth_prompt', target=target)
            inspect.assert_called_once()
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
