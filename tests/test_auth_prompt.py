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

    nodes = AX.nodes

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
        self.activations = []
        self.session = SimpleNamespace(
            lock=threading.RLock(), closed=False, ready=True, disconnected=False, desktop=None,
            owned={'page'}, identity={'pid': 31, 'started': 2}, context='profile',
            wire=SimpleNamespace(call=self.cdp), cache_key='bu-named-' + self.name)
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

    def prompt(self, account=None, task='task', target='page', manager=None, choice=None, focus=False):
        args = {'action':'auth_prompt', 'session':'work', 'target':target}
        if focus:
            args['focus'] = True
        if choice is not None:
            args['choice'] = choice
        if account is not None:
            args['account'] = account
        if manager is not None:
            args['password_manager'] = manager
        return self.provider.profiles(args, task_id=task, session_id='conversation', session_key='route')

    def test_observe_passkey_without_selecting_or_exposing_an_account(self):
        result = self.prompt()
        self.assertEqual(result.get('kind'), 'passkey', result)
        self.assertNotIn(USER, json.dumps(result))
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
        self.assertNotIn(USER, json.dumps(result))
        self.assertEqual(len(result['choices']), 39)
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

    def test_inspect_multiple_suggestions_requests_account_without_disclosing_them(self):
        option = Node('AXStaticText', title=USER + ' Kunci sandi • Apple Passwords')
        other = Node('AXStaticText', title='other-' + USER + ' Kunci sandi • Apple Passwords')
        self.window.children = [Node('AXList', option, other)]
        result = self.prompt()
        self.assertEqual(result.get('state'), 'account_required')
        self.assertNotIn(USER, json.dumps(result))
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
        self.assertNotIn(USER, json.dumps(options))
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

    def test_labeled_username_and_masked_password_are_selectable_without_input_values(self):
        name = Node('AXButton', title='sample-name\nApple Passwords')
        password = Node('AXStaticText', title='other-user, ••••••••')
        footer = Node('AXStaticText', title='Manage passwords…')
        self.window.children = [Node('AXList', name, password, footer)]
        options = self.prompt()['choices']
        self.assertEqual(len(options), 2)
        self.assertEqual(options[0]['password_manager'], 'apple_passwords')
        self.assertIsNone(options[1].get('password_manager'))
        for text in ['sample-name', 'other-user', '••••']:
            self.assertNotIn(text, json.dumps(options))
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

    def test_match_a_selected_passkey_across_prompts_with_identical_masked_hints(self):
        other = 'dino@example.org'
        rows = [Node('AXStaticText', title=name + ' Passkey • Apple Passwords')
                for name in (other, USER)]
        self.window.children = [Node('AXList', *rows)]
        first, last = self.prompt()['choices']
        self.assertEqual(first['hint'], last['hint'])
        self.assertNotEqual(first.get('account_ref'), last.get('account_ref'))
        pressed = self.prompt(choice=last['choice'])
        self.assertEqual(pressed['state'], 'choice_pressed')
        self.assertEqual(pressed['account_ref'], last['account_ref'])
        self.assertEqual([row.presses for row in rows], [0, 1])

        for name in (other, USER):
            self.passkey_sheet(f'Masuk ke “example.org” dengan kunci sandi Anda untuk “{name}”?')
            confirm, = self.prompt()['choices']
            self.assertEqual(confirm['hint'], last['hint'])
            self.assertNotEqual(confirm['choice'], last['choice'])
            self.assertNotIn(name, json.dumps([first, last, pressed, confirm]))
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
        self.assertNotIn(USER, json.dumps(inspected))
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
