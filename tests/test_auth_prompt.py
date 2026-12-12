"""Native prompt behavior with only the macOS and CDP endpoints simulated."""
import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plugin


URL = 'https://login.example.org/auth'
USER = 'demo@example.org'
FRAME = (20, 30, 900, 800)


class Node:
    def __init__(self, role, *children, title='', subrole='', doc='', frame=FRAME):
        self.attrs = dict(AXRole=role, AXSubrole=subrole, AXTitle=title, AXDocument=doc)
        self.children = list(children)
        self.frame = frame
        self.presses = 0


class Desktop:
    """Expose a native tree without using a person's password manager."""
    def __init__(self, *windows):
        self.windows = list(windows)
        self.cf = SimpleNamespace(CFEqual=lambda a, b: a is b)

    def trusted(self):
        return True

    def roots(self, pid):
        return self.windows

    def text(self, node, key):
        if ((node.attrs['AXRole'] == 'AXWebArea' and key != 'AXRole')
                or (key == 'AXValue' and node.attrs['AXRole'] != 'AXStaticText')):
            raise AssertionError('Read page or private input')
        return node.attrs.get(key, '')

    def geometry(self, node):
        return node.frame

    def children(self, node):
        return node.children

    def press_choice(self, button, pid):
        button.presses += 1

    def clear(self):
        pass


class PromptTests(unittest.TestCase):
    def setUp(self):
        self.button = Node('AXButton', title=USER)
        self.dialog = Node('AXGroup', self.button, subrole='AXApplicationDialog',
                           title='Use a passkey for login.example.org')
        self.window = Node('AXWindow', self.dialog, doc=URL, subrole='AXStandardWindow')
        self.ui = Desktop(self.window)
        self.provider = plugin.ChromeProvider()
        self.addCleanup(self.provider.unload)
        self.name = 'test-session'
        owner = ('task', 'conversation', 'route')
        self.choice = plugin.SessionProfile(owner, browser_name=self.name, alias='work')
        self.provider.profile_choices[self.name] = self.choice
        self.provider.profile_routes[self.name] = self.name
        self.provider.owners[self.name] = owner
        self.pages = [dict(type='page', targetId='page', url=URL, browserContextId='profile')]
        self.session = SimpleNamespace(
            lock=threading.RLock(), closed=False, ready=True, disconnected=False, desktop=None,
            owned={'page'}, identity={'pid': 31, 'started': 2}, context='profile',
            wire=SimpleNamespace(call=self.cdp), cache_key='bu-named-' + self.name)
        self.provider.sessions['id'] = self.session
        self.addCleanup(self.provider.sessions.clear)
        self.enterContext(patch('native_auth.NativeAX', return_value=self.ui))
        self.enterContext(patch('native_auth.process_alive', return_value=True))

    def cdp(self, method, params=None, **kwargs):
        if method == 'Target.getTargets':
            return {'targetInfos': self.pages}
        self.assertEqual(method, 'Browser.getWindowForTarget')
        return {'windowId': 1, 'bounds': dict(zip(('left', 'top', 'width', 'height'), FRAME))}

    def prompt(self, account=None, task='task', target='page'):
        args = {'action':'auth_prompt', 'session':'work', 'target':target}
        if account is not None:
            args['account'] = account
        return self.provider.profiles(args, task_id=task, session_id='conversation', session_key='route')

    def test_observe_passkey_without_selecting_or_exposing_an_account(self):
        result = self.prompt()
        self.assertEqual(result.get('kind'), 'passkey', result)
        self.assertNotIn(USER, json.dumps(result))
        self.assertEqual(self.button.presses, 0)

    def test_ignore_page_dialog_and_unattached_window(self):
        self.ui.windows.append(Node('AXWindow', self.dialog, subrole='AXUnknown'))
        self.window.children = [Node('AXWebArea', self.dialog)]
        self.assertEqual(self.prompt(USER).get('state'), 'no_prompt')
        self.assertEqual(self.button.presses, 0)

    def test_other_task_tab_or_device_has_no_access(self):
        self.assertFalse(self.prompt(USER, task='other')['success'])
        self.assertFalse(self.prompt(USER, target='other')['success'])
        self.choice.device = 'other'
        self.assertFalse(self.prompt(USER)['success'])
        self.assertEqual(self.button.presses, 0)

    def test_identical_tab_in_same_window_cannot_be_disambiguated(self):
        self.pages.append(dict(self.pages[0], targetId='other'))
        self.assertFalse(self.prompt(USER)['success'])
        self.assertEqual(self.button.presses, 0)

    def test_google_saved_account_in_a_native_suggestion_list(self):
        wrong = Node('AXRow', title='other-' + USER)
        self.button = Node('AXRow', Node('AXStaticText', title=USER))
        self.window.children = [Node('AXList', wrong, self.button, title='Google Password Manager')]
        result = self.prompt(USER)
        self.assertEqual(result.get('state'), 'choice_pressed', result)
        self.assertNotIn(USER, json.dumps(result))
        self.assertEqual((wrong.presses, self.button.presses), (0, 1))

    def test_apple_passwords_with_a_named_account_and_sign_in(self):
        sign_in = Node('AXButton', title='Masuk')
        self.window.children = [Node('AXSheet', Node('AXHeading', title='Kata Sandi iCloud'),
                                    Node('AXStaticText', title=USER), sign_in)]
        self.assertEqual(self.prompt(USER).get('kind'), 'apple_passwords')
        self.assertEqual(sign_in.presses, 1)

    def test_saved_passkey_and_a_pending_device_approval(self):
        self.dialog.attrs['AXTitle'] = 'Choose a saved passkey'
        self.assertEqual(self.prompt(USER).get('state'), 'choice_pressed')
        self.dialog.children = [Node('AXButton', title='Cancel')]
        self.assertEqual(self.prompt().get('state'), 'user_action_required')
        self.assertEqual(self.dialog.children[0].presses, 0)

    def test_passkey_account_choice_is_not_a_login_confirmation(self):
        self.assertEqual(self.prompt(USER).get('state'), 'choice_pressed')
        self.assertEqual(self.button.presses, 1)

    def test_chrome_autofill_option_with_a_masked_suffix_and_manage_footer(self):
        option = Node('AXStaticText', title=USER + ', ••••••••')
        footer = Node('AXStaticText', title='Manage passwords…')
        self.window.children = [Node('AXList', option, footer, title='Autofill suggestions')]
        self.assertEqual(self.prompt(USER).get('state'), 'choice_pressed')
        self.assertEqual((option.presses, footer.presses), (1, 0))

    def test_never_dispatch_a_dialog_command_as_an_account(self):
        for role in ('AXButton', 'AXMenuItem', 'AXRow'):
            for text in ('Batal', 'Cancel', 'Allow', 'Masuk', 'Use another device', 'OK'):
                self.button.attrs.update(AXTitle=text, AXRole=role)
                self.prompt(text)
        self.assertEqual(self.button.presses, 0)

    def test_a_plain_saved_username_and_an_email_are_distinct_choices(self):
        name = Node('AXRow', title='demo')
        self.dialog.children.append(name)
        self.assertEqual(self.prompt('demo').get('state'), 'choice_pressed')
        self.assertEqual((name.presses, self.button.presses), (1, 0))

    def test_mixed_native_and_web_content_is_never_pressed(self):
        self.dialog.children.append(Node('AXWebArea', Node('AXButton', title=USER)))
        self.assertEqual(self.prompt(USER).get('state'), 'user_action_required')
        self.assertEqual(self.button.presses, 0)

    def test_duplicate_unlabelled_rows_cannot_authorize_a_generic_sign_in(self):
        sign_in = Node('AXButton', title='Sign in')
        self.dialog.children = [Node('AXStaticText', title=USER), Node('AXStaticText', title='other@example.org'), sign_in]
        self.prompt(USER)
        self.assertEqual(sign_in.presses, 0)

    def test_never_press_when_two_native_prompts_match(self):
        self.window.children.append(Node('AXSheet', Node('AXButton', title=USER), title='Apple Passwords'))
        self.assertFalse(self.prompt(USER)['success'])
        self.assertEqual(self.button.presses, 0)

    def test_no_action_when_window_is_ambiguous_or_document_is_different(self):
        self.ui.windows.append(Node('AXWindow', doc=URL, subrole='AXStandardWindow'))
        self.assertFalse(self.prompt(USER)['success'])
        self.ui.windows.pop()
        self.window.attrs['AXDocument'] = 'https://elsewhere.example.org/'
        self.assertFalse(self.prompt(USER)['success'])
        self.assertEqual(self.button.presses, 0)

    def test_no_guess_for_missing_mismatched_or_duplicated_account(self):
        self.assertEqual(self.prompt().get('state'), 'account_required')
        self.assertEqual(self.prompt('other-' + USER).get('state'), 'user_action_required')
        self.dialog.children.append(Node('AXButton', title=USER))
        self.assertEqual(self.prompt(USER).get('state'), 'user_action_required')
        self.assertFalse(any(b.presses for b in self.dialog.children))

    def test_secure_input_stays_with_the_user(self):
        self.dialog.children.append(Node('AXTextField', subrole='AXSecureTextField'))
        self.assertEqual(self.prompt(USER).get('state'), 'user_action_required')
        self.assertEqual(self.button.presses, 0)

    def test_no_debugging_consent_or_regular_menu_actions(self):
        for title in ('Allow remote debugging?', 'User profiles', 'Save password?', 'Delete passkey?',
                      'Create a passkey', 'Buat kunci sandi'):
            self.dialog.attrs['AXTitle'] = title
            self.prompt(USER)
        self.assertEqual(self.button.presses, 0)

    def test_replacement_control_and_changed_tab_do_not_receive_press(self):
        for change in ('button', 'tab', 'interrupt'):
            with self.subTest(change=change):
                replacement = Node('AXButton', title=USER)
                self.dialog.children = [self.button]
                self.pages[0]['url'] = URL
                self.choice.finished = False
                original = self.ui.roots
                def replace(pid):
                    if change == 'button':
                        self.dialog.children = [replacement]
                    elif change == 'tab':
                        self.pages[0]['url'] = 'https://elsewhere.example.org/'
                    else:
                        self.choice.finished = True
                    return original(pid)
                calls = iter([original, replace])
                with patch.object(self.ui, 'roots', side_effect=lambda pid: next(calls)(pid)):
                    result = self.prompt(USER)
                self.assertNotEqual(result.get('state'), 'choice_pressed')
                self.assertEqual((self.button.presses, replacement.presses), (0, 0))
