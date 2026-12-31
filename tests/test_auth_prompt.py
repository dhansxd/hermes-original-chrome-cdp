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
from consent import AX, ConsentError


URL = 'https://login.example.org/auth'
USER = 'demo@example.org'
FRAME = (20, 30, 900, 800)


class Node:
    def __init__(self, role, *children, title='', subrole='', doc='', frame=FRAME):
        self.attrs = dict(AXRole=role, AXSubrole=subrole, AXTitle=title, AXDocument=doc)
        self.children = list(children)
        self.frame = frame
        self.presses = 0
        self.pid: int | None = 31


class Desktop:
    """Expose a native tree without using a person's password manager."""
    def __init__(self, *windows):
        self.windows = list(windows)
        self.system = []
        self.typed = []
        self.close_on_press = True
        self.cf = SimpleNamespace(CFEqual=lambda a, b: a is b)

    def trusted(self):
        return True

    def roots(self, pid):
        return self.system if pid == 89 else self.windows

    def text(self, node, key):
        if ((node.attrs['AXRole'] == 'AXWebArea' and key != 'AXRole')
                or (key == 'AXValue' and node.attrs['AXRole'] != 'AXStaticText')):
            raise AssertionError('Read page or private input')
        return node.attrs.get(key, '')

    def geometry(self, node):
        return node.frame

    def children(self, node):
        return node.children

    nodes = AX.nodes

    def press_choice(self, button, pid):
        button.presses += 1

    def control_pid(self, node):
        return node.pid

    def can_fill_secret(self, field, pid):
        return True

    def fill_secret(self, field, pid, secret):
        self.typed.append((field, pid, secret))
        return True

    def press_button(self, button, pid):
        button.presses += 1
        if self.close_on_press:
            self.system = []

    def clear(self):
        pass


class NativeFieldTests(unittest.TestCase):
    def setUp(self):
        import ctypes
        from unittest.mock import Mock
        from native_auth import NativeAX

        # Exercise the production input adapter, mocking only the OS boundary.
        self.field = Node('AXTextField', subrole='AXSecureTextField')
        self.ui = NativeAX.__new__(NativeAX)
        self.ui.c = ctypes
        self.ui.ax = Mock()
        self.ui.cf = Mock()
        self.ui.refs = []
        self.ui.ax.AXUIElementSetMessagingTimeout.return_value = 0
        self.ui.ax.AXUIElementGetPid.side_effect = lambda node, out: setattr(out._obj, 'value', 31) or 0
        self.ui.ax.AXUIElementIsAttributeSettable.side_effect = lambda node, attr, out: setattr(out._obj, 'value', True) or 0
        self.ui.ax.AXUIElementSetAttributeValue.return_value = 0
        self.ui.text = Desktop().text
        self.ui.string = lambda s: s
        self.enterContext(patch('ctypes.CDLL', side_effect=AssertionError('Unexpected global keyboard backend')))

    def test_guest_attributes_are_pointer_sized_before_calling_security(self):
        from unittest.mock import Mock
        import ctypes as c
        import os
        security = Mock()
        self.ui.cf.CFNumberCreate.return_value = 10
        self.ui.cf.CFDictionaryCreate.return_value = 0x1_0000_0040
        security.SecCodeCopyGuestWithAttributes.return_value = -1
        with patch('ctypes.CDLL', return_value=security), patch.object(c.c_void_p, 'in_dll', return_value=c.c_void_p(1)):
            self.assertFalse(self.ui.apple_auth_helper(os.getpid()))
        guest = security.SecCodeCopyGuestWithAttributes
        guest.assert_called_once()
        self.assertEqual(guest.argtypes, [c.c_void_p, c.c_void_p, c.c_uint, c.POINTER(c.c_void_p)])
        security.SecCodeCheckValidity.assert_not_called()

    def test_unreadable_process_never_receives_secure_input(self):
        self.ui.ax.AXUIElementGetPid.side_effect = None
        self.ui.ax.AXUIElementGetPid.return_value = -25202
        self.assertFalse(self.ui.fill_secret(self.field, 31, USER))
        self.ui.ax.AXUIElementSetAttributeValue.assert_not_called()

    def test_secure_input_targets_the_field_not_whichever_app_has_focus(self):
        self.ui.fill_secret(self.field, 31, USER)
        self.ui.ax.AXUIElementSetAttributeValue.assert_called_once_with(self.field, 'AXValue', USER)
        self.ui.ax.AXUIElementCreateApplication.assert_not_called()
        self.ui.ax.AXUIElementCopyAttributeValue.assert_not_called()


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
        self.activations = []
        self.session = SimpleNamespace(
            lock=threading.RLock(), closed=False, ready=True, disconnected=False, desktop=None,
            owned={'page'}, identity={'pid': 31, 'started': 2}, context='profile',
            wire=SimpleNamespace(call=self.cdp), cache_key='bu-named-' + self.name,
            check_device=lambda: None)
        self.session.owned_pages = self.session.owned  # This fixture contains only page targets.
        self.provider.sessions['id'] = self.session
        self.addCleanup(self.provider.sessions.clear)
        self.enterContext(patch('native_auth.NativeAX', return_value=self.ui))
        self.enterContext(patch('native_auth.process_alive', return_value=True))
        self.enterContext(patch('psutil.process_iter', return_value=[]))

    def cdp(self, method, params=None, **kwargs):
        if method == 'Target.getTargets':
            return {'targetInfos': self.pages}
        if method == 'Target.activateTarget':
            self.activations.append(params['targetId'])
            return {}
        self.assertEqual(method, 'Browser.getWindowForTarget')
        return {'windowId': 1, 'bounds': dict(zip(('left', 'top', 'width', 'height'), FRAME))}

    def prompt(self, account=None, task='task', target='page', manager=None, choice=None, focus=False,
               wait_for_verification=False, secret=None, keychain=None, wait_for_prompt=False):
        args = {'action':'auth_prompt', 'session':'work', 'target':target}
        if wait_for_prompt:
            args['wait_for_prompt'] = True
        if wait_for_verification:
            args['wait_for_verification'] = True
        if secret is not None:
            args['verification_secret'] = secret
        if keychain is not None:
            args['verification_keychain'] = keychain
        if focus:
            args['focus'] = True
        if choice is not None:
            args['choice'] = choice
        if account is not None:
            args['account'] = account
        if manager is not None:
            args['password_manager'] = manager
        return self.provider.profiles(args, task_id=task, session_id='conversation', session_key='route')

    def test_observe_displayed_passkey_account_without_selecting_it(self):
        result = self.prompt()
        self.assertEqual(result.get('kind'), 'passkey', result)
        self.assertEqual([row['hint'] for row in result['choices']], [USER])
        self.assertEqual(self.button.presses, 0)

    def test_lost_session_binding_denies_tab_and_global_inspection_without_details(self):
        def unavailable():
            raise RuntimeError('unavailable /private/path')

        self.session.check_device = unavailable
        with patch('native_auth._chrome_dialog', return_value=False) as system, \
                patch('native_auth._match', return_value=None) as picker:
            for target in ('page', None):
                result = self.prompt(target=target)
                self.assertFalse(result['success'])
                self.assertNotIn('/private/path', json.dumps(result))
            system.assert_not_called()
            picker.assert_not_called()

    def test_only_passive_tab_inspection_can_checkpoint_a_paused_prompt(self):
        from tempfile import TemporaryDirectory

        from original_engine.task import Identity, Task

        root = Path(self.enterContext(TemporaryDirectory()))
        task = Task(Identity(root, 'conversation', 'task', 'local', 'Default'), sys.executable, self.session)
        task.engine.target = 'page'

        def check(*args, **kwargs):
            self.assertTrue(task.lock.locked())
            return task._inspection_target

        with patch.dict(self.provider.independent, {self.name: task}), patch('plugin.auth_prompt', check):
            self.assertEqual(self.prompt(), 'page')
            self.assertEqual(self.prompt(wait_for_prompt=True), 'page')
            for options in (
                {'target': None}, {'target': 'other'}, {'focus': True},
                {'account': USER}, {'choice': 'choice'}, {'keychain': 'unused-test-item'},
            ):
                with self.subTest(options=options):
                    self.assertIsNone(self.prompt(**options))
                    self.assertIsNone(task._inspection_target)
            self.assertFalse(task.lock.locked())

    def test_reused_alias_cannot_authorize_previous_prompt(self):
        def replaced(method, params=None, **kwargs):
            self.provider.sessions['id'] = SimpleNamespace(**vars(self.session))
            return self.cdp(method, params, **kwargs)

        self.session.wire.call = replaced
        result = self.prompt(focus=True)
        self.assertFalse(result['success'])
        self.assertNotIn('choices', result)
        self.assertEqual(self.activations, [])
        self.assertEqual(self.button.presses, 0)

    def test_retired_route_during_tab_lookup_cannot_publish_choices(self):
        def retired(method, params=None, **kwargs):
            self.provider.profile_routes.pop(self.name, None)
            return self.cdp(method, params, **kwargs)

        self.session.wire.call = retired
        result = self.prompt()
        self.assertFalse(result['success'])
        self.assertNotIn('choices', result)
        self.assertEqual(self.button.presses, 0)

    def test_login_turn_rejects_delayed_calls_by_alias_and_id(self):
        self.choice.turn_id = 'current'
        for session in ('work', self.name):
            with self.subTest(session=session):
                args = dict(action='auth_prompt', session=session, target='page', account=USER)
                who = dict(task_id='task', session_id='conversation', session_key='route')
                stale = self.provider.profiles(args, turn_id='old', **who)
                self.assertFalse(stale['success'])
                self.assertEqual(self.button.presses, 0)
        self.assertEqual(self.provider.profiles(args, turn_id='current', **who)['state'], 'choice_pressed')

    def test_login_turn_change_during_selection_cancels_press(self):
        def resumed(method, params=None, **kwargs):
            if method == 'Browser.getWindowForTarget':
                self.choice.turn_id = 'resumed'
            return self.cdp(method, params, **kwargs)
        self.session.wire.call = resumed
        self.assertFalse(self.prompt(USER)['success'])
        self.assertEqual(self.button.presses, 0)

    def test_only_an_explicit_picker_request_can_focus_the_owned_tab(self):
        self.window.children = []
        self.assertEqual(self.prompt()['state'], 'no_prompt')
        self.assertFalse(self.prompt(focus=True, task='other')['success'])
        self.assertFalse(self.prompt(focus=True, target='unowned')['success'])
        self.assertEqual(self.activations, [])
        self.assertEqual(self.prompt(focus=True)['state'], 'no_prompt')
        self.assertEqual(self.activations, ['page'])
        self.window.children = [self.dialog]
        self.assertEqual(self.prompt(USER)['state'], 'choice_pressed')
        self.assertEqual(self.activations, ['page'])

    def test_focus_is_cancelled_if_the_task_ends_during_document_lookup(self):
        def interrupted(method, params=None, **kwargs):
            if method == 'Browser.getWindowForTarget':
                self.choice.finished = True
            return self.cdp(method, params, **kwargs)
        self.session.wire.call = interrupted
        self.assertFalse(self.prompt(focus=True)['success'])
        self.assertEqual(self.activations, [])

    def test_chrome_password_voiceover_rows_are_counted_once_and_selectable(self):
        def row(i):
            child = Node('AXStaticText')
            parent = Node('AXStaticText', child)
            child.attrs['AXValue'] = parent.attrs['AXValue'] = f'Sandi untuk {i}-{USER}'
            return parent
        rows = [row(i) for i in range(39)]
        footer = Node('AXStaticText', title='Kelola Sandi…')
        self.window.children = [Node('AXList', Node('AXScrollArea', *rows), footer, title='Isi otomatis')]
        result = self.prompt()
        self.assertEqual(result['state'], 'account_required')
        self.assertEqual([row['hint'] for row in result['choices']], [f'{i}-{USER}' for i in range(39)])
        self.assertEqual(self.prompt(manager='google_password_manager')['choices'], result['choices'])
        self.assertEqual(self.prompt(manager='apple_passwords')['state'], 'provider_unavailable')
        self.assertEqual(self.prompt(choice=result['choices'][-1]['choice'])['state'], 'choice_pressed')
        self.assertEqual([r.presses for r in rows], [0] * 38 + [1])
        self.assertEqual(rows[-1].children[0].presses + footer.presses, 0)

    def test_chrome_password_and_apple_passkey_for_same_account(self):
        google = Node('AXStaticText', title='Password for ' + USER + ', login.example.org')
        apple = Node('AXStaticText', title=USER + ' Passkey • Apple Passwords')
        self.window.children = [Node('AXList', apple, google, Node('AXStaticText', title='Manage passwords and passkeys…'),
                                     title='Autofill suggestions')]
        result = self.prompt()
        self.assertEqual(result['kind'], 'saved_account')
        self.assertEqual([r['password_manager'] for r in result['choices']],
                         ['apple_passwords', 'google_password_manager'])
        self.assertEqual([r.get('credential_type') for r in result['choices']], ['passkey', 'password'])
        self.assertEqual(self.prompt(manager='google_password_manager')['kind'], 'google_password_manager')
        self.assertEqual(self.prompt(manager='apple_passwords')['kind'], 'passkey')
        self.assertEqual(self.prompt(USER)['state'], 'user_action_required')
        selected = self.prompt(USER, manager='google_password_manager')
        self.assertEqual(selected['state'], 'choice_pressed')
        self.assertEqual(selected['kind'], 'google_password_manager')
        self.assertEqual(selected.get('credential_type'), 'password')
        self.assertEqual((apple.presses, google.presses), (0, 1))

    def test_password_and_passkey_in_the_same_manager_follow_the_selected_row(self):
        password = Node('AXStaticText', title='Sandi untuk ' + USER)
        passkey = Node('AXStaticText', title=USER + ' Kunci sandi • Pengelola Sandi Google')
        self.window.children = [Node('AXList', password, passkey, title='Isi otomatis')]
        first, last = self.prompt()['choices']
        self.assertEqual(self.prompt(choice=first['choice']).get('credential_type'), 'password')
        self.assertEqual(self.prompt(choice=last['choice']).get('credential_type'), 'passkey')
        self.assertEqual((password.presses, passkey.presses), (1, 1))

    def test_choice_expires_if_only_the_credential_type_changes(self):
        row = Node('AXStaticText', title='Password for ' + USER)
        self.window.children = [Node('AXList', row, title='Autofill suggestions')]
        old = self.prompt()['choices'][0]['choice']
        row.attrs['AXTitle'] = USER + ' Passkey • Google Password Manager'
        self.assertNotEqual(self.prompt(choice=old).get('state'), 'choice_pressed')
        self.assertEqual(row.presses, 0)

    def test_related_sites_reordered_invalidate_old_choice(self):
        one = Node('AXStaticText', title=f'Password for {USER}, one.example.org')
        two = Node('AXStaticText', title=f'Password for {USER}, two.example.org')
        menu = Node('AXList', one, two, title='Autofill suggestions')
        self.window.children = [menu]
        first, second = self.prompt()['choices']
        self.assertEqual(first['account_ref'], second['account_ref'])
        menu.children.reverse()
        self.assertNotEqual(self.prompt(choice=first['choice']).get('state'), 'choice_pressed')
        self.assertEqual((one.presses, two.presses), (0, 0))
        fresh = self.prompt()['choices'][1]
        self.assertEqual(self.prompt(choice=fresh['choice'])['state'], 'choice_pressed')
        self.assertEqual((one.presses, two.presses), (1, 0))

    def test_changed_passkey_site_invalidates_confirmation_for_same_account(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        before, = self.prompt()['choices']
        self.message.attrs['AXTitle'] = f'Masuk ke “login.example.org” dengan kunci sandi Anda untuk “{USER}”?'
        self.assertNotEqual(self.prompt(choice=before['choice']).get('state'), 'choice_pressed')
        self.assertEqual(self.button.presses, 0)
        after, = self.prompt()['choices']
        self.assertEqual(before['account_ref'], after['account_ref'])
        self.assertEqual(self.prompt(choice=after['choice'])['state'], 'choice_pressed')

    def test_mixed_list_heading_does_not_turn_an_unlabeled_account_into_a_passkey(self):
        password = Node('AXRow', Node('AXStaticText', title='••••••••'), Node('AXStaticText', title=USER))
        other = Node('AXRow', title='another')
        self.window.children = [Node('AXList', password, other, title='Passwords and passkeys')]
        result = self.prompt()
        self.assertEqual([o.get('credential_type') for o in result['choices']], ['password', None])
        self.assertEqual(result['kind'], 'saved_account')

    def test_password_prefix_in_unrelated_list_is_not_a_login(self):
        row = Node('AXStaticText', title='Password for ' + USER)
        self.window.children = [Node('AXList', row, title='History')]
        self.assertEqual(self.prompt(USER)['state'], 'no_prompt')
        self.assertEqual(row.presses, 0)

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

    def test_inspect_multiple_suggestions_preserves_display_order(self):
        option = Node('AXStaticText', title=USER + ' Kunci sandi • Apple Passwords')
        other = Node('AXStaticText', title='other-' + USER + ' Kunci sandi • Apple Passwords')
        self.window.children = [Node('AXList', option, other)]
        result = self.prompt()
        self.assertEqual(result.get('state'), 'account_required')
        self.assertEqual([row['hint'] for row in result['choices']], [USER, 'other-' + USER])
        self.assertEqual((option.presses, other.presses), (0, 0))
        self.assertEqual(self.prompt(USER).get('step'), 'select')
        self.assertEqual((option.presses, other.presses), (1, 0))

    def test_apple_passwords_with_a_named_account_and_sign_in(self):
        sign_in = Node('AXButton', title='Masuk')
        self.window.children = [Node('AXSheet', Node('AXHeading', title='Kata Sandi iCloud'),
                                    Node('AXStaticText', title=USER), sign_in)]
        self.assertEqual(self.prompt(USER).get('kind'), 'apple_passwords')
        self.assertEqual(sign_in.presses, 1)

    def test_agent_can_select_the_last_suggestion_without_a_known_email(self):
        rows = [Node('AXStaticText', title=f'{i}-{USER} Kunci sandi • Apple Passwords')
                for i in range(23)]
        footer = Node('AXStaticText', title='Kelola Sandi dan Passkeys…')
        self.window.children = [Node('AXList', *rows, footer)]
        options = self.prompt()['choices']
        self.assertEqual(len(options), len(rows))
        self.assertEqual(len({o['choice'] for o in options}), len(rows))
        self.assertEqual([o['hint'] for o in options], [f'{i}-{USER}' for i in range(23)])
        self.assertTrue(all(o['password_manager'] == 'apple_passwords' for o in options))
        self.assertFalse(any(row.presses for row in rows))
        self.assertEqual(self.prompt(choice=options[-1]['choice'])['state'], 'choice_pressed')
        self.assertEqual([row.presses for row in rows], [0]*22 + [1])
        self.assertEqual(footer.presses, 0)

    def test_choice_follows_the_displayed_manager_without_a_default(self):
        google = Node('AXStaticText', title=USER + ' Passkey • Google Password Manager')
        apple = Node('AXStaticText', title=USER + ' Kunci sandi • Apple Passwords')
        self.window.children = [Node('AXList', google, apple)]
        choices = self.prompt()['choices']
        self.assertEqual([o['password_manager'] for o in choices],
                         ['google_password_manager', 'apple_passwords'])
        self.assertEqual(self.prompt(manager='apple_passwords')['choices'], [choices[1]])
        self.assertNotEqual(self.prompt(choice=choices[1]['choice'], manager='google_password_manager')['state'],
                            'choice_pressed')
        self.assertEqual(self.prompt(choice=choices[1]['choice'])['state'], 'choice_pressed')
        self.assertEqual((google.presses, apple.presses), (0, 1))
        self.assertEqual(self.prompt(choice=choices[0]['choice'])['state'], 'choice_pressed')
        self.assertEqual((google.presses, apple.presses), (1, 1))

    def test_third_manager_is_visible_in_order_and_selectable_without_a_default(self):
        rows = [Node('AXStaticText', title=USER + suffix) for suffix in (
            ' Passkey • Google Password Manager', ', Kunci sandi · Kata Sandi Apple',
            '\nPasskey • Example Manager')]
        self.window.children = [Node('AXList', *rows)]
        options = self.prompt()['choices']
        self.assertEqual([o['password_manager'] for o in options],
                         ['google_password_manager', 'apple_passwords', 'Example Manager'])
        self.assertEqual([o['hint'] for o in options], [USER] * 3)
        self.assertEqual(len({o['choice'] for o in options}), 3)
        self.assertEqual(self.prompt(USER)['state'], 'user_action_required')
        self.assertEqual(self.prompt(manager='Example')['state'], 'provider_unavailable')
        self.assertEqual(self.prompt(manager='example manager')['choices'], [options[2]])
        self.assertNotEqual(self.prompt(choice=options[2]['choice'], manager='apple_passwords')['state'],
                            'choice_pressed')
        self.assertEqual([r.presses for r in rows], [0, 0, 0])
        selected = self.prompt(choice=options[2]['choice'], manager='Example Manager')
        self.assertEqual((selected['state'], selected['kind']), ('choice_pressed', 'passkey'))
        self.assertEqual([r.presses for r in rows], [0, 0, 1])

    def test_typed_manager_labels_stay_with_their_row_and_method(self):
        def entry(text):
            return Node('AXRow', Node('AXStaticText', title=USER), Node('AXStaticText', title=text))
        password = entry('Sandi • Example Manager')
        passkey = entry('Kunci sandi • Example Manager')
        google = Node('AXStaticText', title=USER + ' Password • Google Password Manager')
        self.window.children = [Node('AXList', password, passkey, google)]
        options = self.prompt()['choices']
        self.assertEqual([(o['credential_type'], o['password_manager']) for o in options],
                         [('password', 'Example Manager'), ('passkey', 'Example Manager'),
                          ('password', 'google_password_manager')])
        self.assertEqual(self.prompt(USER, manager='Example Manager')['state'], 'user_action_required')
        selected = self.prompt(choice=options[0]['choice'], manager='Example Manager')
        self.assertEqual((selected['kind'], selected['credential_type']), ('saved_account', 'password'))
        self.assertEqual((password.presses, passkey.presses, google.presses), (1, 0, 0))

    def test_source_change_invalidates_choice_and_confirmation_checks_current_manager(self):
        row = Node('AXStaticText', title=USER + ' Passkey • Example Manager')
        self.window.children = [Node('AXList', row)]
        choice = self.prompt()['choices'][0]['choice']
        row.attrs['AXTitle'] = USER + ' Passkey • Another Manager'
        self.assertNotEqual(self.prompt(choice=choice)['state'], 'choice_pressed')
        self.assertEqual(row.presses, 0)
        selected = self.prompt(USER, manager='Another Manager')
        self.passkey_sheet(f'Sign in to "example.org" with your passkey for "{USER}"?', 'Sign In', 'Continue')
        self.dialog.children.append(Node('AXRow', Node('AXStaticText', title='Passkey From'),
                                         Node('AXStaticText', title='Another Manager')))
        self.assertEqual(self.prompt(USER, manager='Example Manager')['state'], 'provider_unavailable')
        confirm = self.prompt(manager='Another Manager')['choices'][0]
        self.assertEqual(confirm['account_ref'], selected['account_ref'])
        self.assertEqual(self.button.presses, 0)
        self.assertEqual(self.prompt(choice=confirm['choice'], manager='Another Manager')['state'], 'choice_pressed')
        self.assertEqual(self.button.presses, 1)

    def test_unmarked_text_and_account_suffix_are_not_manager_names(self):
        rows = [Node('AXStaticText', title=t) for t in (
            USER + ' Example Manager', USER + ' Passkey • other@example.org',
            'Use a Different Passkey', 'Manage Passwords and Passkeys…')]
        self.window.children = [Node('AXList', *rows)]
        result = self.prompt()
        self.assertFalse(result.get('choices'))
        self.assertNotIn('other@example.org', json.dumps(result))
        self.assertNotEqual(self.prompt(USER, manager='Example Manager')['state'], 'choice_pressed')
        self.assertFalse(any(r.presses for r in rows))

    def test_labeled_username_and_masked_password_are_selectable_without_input_values(self):
        name = Node('AXButton', title='sample-name\nApple Passwords')
        password = Node('AXStaticText', title='other-user, ••••••••')
        footer = Node('AXStaticText', title='Manage passwords…')
        self.window.children = [Node('AXList', name, password, footer)]
        options = self.prompt()['choices']
        self.assertEqual(len(options), 2)
        self.assertEqual(options[0]['password_manager'], 'apple_passwords')
        self.assertIsNone(options[1].get('password_manager'))
        self.assertEqual([o['hint'] for o in options], ['sample-name', 'other-user'])
        self.assertNotIn('••••', json.dumps(options))
        self.assertEqual(self.prompt(choice=options[1]['choice'])['state'], 'choice_pressed')
        self.assertEqual((name.presses, password.presses, footer.presses), (0, 1, 0))

    def test_old_choice_never_selects_a_replacement_or_a_different_target(self):
        ref = self.prompt()['choices'][0]['choice']
        self.assertFalse(self.prompt(choice=ref, task='other')['success'])
        self.pages[0]['targetId'] = 'another'
        self.session.owned.add('another')
        self.assertNotEqual(self.prompt(target='another', choice=ref)['state'], 'choice_pressed')
        self.pages[0]['targetId'] = 'page'
        self.button.attrs['AXTitle'] = 'other-' + USER
        self.assertNotEqual(self.prompt(choice=ref)['state'], 'choice_pressed')
        self.assertEqual(self.button.presses, 0)

    def test_plain_account_rows_and_separate_manager_labels_in_ui_order(self):
        first = Node('AXRow', title='demo')
        last = Node('AXRow', Node('AXStaticText', title='sample'),
                    Node('AXStaticText', title='Google Password Manager'))
        cancel = Node('AXRow', title='Cancel')
        self.window.children = [Node('AXList', first, last, cancel, title='Apple Passwords')]
        options = self.prompt()['choices']
        self.assertEqual([o['password_manager'] for o in options],
                         ['apple_passwords', 'google_password_manager'])
        self.assertEqual(self.prompt(choice=options[-1]['choice'])['state'], 'choice_pressed')
        self.assertEqual((first.presses, last.presses, cancel.presses), (0, 1, 0))

    def test_masked_password_child_cannot_hide_the_saved_account(self):
        row = Node('AXRow', Node('AXStaticText', title='••••••••'), Node('AXStaticText', title=USER))
        self.window.children = [Node('AXList', row, title='Google Password Manager')]
        self.assertEqual(self.prompt(USER)['state'], 'choice_pressed')
        self.assertEqual(row.presses, 1)

    def test_confirm_is_a_separate_choice_and_can_also_appear_directly(self):
        option = self.prompt()['choices'][0]
        self.passkey_sheet(f'Sign in to "example.org" with your passkey for "{USER}"?',
                           'Sign In', 'Continue')
        self.assertNotEqual(self.prompt(choice=option['choice'])['state'], 'choice_pressed')
        confirmation = self.prompt()['choices'][0]
        self.assertEqual(confirmation['hint'], option['hint'])
        self.assertEqual(self.button.presses, 0)
        self.assertEqual(self.prompt(choice=confirmation['choice'])['state'], 'choice_pressed')
        self.assertEqual((self.button.presses, self.cancel.presses), (1, 0))

    def test_match_a_selected_passkey_across_prompts_with_similar_names(self):
        other = 'dino@example.org'
        rows = [Node('AXStaticText', title=name + ' Passkey • Apple Passwords')
                for name in (other, USER)]
        self.window.children = [Node('AXList', *rows)]
        first, last = self.prompt()['choices']
        self.assertEqual((first['hint'], last['hint']), (other, USER))
        self.assertNotEqual(first.get('account_ref'), last.get('account_ref'))
        pressed = self.prompt(choice=last['choice'])
        self.assertEqual(pressed['state'], 'choice_pressed')
        self.assertEqual(pressed['account_ref'], last['account_ref'])
        self.assertEqual([row.presses for row in rows], [0, 1])

        for name in (other, USER):
            self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{name}”?')
            confirm, = self.prompt()['choices']
            self.assertEqual(confirm['hint'], name)
            self.assertNotEqual(confirm['choice'], last['choice'])
            self.assertNotIn(name, json.dumps(pressed))
            if confirm['account_ref'] == pressed['account_ref']:
                self.assertEqual(self.prompt(choice=confirm['choice'])['state'], 'choice_pressed')
            self.assertEqual(self.button.presses, int(name == USER))

    def test_account_reference_cannot_press_or_link_accounts_across_tabs_or_sites(self):
        row, = self.prompt()['choices']
        ref = row.get('account_ref')
        self.assertTrue(ref)
        self.assertNotEqual(self.prompt(choice=ref)['state'], 'choice_pressed')
        self.assertEqual(self.button.presses, 0)
        self.pages[0]['targetId'] = 'another'
        self.session.owned.add('another')
        self.assertNotEqual(self.prompt(target='another')['choices'][0]['account_ref'], ref)
        self.pages[0].update(targetId='page', url='https://elsewhere.test/')
        self.window.attrs['AXDocument'] = self.pages[0]['url']
        self.assertNotEqual(self.prompt()['choices'][0]['account_ref'], ref)

    def test_same_account_in_two_managers_follows_the_current_request(self):
        apple = Node('AXStaticText', title=USER + ' Kunci sandi • Apple Passwords')
        google = Node('AXStaticText', title=USER + ' Passkey • Google Password Manager')
        self.window.children = [Node('AXList', apple, google)]
        self.assertEqual(self.prompt(USER, manager='google_password_manager')['state'], 'choice_pressed')
        self.assertEqual((apple.presses, google.presses), (0, 1))
        self.assertEqual(self.prompt(USER, manager='apple_passwords')['state'], 'choice_pressed')
        self.assertEqual((apple.presses, google.presses), (1, 1))
        self.assertEqual(self.prompt(USER)['state'], 'user_action_required')
        self.assertEqual((apple.presses, google.presses), (1, 1))

    def test_footer_does_not_make_an_apple_choice_a_google_choice(self):
        option = Node('AXStaticText', title=USER + ' Kunci sandi • Apple Passwords')
        self.window.children = [Node('AXList', option, Node('AXStaticText', title='Kelola Sandi dan Passkeys…'))]
        for account in (None, USER):
            result = self.prompt(account, manager='google_password_manager')
            self.assertEqual(result['state'], 'provider_unavailable')
            self.assertNotIn(USER, json.dumps(result))
        self.assertEqual(option.presses, 0)
        self.assertEqual(self.prompt(USER)['state'], 'choice_pressed')

    def test_manager_is_local_to_its_row_even_when_labels_are_separate(self):
        def row(name):
            return Node('AXRow', Node('AXStaticText', title=USER), Node('AXStaticText', title=name))
        apple, google = row('Apple Passwords'), row('Pengelola Sandi Google')
        self.window.children = [Node('AXList', google, apple)]
        self.assertEqual(self.prompt(USER, manager='apple_passwords')['state'], 'choice_pressed')
        self.assertEqual((apple.presses, google.presses), (1, 0))

    def test_confirmation_with_a_google_source_label_in_the_sheet(self):
        self.passkey_sheet(f'Sign in to "example.org" with your passkey for "{USER}"?',
                           'Sign In', 'Continue')
        self.dialog.children.append(Node('AXStaticText', title='Google Password Manager'))
        self.assertEqual(self.prompt(USER, manager='apple_passwords')['state'], 'provider_unavailable')
        self.assertEqual(self.prompt(USER, manager='google_password_manager')['state'], 'choice_pressed')
        self.assertEqual(self.button.presses, 1)

    def test_nested_verification_honors_the_requested_manager_before_any_lookup(self):
        for labels in ((), ('Google Password Manager',), ('Apple Passwords', 'Google Password Manager')):
            with self.subTest(labels=labels):
                self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
                self.dialog.children.extend(Node('AXStaticText', title=name) for name in labels)
                button = Node('AXButton', title='Buka')
                self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField'), button))
                with patch('native_auth._keychain_secret', return_value=USER) as read, patch('native_auth.time.sleep'):
                    result = self.prompt(manager='apple_passwords', keychain='test-service')
                self.assertEqual(result.get('state'), 'provider_unavailable', result)
                read.assert_not_called()
                self.assertEqual((button.presses, self.ui.typed), (0, []))
                self.assertEqual(self.prompt()['kind'], 'device_verification')

    def test_nested_verification_uses_the_displayed_source_including_named_managers(self):
        self.passkey_sheet(f'Sign in to "example.org" with your passkey for "{USER}"?', 'Sign In', 'Continue')
        self.dialog.children.append(Node('AXRow', Node('AXStaticText', title='Passkey From'),
                                         Node('AXStaticText', title='Example Manager')))
        self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField')))
        self.assertEqual(self.prompt(manager='example manager')['kind'], 'device_verification')
        self.assertEqual(self.prompt(manager='Example')['state'], 'provider_unavailable')

    def test_manager_change_during_lookup_invalidates_the_pending_sheet(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        source = Node('AXStaticText', title='Kata Sandi Apple')
        button = Node('AXButton', title='Buka')
        self.dialog.children.extend([source, Node('AXSheet', Node('AXSecureTextField'), button)])

        def change(_):
            source.attrs['AXTitle'] = 'Google Password Manager'
            return USER

        with patch('native_auth._keychain_secret', side_effect=change), patch('native_auth.time.sleep'):
            result = self.prompt(manager='Apple Passwords', keychain='test-service')
        self.assertFalse(result['success'])
        self.assertEqual((self.ui.typed, button.presses), ([], 0))

    def test_nested_identity_change_cancels_the_next_action(self):
        for change in ('account', 'site'):
            for stage in ('lookup', 'input'):
                with self.subTest(change=change, stage=stage):
                    self.ui.typed.clear()
                    self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
                    unlock = Node('AXButton', title='Buka')
                    self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField'), unlock))

                    def change_message():
                        site = 'login.example.org' if change == 'site' else 'example.org'
                        user = 'dino@example.org' if change == 'account' else USER
                        self.message.attrs['AXTitle'] = f'Masuk ke “{site}” dengan kunci sandi Anda untuk “{user}”?'

                    def lookup(_):
                        if stage == 'lookup':
                            change_message()
                        return 'fixture'

                    def fill(*args):
                        if stage == 'input':
                            change_message()
                        return Desktop.fill_secret(self.ui, *args)

                    with patch('native_auth._keychain_secret', side_effect=lookup), \
                            patch.object(self.ui, 'fill_secret', side_effect=fill), patch('native_auth.time.sleep'):
                        result = self.prompt(keychain='test-service')
                    self.assertEqual((len(self.ui.typed), unlock.presses), (int(stage == 'input'), 0))
                    self.assertFalse(result['success'])

    def test_only_matching_manager_can_press_a_named_sign_in(self):
        sign_in = Node('AXButton', title='Sign in')
        self.window.children = [Node('AXSheet', Node('AXHeading', title='Google Password Manager'),
                                     Node('AXStaticText', title=USER), sign_in)]
        self.assertEqual(self.prompt(USER, manager='apple_passwords')['state'], 'provider_unavailable')
        self.assertEqual(self.prompt(USER, manager='google_password_manager')['state'], 'choice_pressed')
        self.assertEqual(sign_in.presses, 1)

    def test_passkey_confirmation_checks_the_displayed_source(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        self.assertEqual(self.prompt(USER, manager='apple_passwords')['state'], 'provider_unavailable')
        self.dialog.children.append(Node('AXRow', Node('AXStaticText', title='Kunci Sandi Dari'),
                                         Node('AXStaticText', title='Kata Sandi')))
        self.assertEqual(self.prompt(USER, manager='google_password_manager')['state'], 'provider_unavailable')
        self.assertEqual(self.prompt(USER, manager='apple_passwords')['state'], 'choice_pressed')
        self.assertEqual(self.button.presses, 1)

    def test_provider_change_between_checks_does_not_press_the_same_button(self):
        self.button.attrs['AXTitle'] = USER + '\nGoogle Password Manager'
        original = self.ui.roots
        def replaced(pid):
            self.button.attrs['AXTitle'] = USER + '\nApple Passwords'
            return original(pid)
        calls = iter([original, replaced])
        with patch.object(self.ui, 'roots', side_effect=lambda pid: next(calls)(pid)):
            self.assertNotEqual(self.prompt(USER, manager='google_password_manager').get('state'), 'choice_pressed')
        self.assertEqual(self.button.presses, 0)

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
        self.assertEqual(self.prompt()['kind'], 'saved_account')
        self.assertEqual(self.prompt(USER, manager='google_password_manager')['state'], 'provider_unavailable')
        self.assertEqual(self.prompt(USER).get('state'), 'choice_pressed')
        self.assertEqual((option.presses, footer.presses), (1, 0))

    def test_saved_passkey_picker_with_provider_on_the_second_line(self):
        for provider in ('Apple Passwords', 'Google Password Manager'):
            with self.subTest(provider=provider):
                option = Node('AXButton', title=USER + '\n' + provider)
                other = Node('AXButton', title='other-' + USER + '\n' + provider)
                self.dialog.children = [other, option]
                self.dialog.attrs['AXTitle'] = 'Gunakan kunci sandi tersimpan untuk example.org'
                self.assertEqual(self.prompt(USER).get('state'), 'choice_pressed')
                self.assertEqual((option.presses, other.presses), (1, 0))

    def test_inline_passkey_suggestions_and_manage_footer(self):
        for suffix, footer in (
            (' Kunci sandi • Apple Passwords', 'Kelola Sandi dan Passkeys…'),
            (' Passkey • Google Password Manager', 'Manage passwords and passkeys…'),
            ('\nKunci sandi · Apple Passwords', 'Kelola Sandi dan Passkeys…'),
            (', Passkey · Google Password Manager', 'Manage passwords and passkeys...'),
        ):
            with self.subTest(suffix=suffix):
                child = Node('AXStaticText', title=USER + suffix)
                option = Node('AXStaticText', child, title=USER + suffix)
                remote = Node('AXStaticText', title='Gunakan Kunci Sandi dari Perangkat Lain')
                manage = Node('AXStaticText', title=footer)
                self.window.children = [Node('AXList', option, remote, manage)]
                self.assertEqual(self.prompt(USER).get('state'), 'choice_pressed')
                self.assertEqual((option.presses, child.presses, remote.presses, manage.presses), (1, 0, 0, 0))

    def passkey_sheet(self, text, heading='Masuk', action='Lanjutkan'):
        self.button = Node('AXButton', title=action)
        self.message = Node('AXStaticText', title=text)
        self.cancel = Node('AXButton', title='Batalkan')
        self.dialog = Node('AXSheet', Node('AXStaticText', title='Kunci Sandi'),
                           Node('AXGroup', Node('AXHeading', title=heading), self.message),
                           self.cancel, self.button)
        self.window.children = [Node('AXSheet', self.dialog)]

    def test_passkey_confirmation_after_selecting_the_exact_account(self):
        self.passkey_sheet(f'Masuk ke “\u2066example.org\u2069” dengan kunci sandi Anda untuk “{USER}”?')
        inspected = self.prompt()
        self.assertEqual(inspected.get('state'), 'account_required')
        self.assertEqual(inspected.get('step'), 'confirm')
        self.assertEqual([row['hint'] for row in inspected['choices']], [USER])
        self.assertEqual(self.button.presses, 0)
        result = self.prompt(USER)
        self.assertEqual(result.get('state'), 'choice_pressed')
        self.assertEqual(result.get('kind'), 'passkey')
        self.assertNotIn(USER, json.dumps(result))
        self.assertEqual((self.button.presses, self.cancel.presses), (1, 0))

    def test_english_confirmation_with_exact_host(self):
        self.passkey_sheet(f'Sign in to "login.example.org" with your passkey for "{USER}"?',
                           'Sign In', 'Continue')
        self.assertEqual(self.prompt(USER).get('state'), 'choice_pressed')
        self.assertEqual(self.button.presses, 1)

    def test_device_verification_inside_the_owned_passkey_sheet(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        previous = self.prompt()['choices'][0]['choice']
        unlock = Node('AXButton', title='Buka')
        field = Node('AXTextField', subrole='AXSecureTextField')
        self.dialog.children.append(Node('AXSheet', Node('AXGroup', field, unlock)))
        for args in ({}, {'choice': previous}, {'account': USER}):
            with self.subTest(args=args):
                self.assertEqual(self.prompt(**args), dict(success=True, state='user_action_required',
                                                            kind='device_verification', scope='tab'))
        self.assertEqual(self.prompt(target=None)['state'], 'no_prompt')
        self.assertFalse(self.prompt(task='peer')['success'])
        self.assertEqual((unlock.presses, self.button.presses, self.cancel.presses), (0, 0, 0))
        self.dialog.children.pop()
        self.assertEqual(self.prompt()['step'], 'confirm')

    def test_tab_verification_cannot_outlive_the_task(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField')))
        def ended(_attrs):
            self.session.owned.clear()
            return []
        with patch('psutil.process_iter', side_effect=ended):
            self.assertFalse(self.prompt()['success'])

    def test_manager_choices_are_discarded_if_the_tab_is_lost_during_inspection(self):
        apple = Node('AXStaticText', title=USER + ' Passkey • Apple Passwords')
        google = Node('AXStaticText', title='Password for ' + USER)
        self.window.children = [Node('AXList', apple, google, title='Autofill suggestions')]

        def tab_closed(_attrs):
            self.session.owned.clear()
            return []

        for manager in ('apple_passwords', 'google_password_manager'):
            with self.subTest(manager=manager):
                self.session.owned.add('page')
                self.assertEqual(self.prompt(manager=manager)['state'], 'account_required')
                with patch('psutil.process_iter', side_effect=tab_closed):
                    result = self.prompt(manager=manager)
                self.assertFalse(result['success'])
                self.assertNotIn('choices', result)
        self.assertEqual((apple.presses, google.presses), (0, 0))

    def test_completed_choice_is_reported_if_the_press_closes_the_tab(self):
        def close_after_press(button, pid):
            button.presses += 1
            self.session.owned.clear()

        self.ui.press_choice = close_after_press
        self.assertEqual(self.prompt(USER)['state'], 'choice_pressed')
        self.assertEqual(self.button.presses, 1)

    def test_unrelated_fields_are_not_device_verification_for_a_passkey(self):
        for case in ('sibling', 'ordinary', 'other_site', 'same_sheet'):
            with self.subTest(case=case):
                domain = 'elsewhere.test' if case == 'other_site' else 'example.org'
                self.passkey_sheet(f'Sign in to "{domain}" with your passkey for "{USER}"?',
                                   'Sign In', 'Continue')
                field = Node('AXTextField', subrole='' if case == 'ordinary' else 'AXSecureTextField')
                parent = self.window.children[0] if case == 'sibling' else self.dialog
                parent.children.append(field if case == 'same_sheet' else Node('AXSheet', field))
                result = self.prompt()
                self.assertEqual((result['state'], result['kind']), ('user_action_required', 'passkey'))

    def test_never_press_continue_on_an_unrelated_or_changed_prompt(self):
        text = f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?'
        for reason in ('account', 'domain', 'missing_context', 'create', 'duplicate', 'field', 'changed'):
            with self.subTest(reason=reason):
                self.passkey_sheet(text)
                if reason == 'domain':
                    self.message.attrs['AXTitle'] = text.replace('example.org” dengan', 'ample.org” dengan')
                if reason == 'missing_context':
                    self.message.attrs['AXTitle'] = USER
                if reason == 'create':
                    self.dialog.children[1].children[0].attrs['AXTitle'] = 'Buat kunci sandi'
                if reason == 'duplicate':
                    self.dialog.children.append(Node('AXButton', title='Lanjutkan'))
                if reason == 'field':
                    self.dialog.children.append(Node('AXTextField', subrole='AXSecureTextField'))
                original = self.ui.roots
                def changed(pid):
                    self.message.attrs['AXTitle'] = text.replace(USER, 'other-' + USER)
                    return original(pid)
                calls = iter([original, changed if reason == 'changed' else original])
                with patch.object(self.ui, 'roots', side_effect=lambda pid: next(calls)(pid)):
                    result = self.prompt('other-' + USER if reason == 'account' else USER)
                self.assertNotEqual(result.get('state'), 'choice_pressed')
                self.assertEqual((self.button.presses, self.cancel.presses), (0, 0))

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

    def system_dialog(self, app='Google Chrome', buttons=('Continue',)):
        process = SimpleNamespace(pid=89, info={'name': 'SecurityAgent'},
                                  exe=lambda: '/System/Library/Frameworks/Security.framework/Versions/A/'
                                              'MachServices/SecurityAgent.bundle/Contents/MacOS/SecurityAgent')
        self.enterContext(patch('psutil.process_iter', return_value=[process]))
        label = Node('AXStaticText')
        label.attrs['AXValue'] = app + ' meminta verifikasi.'
        self.secure = Node('AXTextField', subrole='AXSecureTextField')
        self.confirm = Node('AXButton', title=buttons[0])
        controls = [label, self.secure, Node('AXButton', title='Cancel'), self.confirm]
        if len(buttons) > 1:
            controls = [label, self.secure, *(Node('AXButton', title=title) for title in buttons)]
        for control in controls:
            control.pid = 89
        self.system_window = Node('AXWindow', *controls)
        self.system_window.pid = 89
        self.ui.system = [self.system_window]
        return self.system_window

    def test_empty_tab_never_claims_a_chrome_wide_request(self):
        self.window.children = []
        self.system_dialog()
        with patch('native_auth._VERIFICATION_WAIT', 0):
            result = self.prompt(secret=USER)
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))
        self.assertEqual(result, dict(success=True, state='no_prompt',
                                     chrome_prompt=dict(kind='device_verification', scope='chrome')))

    def test_shared_system_prompt_remains_inspectable_with_another_owner(self):
        self.system_dialog()
        self.provider.owners['peer'] = ('other', 'other-conversation', 'other-route')
        self.addCleanup(self.provider.owners.pop, 'peer')
        self.assertEqual(self.prompt(target=None)['state'], 'visible')
        with patch('native_auth._keychain_secret', return_value=USER) as read:
            result = self.prompt(target=None, keychain='test-service')
        read.assert_not_called()
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))
        self.assertNotEqual(result.get('state'), 'verification_submitted')

    def test_peer_arriving_during_lookup_cancels_system_action(self):
        self.system_dialog()

        def new_peer(_):
            self.provider.owners['peer'] = ('other', 'other-conversation', 'other-route')
            self.addCleanup(self.provider.owners.pop, 'peer')
            return USER

        with patch('native_auth._keychain_secret', side_effect=new_peer):
            result = self.prompt(target=None, keychain='test-service')
        self.assertFalse(result['success'])
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_peer_arriving_after_a_press_does_not_erase_the_result(self):
        self.system_dialog()

        def pressed(button, pid):
            button.presses += 1
            self.ui.system.clear()
            self.provider.owners['peer'] = ('other', 'other-conversation', 'other-route')
            self.addCleanup(self.provider.owners.pop, 'peer')

        self.ui.press_button = pressed
        result = self.prompt(target=None, secret=USER)
        self.assertEqual(self.confirm.presses, 1)
        self.assertEqual(result.get('state'), 'verification_submitted', result)

    def test_the_mac_password_sheet_inside_a_passkey_confirmation_is_filled(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        nested = Node('AXSheet', Node('AXTextField', subrole='AXSecureTextField'),
                      Node('AXButton', title='Continue'))
        self.dialog.children.append(nested)

        def press(button, pid):
            button.presses += 1
            self.dialog.children.remove(nested)

        self.ui.press_button = press
        with patch('native_auth.time.sleep', side_effect=AssertionError('No polling after a close')):
            result = self.prompt(secret='task-Mac-secret')
        self.assertEqual(result.get('state'), 'verification_submitted', result)
        self.assertEqual(result.get('kind'), 'device_verification')
        self.assertEqual([secret for _, _, secret in self.ui.typed], ['task-Mac-secret'])

    def test_nested_mac_sheet_with_localized_open_button(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        field = Node('AXTextField', subrole='AXSecureTextField')
        unlock = Node('AXButton', title='Buka')
        nested = Node('AXSheet', Node('AXGroup', field, unlock))
        self.dialog.children.append(nested)

        def press(button, pid):
            self.assertIs(button, unlock)
            self.assertEqual(pid, 31)
            button.presses += 1
            self.dialog.children.remove(nested)

        self.ui.press_button = press
        with patch('native_auth._keychain_secret', return_value=USER) as read:
            observation = self.prompt()
            self.assertEqual(observation, dict(success=True, kind='device_verification',
                                               scope='tab', state='user_action_required'))
            self.assertEqual((unlock.presses, self.ui.typed), (0, []))
            read.assert_not_called()
            result = self.prompt(keychain='test-service')
        self.assertEqual(result.get('state'), 'verification_submitted', result)
        read.assert_called_once_with('test-service')
        self.assertEqual(self.ui.typed, [(field, 31, USER)])
        self.assertEqual((unlock.presses, self.button.presses), (1, 0))
        self.assertNotIn(USER, json.dumps(result))

    def split_sheet(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        field = Node('AXTextField', subrole='AXSecureTextField')
        field.pid = 47
        unlock = Node('AXButton', title='Buka')
        self.dialog.children.append(Node('AXSheet', Node('AXGroup', field, unlock)))
        return field, unlock

    def test_split_sheet_checks_apple_field_separately_from_chrome_button(self):
        field, unlock = self.split_sheet()
        self.dialog.children.insert(0, Node('AXStaticText', title='Apple Passwords'))
        with patch.object(self.ui, 'apple_auth_helper', create=True, side_effect=lambda pid: pid == 47) as verify, \
                patch.object(self.ui, 'press_button', side_effect=lambda *args: self.dialog.children.pop()) as press, \
                patch('native_auth._keychain_secret', return_value=USER) as read:
            result = self.prompt(manager='apple_passwords', keychain='test-service')
        self.assertEqual(result.get('state'), 'verification_submitted', result)
        self.assertEqual(self.ui.typed, [(field, 47, USER)])
        verify.assert_called_with(47)
        read.assert_called_once_with('test-service')
        press.assert_called_once_with(unlock, 31)
        self.assertNotIn(USER, json.dumps(result))

    def test_split_sheet_wrong_process_never_reads_keychain(self):
        for bad in ('field', 'button', 'unreadable', 'sheet', 'system'):
            with self.subTest(bad=bad), patch('native_auth.time.sleep'):
                field, unlock = self.split_sheet()
                if bad == 'button':
                    unlock.pid = 47
                elif bad == 'unreadable':
                    field.pid = None
                elif bad == 'sheet':
                    self.window.children[0].pid = 47
                elif bad == 'system':
                    self.system_dialog()
                    self.secure.pid = 47
                with patch.object(self.ui, 'apple_auth_helper', create=True, return_value=bad != 'field'), \
                        patch('native_auth._keychain_secret', return_value=USER) as read:
                    result = self.prompt(target=None if bad == 'system' else 'page', keychain='test-service')
                read.assert_not_called()
                self.assertEqual(result.get('state'), 'user_action_required', result)
                self.assertEqual((self.ui.typed, unlock.presses), ([], 0))

    def test_split_sheet_rechecks_both_owners_before_input_and_press(self):
        for change in ('field', 'button', 'after_input'):
            with self.subTest(change=change), patch('native_auth.time.sleep'):
                field, unlock = self.split_sheet()
                self.ui.typed.clear()

                def lookup(service):
                    if change == 'field':
                        field.pid = 48
                    if change == 'button':
                        unlock.pid = 47
                    return USER

                def fill(node, pid, value):
                    self.ui.typed.append((node, pid, value))
                    field.pid = 31
                    return True

                with patch.object(self.ui, 'apple_auth_helper', create=True, return_value=True), \
                        patch.object(self.ui, 'fill_secret', side_effect=fill), \
                        patch('native_auth._keychain_secret', side_effect=lookup):
                    result = self.prompt(keychain='test-service')
                self.assertFalse(result['success'], result)
                self.assertEqual(self.ui.typed, [(field, 47, USER)] if change == 'after_input' else [])
                self.assertEqual(unlock.presses, 0)

    def test_the_fill_presses_the_nested_password_sheets_own_button(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        unlock = Node('AXButton', title='Buka Kunci')
        # The outer passkey sheet also offers Continue. Only the sheet that
        # holds the secure field may be confirmed by the fill.
        self.dialog.children.insert(-2, Node('AXButton', title='Continue'))
        nested = Node('AXSheet', Node('AXTextField', subrole='AXSecureTextField'), unlock)
        self.dialog.children.append(nested)
        pressed = []

        def press(button, pid):
            pressed.append(button)
            self.dialog.children.remove(nested)

        self.ui.press_button = press
        with patch('native_auth.time.sleep', side_effect=AssertionError('No polling after a close')):
            result = self.prompt(secret='task-Mac-secret')
        self.assertEqual(result.get('state'), 'verification_submitted', result)
        self.assertEqual(pressed, [unlock])

    def test_unrelated_or_ambiguous_controls_never_read_the_keychain(self):
        for case in ('other_sheet', 'two_fields', 'two_buttons', 'missing_button'):
            with self.subTest(case=case):
                self.ui.typed.clear()
                self.passkey_sheet(f'Sign in to "example.org" with your passkey for "{USER}"?',
                                   'Sign In', 'Continue')
                field = Node('AXSecureTextField')
                button = Node('AXButton', title='Unlock')
                nested = Node('AXSheet', field)
                if case == 'other_sheet':
                    nested.children.append(Node('AXSheet', button))
                if case == 'two_fields':
                    nested.children.append(button)
                    other = Node('AXSheet', Node('AXSecureTextField'), Node('AXButton', title='OK'))
                    self.dialog.children.append(other)
                if case == 'two_buttons':
                    nested.children.extend([button, Node('AXButton', title='Continue')])
                self.dialog.children.append(nested)
                with patch('native_auth._keychain_secret') as read, patch('native_auth.time.sleep'):
                    result = self.prompt(keychain='test-service')
                read.assert_not_called()
                self.assertEqual(result.get('state'), 'user_action_required', result)
                self.assertEqual((self.ui.typed, self.button.presses, button.presses), ([], 0, 0))

    def test_read_only_secure_field_never_reads_the_keychain_or_presses(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        button = Node('AXButton', title='Buka')
        self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField'), button))
        self.ui.can_fill_secret = lambda field, pid: False
        with patch('native_auth._keychain_secret', return_value=USER) as read, patch('native_auth.time.sleep'):
            result = self.prompt(keychain='test-service')
        read.assert_not_called()
        self.assertEqual(result.get('state'), 'user_action_required', result)
        self.assertEqual((self.ui.typed, button.presses), ([], 0))

    def test_rejected_secure_write_never_confirms_or_retries(self):
        self.system_dialog()
        with patch.object(self.ui, 'fill_secret', return_value=False) as write:
            result = self.prompt(target=None, secret=USER)
        write.assert_called_once_with(self.secure, 89, USER)
        self.assertEqual(self.confirm.presses, 0)
        self.assertEqual(result.get('state'), 'user_action_required', result)
        self.assertNotIn(USER, json.dumps(result))

    def test_sheet_changed_after_secure_write_never_confirms(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        button = Node('AXButton', title='Buka')
        sheet = Node('AXSheet', Node('AXSecureTextField'), button)
        self.dialog.children.append(sheet)

        def replace(field, pid, secret):
            sheet.children[1] = Node('AXButton', title='Buka')
            return True

        with patch.object(self.ui, 'fill_secret', side_effect=replace) as write, patch('native_auth.time.sleep'):
            result = self.prompt(secret=USER)
        write.assert_called_once()
        self.assertEqual((button.presses, sheet.children[1].presses), (0, 0))
        self.assertFalse(result['success'], result)
        self.assertNotIn(USER, json.dumps(result))

    def test_tab_request_never_reads_keychain_for_another_windows_system_dialog(self):
        self.window.children = []
        for manager in (None, 'apple_passwords'):
            with self.subTest(manager=manager), patch('native_auth._keychain_secret', return_value=USER) as read, \
                    patch('native_auth._VERIFICATION_WAIT', 0):
                self.system_dialog()
                self.ui.typed.clear()
                result = self.prompt(manager=manager, keychain='test-service')
                read.assert_not_called()
                self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))
                self.assertEqual(result.get('state'), 'no_prompt', result)
                self.assertEqual(result['chrome_prompt']['scope'], 'chrome')

    def test_stale_verification_after_keychain_lookup_never_types_or_presses(self):
        for case in ('tab_lost', 'field_replaced', 'button_replaced', 'system_closed'):
            with self.subTest(case=case):
                self.session.owned.add('page')
                self.ui.typed.clear()
                if case == 'system_closed':
                    self.window.children = []
                    sheet = self.system_dialog()
                    button = self.confirm
                else:
                    self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
                    button = Node('AXButton', title='Buka')
                    sheet = Node('AXSheet', Node('AXSecureTextField'), button)
                    self.dialog.children.append(sheet)

                def change(_service):
                    if case == 'tab_lost':
                        self.session.owned.clear()
                    elif case == 'field_replaced':
                        sheet.children[0] = Node('AXSecureTextField')
                    elif case == 'button_replaced':
                        sheet.children[1] = Node('AXButton', title='Buka')
                    else:
                        self.ui.system.clear()
                    return USER

                with patch('native_auth._keychain_secret', side_effect=change) as read, \
                        patch('native_auth.time.sleep'):
                    result = self.prompt(target=None if case == 'system_closed' else 'page', keychain='test-service')
                read.assert_called_once_with('test-service')
                self.assertEqual((self.ui.typed, button.presses), ([], 0))
                self.assertFalse(result['success'], result)
                self.assertNotIn(USER, json.dumps(result))

    def test_a_passkey_choice_without_a_password_request_does_not_read_keychain(self):
        self.dialog.children = [Node('AXButton', title='Continue')]
        with patch('native_auth._keychain_secret') as read:
            result = self.prompt(keychain='test-service')
        self.assertEqual((result.get('kind'), result.get('state')), ('passkey', 'user_action_required'), result)
        self.assertEqual((self.dialog.children[0].presses, self.ui.typed), (0, []))
        read.assert_not_called()

    def test_verification_without_a_secret_never_touches_the_system_dialog(self):
        self.window.children = []
        self.system_dialog()
        result = self.prompt()
        self.assertEqual(result.get('state'), 'no_prompt', result)
        self.assertEqual(result.get('chrome_prompt'), {'kind': 'device_verification', 'scope': 'chrome'})
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_verification_never_fills_a_dialog_that_does_not_name_chrome(self):
        self.window.children = []
        self.system_dialog(app='Another App')
        with patch('native_auth._VERIFICATION_WAIT', 0):
            result = self.prompt(secret='task-Mac-secret')
        self.assertNotEqual(result.get('state'), 'verification_submitted')
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_verification_reports_a_dialog_that_survives_the_confirmation(self):
        self.system_dialog()
        self.ui.close_on_press = False
        with patch('native_auth.time.sleep', side_effect=lambda _: None):
            result = self.prompt(target=None, secret='task-Mac-secret')
        self.assertEqual(result.get('state'), 'verification_pending', result)
        self.assertEqual(result.get('scope'), 'chrome')
        self.assertEqual(self.confirm.presses, 1)

    def test_verification_reads_the_mac_password_from_the_keychain_without_echo(self):
        self.window.children = []
        self.system_dialog()
        with patch('native_auth._keychain_secret', return_value='keychain-Mac-secret') as read:
            result = self.prompt(target=None, keychain='dyra/macos/verify')
        read.assert_called_once_with('dyra/macos/verify')
        self.assertEqual(result.get('state'), 'verification_submitted', result)
        self.assertEqual([secret for _, _, secret in self.ui.typed], ['keychain-Mac-secret'])
        self.assertNotIn('keychain-Mac-secret', json.dumps(result))

    def test_verification_refuses_two_secret_sources_or_a_wait(self):
        self.window.children = []
        self.system_dialog()
        for kwargs in ({'secret': 'a', 'keychain': 'b'}, {'secret': 'a', 'wait_for_verification': True}):
            with self.subTest(**kwargs):
                self.assertFalse(self.prompt(**kwargs)['success'])
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_a_password_sheet_is_never_read_from_a_web_page_field(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        page = Node('AXWebArea', Node('AXTextField', subrole='AXSecureTextField'))
        self.dialog.children.append(page)
        result = self.prompt(secret='task-Mac-secret')
        self.assertEqual(result.get('state'), 'user_action_required', result)
        self.assertEqual((self.ui.typed, self.button.presses), ([], 0))

    def add_second_system_dialog(self):
        second = Node('AXWindow', Node('AXStaticText', title='Google Chrome meminta verifikasi.'),
                      Node('AXTextField', subrole='AXSecureTextField'),
                      Node('AXButton', title='Continue'))
        self.ui.system.append(second)

    def test_two_open_chrome_requests_are_never_guessed(self):
        self.system_dialog()
        self.add_second_system_dialog()
        result = self.prompt(target=None, secret='task-Mac-secret')
        self.assertFalse(result['success'])
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_password_display_counts_as_a_second_chrome_request(self):
        self.system_dialog()
        self.add_second_system_dialog()
        self.ui.system[1].children[0].attrs['AXTitle'] = 'Google Chrome sedang mencoba menampilkan sandi'
        self.assertFalse(self.prompt(target=None)['success'])
        with patch('native_auth._keychain_secret', return_value=USER) as read:
            result = self.prompt(target=None, keychain='test-service')
        self.assertFalse(result['success'], result)
        read.assert_not_called()
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_system_request_is_distinguishable_even_when_chrome_stops_responding(self):
        label = self.system_dialog().children[0]
        for request, text in (
                ('password_display', 'Google Chrome sedang mencoba menampilkan sandi'),
                ('password_display', '“Google Chrome” wants to show passwords.'),
                ('password_autofill', 'Google Chrome sedang mencoba mengisi otomatis sandi.'),
                ('password_autofill', 'Google Chrome is trying to autofill passwords.')):
            with self.subTest(request=request, text=text):
                label.attrs['AXValue'] = text
                self.assertEqual(self.prompt(target=None).get('request'), request)
                self.assertEqual(self.prompt().get('chrome_prompt', {}).get('request'), request)
                with patch.object(self.session.wire, 'call', side_effect=TimeoutError):
                    self.assertEqual(self.prompt().get('request'), request)
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_localized_autofill_uses_the_confirmation_even_if_cancel_is_default(self):
        system = self.system_dialog()
        system.children[0].attrs['AXValue'] = 'Google Chrome sedang mencoba mengisi otomatis sandi.'
        cancel = system.children[2]
        cancel.attrs.update(AXTitle='Batalkan', AXSubrole='AXDefaultButton')
        result = self.prompt(target=None, secret='synthetic-device-input')
        self.assertEqual(result.get('state'), 'verification_submitted', result)
        self.assertEqual(result.get('request'), 'password_autofill')
        self.assertEqual((self.confirm.presses, cancel.presses, len(self.ui.typed)), (1, 0, 1))

    def test_autofill_replaced_with_a_different_request_during_lookup(self):
        label = self.system_dialog().children[0]
        label.attrs['AXValue'] = 'Google Chrome is trying to autofill passwords.'

        def replace_request(_):
            label.attrs['AXValue'] = 'Google Chrome wants to use a key.'
            return USER

        with patch('native_auth._keychain_secret', side_effect=replace_request):
            result = self.prompt(target=None, keychain='test-service')
        self.assertFalse(result['success'], result)
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_deep_native_groups_keep_the_same_sheet_and_refuse_ambiguous_fields(self):
        system = self.system_dialog()
        controls = Node('AXGroup', *system.children[1:])
        nested = controls
        for _ in range(5):
            nested = Node('AXGroup', nested)
        system.children[1:] = [nested]
        self.assertEqual(self.prompt(target=None)['state'], 'visible')
        controls.children.append(Node('AXSecureTextField'))
        with patch('native_auth._keychain_secret') as read:
            self.assertEqual(self.prompt(target=None, keychain='test-service')['state'], 'user_action_required')
            read.assert_not_called()
        controls.children.pop()
        result = self.prompt(target=None, secret='synthetic-device-input')
        self.assertEqual(result.get('state'), 'verification_submitted', result)
        self.assertEqual([entry[0] for entry in self.ui.typed], [self.secure])
        self.assertEqual(self.confirm.presses, 1)

    def test_password_display_stays_visible_without_applying_a_login_secret(self):
        for text in ('Google Chrome sedang mencoba menampilkan sandi',
                     'Google Chrome mencoba menampilkan kata sandi.',
                     'Google Chrome is trying to show passwords.',
                     'Google Chrome wants to show passwords.',
                     'Google Chrome ingin menampilkan sandi.'):
            with self.subTest(text=text), patch('native_auth._VERIFICATION_WAIT', 0), \
                    patch('native_auth._keychain_secret', return_value=USER) as read:
                self.system_dialog().children[0].attrs['AXValue'] = text
                self.assertEqual(self.prompt(target=None)['state'], 'visible')
                result = self.prompt(target=None, keychain='test-service')
                self.assertEqual(result, dict(success=True, scope='chrome',
                                 kind='device_verification', state='user_action_required', request='password_display'))
                read.assert_not_called()
                self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_password_display_replacing_verification_before_input_is_left_alone(self):
        label = self.system_dialog().children[0]

        def change_request(_):
            label.attrs['AXValue'] = 'Google Chrome is trying to show passwords.'
            return USER

        with patch('native_auth._keychain_secret', side_effect=change_request):
            result = self.prompt(target=None, keychain='test-service')
        self.assertFalse(result['success'], result)
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_ambiguous_system_signal_does_not_erase_a_tab_selection(self):
        row, = self.prompt()['choices']
        self.system_dialog()
        self.add_second_system_dialog()
        result = self.prompt(choice=row['choice'])
        self.assertEqual(self.button.presses, 1)
        self.assertEqual(result.get('state'), 'choice_pressed', result)
        self.assertEqual(result['account_ref'], row['account_ref'])
        self.assertNotIn('chrome_prompt', result)
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_ambiguous_system_signal_after_a_press_reports_pending_without_repeating(self):
        self.system_dialog()

        def press(button, pid):
            button.presses += 1
            self.add_second_system_dialog()

        self.ui.press_button = press
        with patch('native_auth.time.sleep'):
            result = self.prompt(target=None, secret=USER)
        self.assertEqual(self.confirm.presses, 1)
        self.assertEqual(result.get('state'), 'verification_pending', result)

    def test_unreadable_second_window_does_not_prove_unique_ownership(self):
        self.system_dialog()
        unreadable = Node('AXWindow')
        self.ui.system.append(unreadable)
        text = self.ui.text

        def inspect(node, key):
            if node is unreadable:
                raise ConsentError('consent_ax_read:-25204')
            return text(node, key)

        self.ui.text = inspect
        with patch('native_auth._keychain_secret', return_value=USER) as read:
            result = self.prompt(target=None, keychain='test-service')
        self.assertFalse(result['success'])
        read.assert_not_called()
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_empty_tab_reports_late_verification_without_acting_on_a_different_request(self):
        self.window.children = []
        self.system_dialog()
        elapsed = [0.0]

        def arrive(seconds):
            elapsed[0] += seconds
            self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
            self.dialog.children.append(Node('AXStaticText', title='Apple Passwords'))
            self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField'), Node('AXButton', title='Buka')))

        with patch('native_auth.time.sleep', side_effect=arrive), \
                patch('native_auth.time.monotonic', side_effect=lambda: elapsed[0]), \
                patch('native_auth._keychain_secret') as read:
            result = self.prompt(manager='apple_passwords', keychain='test-service')
        self.assertEqual(result.get('scope'), 'tab', result)
        self.assertEqual(result['kind'], 'device_verification')
        self.assertEqual(result['state'], 'user_action_required')
        self.assertEqual(result['chrome_prompt']['scope'], 'chrome')
        self.assertGreater(elapsed[0], 0)
        read.assert_not_called()
        self.assertEqual((self.ui.typed, self.confirm.presses, self.activations), ([], 0, []))

    def test_empty_tab_wait_stops_on_navigation_or_task_end(self):
        self.window.children = []
        for change in ('navigate', 'stop'):
            self.pages[0]['url'] = self.window.attrs['AXDocument'] = URL
            self.session.owned.add('page')

            def changed(_):
                if change == 'stop':
                    self.session.owned.clear()
                else:
                    self.pages[0]['url'] = self.window.attrs['AXDocument'] = URL + '/next'

            with self.subTest(change=change), patch('native_auth.time.sleep', side_effect=changed) as sleep, \
                    patch('native_auth._keychain_secret') as read:
                result = self.prompt(keychain='test-service')
                self.assertFalse(result['success'], result)
                sleep.assert_called_once()
                read.assert_not_called()
        self.assertEqual(self.ui.typed, [])

    def test_empty_tab_wait_has_a_single_arrival_budget(self):
        self.window.children = []
        elapsed = [0.0]

        def advance(seconds):
            elapsed[0] += seconds

        with patch('native_auth.time.sleep', side_effect=advance), \
                patch('native_auth.time.monotonic', side_effect=lambda: elapsed[0]):
            self.assertEqual(self.prompt()['state'], 'no_prompt')
            self.assertEqual(elapsed[0], 0)
            self.assertEqual(self.prompt(secret=USER)['state'], 'no_prompt')
        self.assertGreaterEqual(elapsed[0], 4.75)
        self.assertLessEqual(elapsed[0], 5.0)
        self.assertEqual((self.ui.typed, self.activations), ([], []))

    def test_system_arrival_wait_stops_before_another_scan_after_stop_or_expiry(self):
        for reason in ('stop', 'expiry'):
            self.session.owned.add('page')
            with self.subTest(reason=reason), patch('native_auth.time') as clock, \
                    patch('psutil.process_iter', return_value=[]) as scans:
                clock.monotonic.side_effect = lambda: 6 * clock.sleep.call_count
                if reason == 'stop':
                    clock.sleep.side_effect = lambda _: self.session.owned.clear()
                result = self.prompt(target=None, secret=USER)
                self.assertEqual(scans.call_count, 1)
                self.assertEqual(result['success'], reason == 'expiry')
        self.assertEqual(self.ui.typed, [])

    def test_system_only_request_waits_for_a_late_system_prompt(self):
        self.window.children = []
        self.system_dialog()
        self.ui.system = []
        elapsed = [0.0]

        def arrive(seconds):
            elapsed[0] += seconds
            self.ui.system = [self.system_window]

        with patch('native_auth.time.sleep', side_effect=arrive), \
                patch('native_auth.time.monotonic', side_effect=lambda: elapsed[0]):
            result = self.prompt(target=None, secret='task-Mac-secret')
        self.assertEqual(result.get('state'), 'verification_submitted', result)
        self.assertGreater(elapsed[0], 0)
        self.assertEqual(self.confirm.presses, 1)
        self.assertEqual(len(self.ui.typed), 1)

    def test_prompt_that_never_arrives_does_not_type_anywhere(self):
        self.window.children = []
        elapsed = [0.0]

        def advance(seconds):
            elapsed[0] += seconds

        with patch('native_auth.time.sleep', side_effect=advance), \
                patch('native_auth.time.monotonic', side_effect=lambda: elapsed[0]):
            result = self.prompt(target=None, secret='task-Mac-secret')
        self.assertEqual(result.get('state'), 'no_prompt', result)
        self.assertGreater(elapsed[0], 0)
        self.assertLessEqual(elapsed[0], 5.0)
        self.assertEqual(self.ui.typed, [])

    def test_system_only_verification_is_filled_from_a_supplied_secret(self):
        self.system_dialog()
        with patch.object(self.session.wire, 'call', side_effect=AssertionError('CDP must not be used')):
            result = self.prompt(target=None, secret='task-Mac-secret')
        self.assertEqual(result.get('state'), 'verification_submitted', result)
        self.assertEqual(result.get('scope'), 'chrome')
        self.assertEqual([secret for _, _, secret in self.ui.typed], ['task-Mac-secret'])

    def system_prompt(self, app='Google Chrome'):
        process = SimpleNamespace(pid=89, info={'name': 'SecurityAgent'},
                                  exe=lambda: '/System/Library/Frameworks/Security.framework/Versions/A/'
                                              'MachServices/SecurityAgent.bundle/Contents/MacOS/SecurityAgent')
        self.enterContext(patch('psutil.process_iter', return_value=[process]))
        self.cancel = Node('AXButton', title='Batalkan')
        label = Node('AXStaticText')
        label.attrs['AXValue'] = app + ' meminta verifikasi.'
        field = Node('AXTextField', subrole='AXSecureTextField')
        system = Node('AXWindow', label, field, self.cancel)
        self.ui.roots = lambda pid: [system] if pid == 89 else self.ui.windows
        return system

    def test_system_verification_accepts_the_same_secure_field_roles_as_a_passkey_sheet(self):
        system = self.system_prompt()
        system.children[1] = Node('AXSecureTextField')
        self.assertEqual(self.prompt(target=None)['state'], 'visible')
        with patch.object(self.session.wire, 'call', side_effect=TimeoutError):
            self.assertEqual(self.prompt(), dict(success=True, state='user_action_required',
                                                 kind='device_verification', scope='chrome'))
        system.children[1] = Node('AXTextField')
        self.assertEqual(self.prompt(target=None)['state'], 'no_prompt')
        self.assertEqual(self.cancel.presses, 0)

    def test_blocked_chrome_reports_device_verification_without_claiming_or_pressing_it(self):
        self.system_prompt()
        expected = dict(success=True, state='user_action_required', kind='device_verification', scope='chrome')
        with patch.object(self.session.wire, 'call', side_effect=TimeoutError):
            self.assertEqual(self.prompt(), expected)
            self.assertEqual(self.prompt(USER), expected)
            self.assertFalse(self.prompt(target='manual')['success'])
            self.assertFalse(self.prompt(task='peer')['success'])
        # A system dialog by itself cannot identify a tab. A responsive
        # Chrome window must keep its own result.
        self.window.children = []
        self.assertEqual(self.prompt()['state'], 'no_prompt')
        self.assertEqual((self.cancel.presses, self.button.presses), (0, 0))

    def test_responsive_tab_keeps_its_own_result_while_system_prompt_appears_and_closes(self):
        self.window.children = []
        system = self.system_prompt('Another App')
        self.assertEqual(self.prompt(), {'success': True, 'state': 'no_prompt'})
        system.children[0].attrs['AXValue'] = 'Google Chrome meminta verifikasi.'
        result = self.prompt()
        self.assertEqual(result['state'], 'no_prompt')
        self.assertEqual(result.get('chrome_prompt'), {'kind': 'device_verification', 'scope': 'chrome'})
        system.children.clear()
        self.assertEqual(self.prompt(), {'success': True, 'state': 'no_prompt'})
        self.assertEqual((self.activations, self.cancel.presses), ([], 0))

    def test_shared_device_prompt_does_not_replace_a_responsive_picker(self):
        self.system_prompt()
        result = self.prompt()
        self.assertEqual((result['state'], result['kind']), ('account_required', 'passkey'))
        self.assertEqual(len(result['choices']), 1)
        self.assertEqual(result.get('chrome_prompt'), {'kind': 'device_verification', 'scope': 'chrome'})
        self.assertEqual((self.button.presses, self.cancel.presses), (0, 0))

    def test_verification_that_appears_on_selection_does_not_lose_the_press_result(self):
        def select(button, pid):
            button.presses += 1
            self.system_prompt()
        self.ui.press_choice = select
        result = self.prompt(USER)
        self.assertEqual(result['state'], 'choice_pressed')
        self.assertEqual(result.get('chrome_prompt'), {'kind': 'device_verification', 'scope': 'chrome'})
        self.assertEqual((self.button.presses, self.cancel.presses), (1, 0))

    def test_device_only_inspection_never_contacts_chrome_or_needs_a_tab_id(self):
        system = self.system_prompt()
        with patch.object(self.session.wire, 'call', side_effect=AssertionError('CDP must not be used')):
            self.assertEqual(self.prompt(target=None), dict(success=True, scope='chrome',
                                                           state='visible', kind='device_verification'))
            system.children.clear()
            self.assertEqual(self.prompt(target=None), dict(success=True, scope='chrome', state='no_prompt'))
        self.assertEqual((self.activations, self.cancel.presses), ([], 0))

    def test_watch_for_late_system_prompt_never_contacts_chrome_or_enters_input(self):
        system = self.system_dialog()
        self.ui.system.clear()
        with patch.object(self.session.wire, 'call', side_effect=AssertionError('Unexpected CDP call')), \
                patch('native_auth.time.sleep', side_effect=lambda _: self.ui.system.append(system)) as sleep:
            self.assertEqual(self.prompt(target=None)['state'], 'no_prompt')
            sleep.assert_not_called()
            result = self.prompt(target=None, wait_for_prompt=True)
            self.assertEqual((result.get('state'), result.get('scope')), ('visible', 'chrome'))
            sleep.assert_called_once()
        self.assertEqual((self.ui.typed, self.confirm.presses, self.activations), ([], 0, []))

    def test_watch_for_late_picker_is_passive_and_stops_on_navigation(self):
        self.window.children.clear()
        with patch('native_auth.time.sleep', side_effect=lambda _: self.window.children.append(self.dialog)):
            self.assertEqual(self.prompt(wait_for_prompt=True)['state'], 'account_required')
        self.window.children.clear()
        with patch('native_auth.time.sleep', side_effect=lambda _: self.pages[0].update(url=URL + '?next')):
            self.assertFalse(self.prompt(wait_for_prompt=True)['success'])
        self.assertEqual((self.ui.typed, self.button.presses, self.activations), ([], 0, []))

    def test_watch_for_prompt_reports_shared_signal_without_claiming_it(self):
        self.window.children.clear()
        self.system_dialog()
        with patch('native_auth.time.sleep', side_effect=AssertionError('Prompt already visible')):
            result = self.prompt(wait_for_prompt=True)
        self.assertEqual(result['state'], 'no_prompt')
        self.assertEqual(result['chrome_prompt']['scope'], 'chrome')
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_watch_for_prompt_is_bounded_and_stops_on_ownership_loss(self):
        with patch('native_auth.time') as clock:
            clock.monotonic.side_effect = lambda: .25 * clock.sleep.call_count
            result = self.prompt(target=None, wait_for_prompt=True)
            self.assertEqual(result['state'], 'no_prompt')
            self.assertGreater(clock.sleep.call_count, 0)
            self.assertLessEqual(clock.sleep.call_count, 20)
        with patch('native_auth.time.sleep', side_effect=lambda _: self.session.owned.clear()) as sleep:
            self.assertFalse(self.prompt(target=None, wait_for_prompt=True)['success'])
            sleep.assert_called_once()

    def test_watch_for_prompt_never_combines_inspection_with_an_action(self):
        self.system_dialog()
        for kwargs in (dict(target=None, secret='example'), dict(target=None, keychain='test-service'),
                       dict(account=USER), dict(choice='row'), dict(focus=True), dict(wait_for_verification=True)):
            with self.subTest(keys=list(kwargs)), patch('native_auth._keychain_secret') as read:
                self.assertFalse(self.prompt(wait_for_prompt=True, **kwargs)['success'])
                read.assert_not_called()
        self.assertEqual((self.ui.typed, self.confirm.presses, self.button.presses, self.activations),
                         ([], 0, 0, []))

    def test_touch_id_only_is_visible_and_never_accepts_input(self):
        system = self.system_dialog()
        system.children[1] = Node('AXStaticText', title='Gunakan Touch ID untuk melanjutkan.')
        with patch('native_auth._keychain_secret') as read:
            result = self.prompt(target=None)
            self.assertEqual((result.get('state'), result.get('method')), ('visible', 'touch_id'))
            self.assertEqual(self.prompt()['chrome_prompt']['method'], 'touch_id')
            self.assertEqual(self.prompt(target=None, keychain='test-service')['state'], 'user_action_required')
            read.assert_not_called()
        system.children[0].attrs['AXValue'] = 'Another App wants to use Google Chrome.'
        self.assertEqual(self.prompt(target=None)['state'], 'no_prompt')
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_touch_id_in_a_passkey_sheet_stays_on_its_tab_until_the_method_changes(self):
        self.passkey_sheet(f'Sign in to "example.org" with your passkey for "{USER}"?', 'Sign In', 'Continue')
        biometric = Node('AXSheet', Node('AXStaticText', title='Use Touch ID to continue.'))
        self.dialog.children.append(biometric)
        with patch('native_auth._keychain_secret') as read:
            result = self.prompt(keychain='test-service')
            self.assertEqual(result, dict(success=True, scope='tab', state='user_action_required',
                                          kind='device_verification', method='touch_id'))
            read.assert_not_called()
        self.assertEqual(self.prompt(target=None)['state'], 'no_prompt')
        with patch('native_auth.time.sleep', side_effect=lambda _: biometric.children.append(
                Node('AXSecureTextField'))) as sleep:
            result = self.prompt(wait_for_verification=True)
            sleep.assert_called_once()
        self.assertEqual(result['kind'], 'device_verification')
        self.assertNotIn('method', result)
        self.assertEqual((self.ui.typed, self.button.presses, self.activations), ([], 0, []))

    def test_wait_stops_if_the_system_request_changes_in_place(self):
        label = self.system_dialog().children[0]
        label.attrs['AXValue'] = 'Google Chrome is trying to autofill passwords.'
        with patch('native_auth.time.sleep', side_effect=lambda _: label.attrs.update(
                AXValue='Google Chrome wants to show your saved password.')) as sleep:
            result = self.prompt(target=None, wait_for_verification=True)
            sleep.assert_called_once()
        self.assertEqual(result['request'], 'password_display')
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_extended_password_display_labels_never_enter_a_login_secret(self):
        system = self.system_dialog()
        for label in ('Google Chrome wants to show your saved password.',
                      '“Google Chrome” is trying to reveal a password.',
                      'Google Chrome ingin melihat kata sandi tersimpan.'):
            system.children[0].attrs['AXValue'] = label
            with self.subTest(label=label), patch('native_auth._keychain_secret') as read:
                result = self.prompt(target=None, keychain='test-service')
                self.assertEqual(result.get('request'), 'password_display')
                self.assertEqual(result['state'], 'user_action_required')
                read.assert_not_called()
        self.assertEqual((self.ui.typed, self.confirm.presses), ([], 0))

    def test_wait_for_chrome_verification_rechecks_without_contacting_chrome(self):
        system = self.system_prompt()
        with patch.object(self.session.wire, 'call', side_effect=AssertionError('Unexpected CDP call')), \
                patch('native_auth.time.sleep', side_effect=lambda _: system.children.clear()) as sleep:
            self.assertEqual(self.prompt(target=None)['state'], 'visible')
            sleep.assert_not_called()
            self.assertEqual(self.prompt(target=None, wait_for_verification=True),
                             dict(success=True, scope='chrome', state='no_prompt'))
            sleep.assert_called_once()
        self.assertEqual((self.activations, self.cancel.presses), ([], 0))

    def test_wait_for_tab_verification_returns_current_confirmation_without_replaying_it(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField')))
        with patch('native_auth.time.sleep', side_effect=lambda _: self.dialog.children.pop()) as sleep:
            self.assertEqual(self.prompt(USER, wait_for_verification=True)['kind'], 'device_verification')
            sleep.assert_not_called()
            result = self.prompt(wait_for_verification=True)
            self.assertEqual((result.get('state'), result.get('step')), ('account_required', 'confirm'))
            sleep.assert_called_once()
        self.assertEqual((self.button.presses, self.cancel.presses, self.activations), (0, 0, []))

    def test_wait_does_not_block_a_tab_on_a_shared_chrome_signal(self):
        self.system_prompt()
        with patch('native_auth.time.sleep', side_effect=AssertionError('Unrelated wait')):
            result = self.prompt(wait_for_verification=True)
            self.assertEqual(result['state'], 'account_required')
            self.assertEqual(result['chrome_prompt']['scope'], 'chrome')
            with patch.object(self.session.wire, 'call', side_effect=TimeoutError):
                self.assertEqual(self.prompt(wait_for_verification=True)['scope'], 'chrome')
        self.assertEqual((self.cancel.presses, self.button.presses), (0, 0))

    def test_wait_reports_a_still_visible_prompt_when_the_polling_budget_expires(self):
        self.system_prompt()
        with patch('native_auth.time') as clock:
            clock.monotonic.side_effect = lambda: 20 * clock.sleep.call_count
            result = self.prompt(target=None, wait_for_verification=True)
            self.assertEqual(result, dict(success=True, scope='chrome',
                                          state='visible', kind='device_verification'))
            clock.sleep.assert_called_once()
        self.assertEqual(self.cancel.presses, 0)

    def timed_tab_wait(self, cost):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField')))
        self.ui.ax = SimpleNamespace(AXUIElementSetMessagingTimeout=lambda node, timeout: 0)
        roots = self.ui.roots
        now = 0

        def sleep(seconds):
            nonlocal now
            now += round(seconds * 1000)

        def inspect(pid):
            nonlocal now
            if pid == 31:
                now += cost(now)
                AX.limit(self.ui, object())
            return roots(pid)

        clock = SimpleNamespace(monotonic=lambda: now / 1000, sleep=sleep)
        with patch.object(self.ui, 'roots', side_effect=inspect), patch('consent.time', clock), \
                patch('native_auth.time', clock), patch('native_auth._keychain_secret') as read:
            result = self.prompt(wait_for_verification=True)
            read.assert_not_called()
        self.assertEqual((self.ui.typed, self.button.presses, self.cancel.presses, self.activations), ([], 0, 0, []))
        return result, now

    def test_wait_reserves_time_for_another_85ms_accessibility_read(self):
        result, elapsed = self.timed_tab_wait(lambda _: 85)
        self.assertEqual(result, dict(success=True, kind='device_verification',
                                      scope='tab', state='user_action_required'))
        self.assertGreater(elapsed, 9000)
        self.assertLessEqual(elapsed, 10000)

    def test_wait_expiry_during_unexpectedly_slow_read_requires_a_page_recheck(self):
        result, _ = self.timed_tab_wait(lambda start: 200 if start > 9800 else 80)
        self.assertFalse(result['success'])
        self.assertNotIn('state', result)
        self.assertIn('expired', result['error'])
        self.assertIn('original page', result['error'])

    def test_wait_preserves_a_shorter_accessibility_failure(self):
        result, elapsed = self.timed_tab_wait(lambda _: 5001)
        self.assertFalse(result['success'])
        self.assertIn('consent_deadline', result['error'])
        self.assertLess(elapsed, 10000)

    def test_wait_never_begins_a_read_after_the_ten_second_budget(self):
        self.system_prompt()
        starts = []
        roots = self.ui.roots
        with patch('native_auth.time') as clock:
            # Each inspection costs 100 ms, so the next half-second tick after
            # the 9.6 s observation would land at 10.2 s.
            clock.monotonic.side_effect = lambda: len(starts) * 0.1 + clock.sleep.call_count * 0.5

            def observe(pid):
                starts.append(clock.monotonic())
                return roots(pid)

            self.ui.roots = observe
            result = self.prompt(target=None, wait_for_verification=True)
        self.assertEqual(result, dict(success=True, scope='chrome', state='visible', kind='device_verification'))
        self.assertAlmostEqual(starts[-1], 9.6)
        self.assertEqual(clock.sleep.call_count, len(starts) - 1)  # No sleep if another poll cannot fit.
        self.assertEqual(self.cancel.presses, 0)

    def test_wait_discards_the_last_status_when_the_tab_is_lost_at_the_deadline(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField')))
        self.session.owned.add('other')
        with patch('native_auth.time') as clock, patch.object(self.session.wire, 'call', wraps=self.cdp) as cdp:
            clock.monotonic.side_effect = lambda: 10 * clock.sleep.call_count
            clock.sleep.side_effect = lambda _: self.session.owned.remove('page')
            result = self.prompt(wait_for_verification=True)
        self.assertFalse(result['success'])
        self.assertNotIn('state', result)
        self.assertEqual(cdp.call_count, 2)  # Only the initial document and window lookup.
        self.assertEqual((self.button.presses, self.cancel.presses, self.activations), (0, 0, []))

    def test_wait_limits_each_cdp_read_and_stops_before_the_next_lookup(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField')))
        late_calls = []
        with patch('native_auth.time') as clock:
            clock.monotonic.return_value = 0
            clock.sleep.side_effect = lambda _: setattr(clock.monotonic, 'return_value', 9.75)

            def slow_inventory(method, params=None, **kwargs):
                if clock.sleep.called:
                    late_calls.append((method, kwargs['timeout']))
                    clock.monotonic.return_value = 10
                return self.cdp(method, params, **kwargs)

            self.session.wire.call = slow_inventory
            result = self.prompt(wait_for_verification=True)
        self.assertEqual(late_calls, [('Target.getTargets', 0.25)])
        self.assertNotEqual(result.get('state'), 'no_prompt')
        self.assertEqual((self.button.presses, self.cancel.presses, self.activations), (0, 0, []))

    def test_wait_caps_both_accessibility_scopes_at_the_original_deadline(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField')))
        self.system_prompt()
        roots = self.ui.roots
        deadlines = []

        def observe(pid):
            deadlines.append((pid, self.ui.deadline))
            return roots(pid)

        with patch.object(self.ui, 'roots', side_effect=observe), patch('native_auth.time') as clock:
            clock.monotonic.side_effect = lambda: (0, 9.75, 10)[clock.sleep.call_count]
            result = self.prompt(wait_for_verification=True)
        self.assertEqual(deadlines, [(31, 5), (89, 2), (31, 10), (89, 10)])
        self.assertEqual(result['scope'], 'tab')
        self.assertEqual(result['chrome_prompt']['scope'], 'chrome')
        self.assertEqual((self.button.presses, self.cancel.presses, self.activations), (0, 0, []))

    def test_wait_rejects_a_clear_result_that_arrives_after_the_deadline(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField')))
        system = self.system_prompt()
        roots = self.ui.roots
        for target, dialog in ((None, system), ('page', self.window)):
            with self.subTest(target=target), patch('native_auth.time') as clock:
                clock.monotonic.return_value = 0
                clock.sleep.side_effect = lambda _: setattr(clock.monotonic, 'return_value', 9.75)

                def late_read(pid):
                    if clock.sleep.called:
                        clock.monotonic.return_value = 10.01
                        dialog.children.clear()
                    return roots(pid)

                self.ui.roots = late_read
                result = self.prompt(target=target, wait_for_verification=True)
                self.assertFalse(result['success'])
                self.assertNotIn('state', result)
                self.assertIn('expired', result['error'])
        self.assertEqual((self.button.presses, self.cancel.presses, self.activations), (0, 0, []))

    def test_wait_discards_a_tab_result_if_ownership_changes_during_the_last_read(self):
        self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{USER}”?')
        self.dialog.children.append(Node('AXSheet', Node('AXSecureTextField')))

        def read(_):
            if not self.window.children:
                self.session.owned.clear()
            return False

        with patch('native_auth.time.sleep', side_effect=lambda _: self.window.children.clear()), \
                patch('native_auth._chrome_verification', side_effect=read):
            self.assertFalse(self.prompt(wait_for_verification=True)['success'])
        self.assertEqual((self.cancel.presses, self.button.presses), (0, 0))

    def test_wait_respects_hermes_stop_before_reading_again(self):
        def stop(_):
            self.provider.stopped(session_key='route')

        with patch.object(self.provider, 'close_session', return_value=True) as close, \
                patch('native_auth._chrome_dialog', side_effect=[{'request': None}, False]) as read, \
                patch('native_auth.time.sleep', side_effect=stop):
            result = self.prompt(target=None, wait_for_verification=True)
            self.assertFalse(result['success'])
            close.assert_called_once_with('id')
            read.assert_called_once()

    def test_wait_does_not_report_clear_on_an_unreadable_system_dialog(self):
        with patch('native_auth._chrome_dialog', side_effect=[{'request': None}, None]), \
                patch('native_auth.time.sleep'):
            self.assertFalse(self.prompt(target=None, wait_for_verification=True)['success'])

    def test_device_only_inspection_cannot_act_or_use_another_session(self):
        self.system_prompt()
        for args in (dict(account=USER), dict(choice='stale'), dict(focus=True), dict(task='peer')):
            self.assertFalse(self.prompt(target=None, **args)['success'])
        self.choice.device = 'other'
        self.assertFalse(self.prompt(target=None)['success'])
        self.choice.device = 'local'
        self.session.owned.clear()
        self.assertFalse(self.prompt(target=None)['success'])
        self.assertEqual((self.activations, self.button.presses, self.cancel.presses), ([], 0, 0))

    def test_device_only_inspection_discards_signal_when_task_ends_during_read(self):
        self.system_prompt()
        roots = self.ui.roots
        def ended(pid):
            self.session.owned.clear()
            return roots(pid)
        self.ui.roots = ended
        self.assertFalse(self.prompt(target=None)['success'])

    def test_unavailable_system_observation_does_not_turn_a_press_into_a_failure(self):
        with patch('psutil.process_iter', side_effect=PermissionError('process list unavailable')):
            result = self.prompt(USER)
            self.assertEqual(result.get('state'), 'choice_pressed')
            self.assertEqual(self.button.presses, 1)
            self.assertNotIn('chrome_prompt', result)
            self.assertFalse(self.prompt(target=None)['success'])
            with patch.object(self.session.wire, 'call', side_effect=TimeoutError('CDP timeout')):
                self.assertEqual(self.prompt().get('error'), 'CDP timeout')

    def test_inaccessible_system_window_is_not_reported_as_absent(self):
        self.system_prompt()
        with patch.object(self.ui, 'roots', side_effect=ConsentError('consent_ax_read:-25204')):
            self.assertFalse(self.prompt(target=None)['success'])
        self.assertEqual(self.cancel.presses, 0)

    def block_chrome_ax(self):
        roots = self.ui.roots

        def read(pid):
            if pid == 31:
                raise ConsentError('consent_ax_read:-25204')
            return roots(pid)

        self.ui.roots = read

    def test_chrome_accessibility_can_block_while_cdp_still_responds(self):
        self.system_prompt()
        self.block_chrome_ax()
        self.assertEqual(self.prompt().get('kind'), 'device_verification')
        self.assertEqual(self.cancel.presses, 0)

    def test_a_chrome_ax_error_without_verification_keeps_its_diagnostic(self):
        self.system_prompt('Other App')
        self.block_chrome_ax()
        self.assertEqual(self.prompt().get('error'), 'consent_ax_read:-25204')

    def test_a_mention_of_chrome_is_not_a_request_from_chrome(self):
        label = self.system_prompt().children[0]
        self.block_chrome_ax()
        for text in ('Aplikasi lain meminta akses ke data Google Chrome.',
                     'Aplikasi lain sedang mencoba menampilkan sandi Google Chrome.',
                     'Google Chrome Helper sedang mencoba menampilkan sandi',
                     'Another App wants to use “Google Chrome” in your keychain.',
                     'Google Chrome Helper meminta verifikasi.',
                     'Google Chrome is the item requested by Another App.'):
            label.attrs['AXValue'] = text
            with self.subTest(text=text, failure='ax'):
                self.assertEqual(self.prompt().get('error'), 'consent_ax_read:-25204')
            with self.subTest(text=text, failure='cdp'), patch.object(
                    self.session.wire, 'call', side_effect=TimeoutError('CDP timeout')):
                self.assertEqual(self.prompt().get('error'), 'CDP timeout')
        self.assertEqual(self.cancel.presses, 0)

    def test_indonesian_chrome_password_prompt_is_visible_until_dismissed(self):
        system = self.system_prompt()
        system.children[0].attrs['AXValue'] = 'Google Chrome sedang mencoba menampilkan sandi'
        self.assertEqual(self.prompt(target=None), dict(success=True, scope='chrome',
                         state='visible', kind='device_verification', request='password_display'))
        with patch.object(self.session.wire, 'call', side_effect=TimeoutError):
            self.assertEqual(self.prompt(), dict(success=True, scope='chrome',
                             state='user_action_required', kind='device_verification', request='password_display'))
        with patch('native_auth.time.sleep', side_effect=lambda _: system.children.clear()):
            self.assertEqual(self.prompt(target=None, wait_for_verification=True)['state'], 'no_prompt')
        self.assertEqual(self.ui.typed, [])
        self.assertEqual(self.cancel.presses, 0)

    def test_chrome_as_requester_in_localized_system_prompts(self):
        label = self.system_prompt().children[0]
        self.block_chrome_ax()
        for text in ('Google Chrome mencoba menampilkan kata sandi.',
                     'Google Chrome is trying to show passwords.',
                     '“Google Chrome” ingin mengakses kunci.',
                     '“Google Chrome” wants to use a key.'):
            with self.subTest(text=text):
                label.attrs['AXValue'] = text
                self.assertEqual(self.prompt().get('kind'), 'device_verification')
        self.assertEqual(self.cancel.presses, 0)

    def test_timeout_without_a_chrome_secure_prompt_is_still_an_error(self):
        other = self.system_prompt('Other App')
        with patch.object(self.session.wire, 'call', side_effect=TimeoutError):
            for windows in ([other], [Node('AXWindow', Node('AXStaticText', title='Google Chrome')),
                                      other], []):
                self.ui.roots = lambda pid: windows
                result = self.prompt()
                self.assertFalse(result['success'])
                self.assertTrue(result['error'])

    def test_verification_cannot_outlive_target_ownership(self):
        self.system_prompt()

        def ended(*args, **kwargs):
            self.session.owned.clear()
            raise TimeoutError

        self.session.wire.call = ended
        self.assertFalse(self.prompt()['success'])

    def test_keep_the_exact_login_tab_while_chrome_cannot_list_pages(self):
        self.session.owned.add('login')

        def keep(target):
            return self.provider.profiles(dict(action='keep_window', session='work', target=target),
                                          task_id='task', session_id='conversation', session_key='route')

        def blocked():
            raise TimeoutError

        self.session.owned_window = blocked
        self.assertFalse(keep('manual')['success'])
        self.assertIsNone(self.choice.kept_title)
        kept = keep('login')
        self.assertEqual(kept.get('state'), 'kept', kept)
        self.assertEqual(self.session.kept_target, 'login')
        self.assertEqual(kept.get('target'), 'login')
        self.session.owned_window = lambda: ('page', 'Unrelated tab')
        ordinary = keep(None)
        self.assertEqual(ordinary['title'], 'Unrelated tab')
        self.assertNotIn('target', ordinary)
        self.session.kept_window_exists = lambda: True
        windows = self.provider.window_control('list_windows', None, 'task', 'conversation', session_key='route')
        self.assertNotIn('target', windows['windows'][0])

    def test_kept_login_target_remains_identifiable_when_the_window_survives_it(self):
        self.session.owned.add('popup')
        self.provider.window_control('keep_window', 'work', 'task', 'conversation',
                                     session_key='route', target='page')
        self.choice.parked = True
        self.session.kept_window_exists = lambda: True

        def windows(route):
            return self.provider.window_control('list_windows', None, 'next', 'conversation',
                                                session_key=route)['windows']

        self.assertEqual(windows('peer'), [])
        self.assertEqual(windows('route')[0].get('target'), 'page')
        # The relay can keep the surviving popup as the task's new connection anchor.
        self.session.owned.remove('page')
        self.session.kept_target = 'popup'
        self.assertEqual(windows('route')[0].get('target'), 'page')

    def test_independent_inventory_across_routes_does_not_transfer_the_writer(self):
        from unittest.mock import Mock

        self.provider.windows = Mock()
        self.provider.windows.inventory.return_value = []
        self.session.kept_window_exists = lambda: True
        self.choice.kept_title = 'Work'
        owner = self.choice.owner
        with patch.object(self.provider, 'default_device', return_value='local'):
            rows = self.provider.window_control('list_windows', None, 'peer', 'other',
                                                session_key='second')['windows']
        self.assertEqual([(row['session'], row['state']) for row in rows], [(self.name, 'active')])
        self.assertEqual(self.choice.owner, owner)
        self.assertEqual(self.provider.owners[self.name], owner)
        with self.assertRaises(ValueError):
            self.provider.window_control('keep_window', self.name, 'peer', 'other', session_key='second')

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
