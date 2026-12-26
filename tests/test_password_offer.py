"""V42: explicit decisions, isolated Chrome ownership and the single-dispatch boundary."""

import os
import pty
import secrets
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from operator import eq
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine import password_offer as offer
from original_engine.harness import EngineError
from original_engine.private import Destination, Request, terminal
from original_engine.private_session import prompt
from original_engine.task import Identity, Task


class OwnerChoice(unittest.TestCase):
    def setUp(self):
        self.d = Destination('owner', 'task', 'Default', 'tab', 'doc', 'https://app.example', 'login', 'password')
        self.consume = Mock(return_value=True)
        self.marker = secrets.token_urlsafe(20)

    def request(self, choice):
        return Request(self.d, lambda: self.d, self.consume, account='Example', manager=choice)

    def test_manager_requires_account_and_has_no_implicit_local_storage(self):
        spec = dict(origin=self.d.origin, kind='password', purpose='login', field='Primary', manager='google_save')
        for change in ({}, {'account': 'a', 'label': 'Local'}, {'account': 'a', 'manager': 'other'},
                       {'account': 'a', 'purpose': 'document'}):
            with self.subTest(change=change), self.assertRaisesRegex(EngineError, 'invalid_storage_scope'):
                prompt(None, 'owner', dict(spec, **change), None)

    def test_owner_and_exact_operation_required(self):
        for choice, other in (('google_save', 'google_update'), ('google_update', 'google_save')):
            request = self.request(choice)
            self.assertFalse(request.describe()['save'])
            self.assertEqual(request.receive('other', choice, self.marker), 'not_authorized')
            for wrong in ('save', 'stored', 'prepare_update', other):
                self.assertEqual(request.receive('owner', wrong, self.marker), 'invalid_action')
            self.consume.assert_not_called()
            self.assertEqual(request.receive('owner', choice, self.marker), 'used')
            self.assertEqual(request.receive('owner', choice, self.marker), 'inactive')
            self.consume.assert_called_once_with(self.d, self.marker, True)
            self.consume.reset_mock()

    def test_choose_once_cancel_and_expiry_never_authorize_storage(self):
        for mode in ('cancel', 'expired', 'use'):
            req = self.request('google_update')
            if mode == 'expired':
                req.deadline = 0
            else:
                req.receive('owner', mode, self.marker)
            req.receive('owner', 'google_update', self.marker)
        self.consume.assert_called_once_with(self.d, self.marker, False)

    def test_cli_names_the_requested_operation(self):
        for manager in ('google_save', 'google_update'):
            req = self.request(manager)
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            self.addCleanup(os.close, slave)
            with ThreadPoolExecutor(1) as pool:
                job = pool.submit(terminal, req, fd=slave)
                try:
                    choices = os.read(master, 2048)
                    self.assertIn(b'Google Password Manager', choices)
                    self.assertIn(b'UPDATE' if manager == 'google_update' else b'use and save', choices)
                    os.write(master, b'2\n')
                    self.assertIn(b'empty cancels', os.read(master, 2048))
                    os.write(master, self.marker.encode() + b'\n')
                    self.assertEqual(job.result(3), 'used')
                    self.consume.assert_called_once_with(self.d, self.marker, True)
                    self.consume.reset_mock()
                finally:
                    req.receive('owner', 'cancel')


class OfferIdentity(unittest.TestCase):
    def setUp(self):
        self.ax = Mock()
        self.ax.cf.CFEqual.side_effect = eq
        self.ax.control_pid.return_value = 8
        self.ax.roots.return_value = ['root', 'bubble']
        self.roles = dict(root='AXWindow', bubble='AXWindow', alert='AXGroup', action='AXButton',
                          provider='AXLink', account='AXComboBox', password='AXComboBox',
                          name='AXTextField', page='AXWebArea')
        self.subroles = dict(root='AXStandardWindow', bubble='AXUnknown', alert='AXApplicationAlertDialog')
        self.labels = dict(alert='Save password?', action='Save', provider='Google Password Manager',
                           account='Username', password='Password')
        self.children = dict(root=['page', 'alert'], bubble=['alert'],
                             alert=['provider', 'action', 'account', 'password'], account=['name'])
        self.ax.children.side_effect = self.children.__getitem__
        self.enterContext(patch.object(offer, '_owned_root', return_value=('root', True)))

        def text(n, key):
            if key == 'AXValue':
                self.assertEqual(n, 'name')
                return 'Example'
            return {'AXRole': self.roles, 'AXSubrole': self.subroles, 'AXTitle': self.labels}[key].get(n, '')

        self.ax.text.side_effect = text

    def match(self, account='Example'):
        return offer._match(self.ax, 8, (), 'google_save', account)

    def test_exact_offer_never_descends_into_web_content_or_password(self):
        self.assertEqual(self.match(), ('root', 'bubble', 'alert', 'action'))
        self.assertIsNone(self.match('Other'))
        self.subroles['name'] = 'AXSecureTextField'
        self.assertIsNone(self.match())

    def test_different_manager_or_ambiguous_button(self):
        self.labels['provider'] = 'Another password manager'
        self.assertIsNone(self.match())
        self.labels['provider'] = 'Google Password Manager'
        self.children['alert'].append('action')
        self.assertIsNone(self.match())

    def test_geometry_is_not_ownership(self):
        self.children['bubble'] = ['other']
        self.assertIsNone(self.match())
        self.children['bubble'] = ['alert']
        self.children['root'] = ['page']
        self.assertIsNone(self.match())


class OfferPage(unittest.TestCase):
    def test_document_changes_during_visibility_probe(self):
        origin = 'https://app.example'
        frame = dict(id='tab', securityOrigin=origin, loaderId='first')
        for change in (dict(loaderId='next'), dict(id='other'), dict(securityOrigin='https://other.example')):
            with self.subTest(change=change):
                field = Mock(target='tab')
                field._call.side_effect = [
                    dict(frameTree=dict(frame=frame)),
                    dict(executionContextId=4),
                    dict(result=dict(value=True)),
                    dict(frameTree=dict(frame=dict(frame, **change))),
                ]
                with self.assertRaises(ValueError):
                    offer._page(field, origin)


class Dispatch(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(offer.sys, 'platform', 'darwin'))
        self.clock = 5
        self.request = SimpleNamespace(deadline=305, _clock=lambda: self.clock, manager='google_save',
                                       destination=SimpleNamespace(origin='https://app.example'))
        self.surface = SimpleNamespace(lock=threading.Lock(), check=Mock(return_value='native_dialog_pending'))
        self.relay = SimpleNamespace(private_phase=True, private_observer='sid', owned_pages={'tab'}, clients=[],
                                     dialog_sessions=set(), closed=False, disconnected=False, check_device=Mock(),
                                     desktop=None, identity={'pid': 8, 'started': 40})
        self.workspace = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.task = Task(Identity(self.workspace, 'test', 'a', 'local', 'Default'), sys.executable, self.relay)
        self.task.engine.surface = self.surface
        self.task.engine.target = 'tab'
        self.task.popup = lambda: False
        self.field = SimpleNamespace(relay=self.relay, target='tab', sid='sid')
        self.allowed = True
        self.ax = Mock()
        self.ax.cf.CFEqual.side_effect = eq
        self.nodes = ('root', 'bubble', 'dialog', 'save')
        self.enterContext(patch.object(offer, '_reader', return_value=self.ax))
        self.enterContext(patch.object(offer, '_same_process', return_value=True))
        self.enterContext(patch.object(offer, '_frame', return_value=(3, (0, 0, 800, 600))))
        self.page = self.enterContext(patch.object(offer, '_page', return_value='doc'))
        self.match = self.enterContext(patch.object(offer, '_match', return_value=self.nodes))
        self.press = self.enterContext(patch.object(offer, '_press', return_value=0))
        self.sleep = self.enterContext(patch.object(offer.time, 'sleep', side_effect=self.advance))

    def advance(self, delta):
        self.clock += delta

    def resolve(self):
        with self.task.writer(private=True):
            return offer.resolve(self.task, self.field, self.request, 'Example', lambda: self.allowed)

    def test_concurrent_native_writer_owns_the_workspace(self):
        peer = Task(Identity(self.workspace, 'peer', 'b', 'local', 'Default'), sys.executable, Mock())
        with peer.native_focus():
            self.resolve()
        self.press.assert_not_called()

    def test_focus_or_geometry_change(self):
        self.ax.attr.side_effect = [1, 1, 0, 0]
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.ax.attr.side_effect = None
        self.ax.geometry.side_effect = [10, 20, 10, 30]
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.press.assert_not_called()

    def test_late_offer_and_closed_bubble_are_not_a_receipt(self):
        self.surface.check.side_effect = [None, 'native_surface_unverified', 'native_dialog_pending', None]
        self.assertEqual(self.resolve(), 'google_save_unverified')
        self.press.assert_called_once_with(self.ax, 'save')

    def test_unconfirmed_ack_does_not_press_twice(self):
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.press.assert_called_once()

    def test_changed_document_or_replaced_button(self):
        self.page.side_effect = ['doc', 'new']
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.page.side_effect = None
        self.match.side_effect = [self.nodes, (*self.nodes[:-1], 'new-button')]
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.press.assert_not_called()

    def test_pause_or_stop_during_settle(self):
        self.sleep.side_effect = lambda _: setattr(self, 'allowed', False)
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.press.assert_not_called()

    def test_ownership_change_during_final_device_check(self):
        self.relay.check_device.side_effect = lambda: self.relay.owned_pages.clear()
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.press.assert_not_called()

    def test_navigation_during_device_check(self):
        self.relay.check_device.side_effect = lambda: setattr(self.page, 'return_value', 'other')
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.press.assert_not_called()

    def test_navigation_while_reading_settled_button(self):
        def match(*args):
            if self.match.call_count == 2:
                self.page.return_value = 'new'
            return self.nodes

        self.match.side_effect = match
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.press.assert_not_called()

    def test_account_change_during_device_check(self):
        self.relay.check_device.side_effect = lambda: setattr(self.match, 'return_value', None)
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.press.assert_not_called()

    def test_child_opened_during_device_check(self):
        self.relay.check_device.side_effect = lambda: setattr(self.task, 'popup', lambda: True)
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.press.assert_not_called()

    def test_expired_or_replaced_observer(self):
        self.request.deadline = 5.1
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.request.deadline = 20
        self.relay.private_observer = 'other'
        self.assertEqual(self.resolve(), 'offer_unconfirmed')
        self.press.assert_not_called()
