import secrets
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.receipt import Creation, receive_new
from original_engine.task import Identity
from original_engine.vault import Vault


class Issuer:
    def __init__(self, mode='normal'):
        self.mode = mode
        self.calls = 0
        self.marker = secrets.token_urlsafe(22)

    def authorized(self, order, identity):
        return order.owner == identity.conversation

    def state(self, order):
        return 'verified' if self.calls and self.mode != 'crash' else 'ready'

    def create_once(self, order, deliver):
        self.calls += 1
        self.late = deliver
        if self.mode == 'crash':
            raise RuntimeError(self.marker)
        if self.mode == 'no_result':
            return
        deliver(order.event, self.marker, masked=self.mode == 'masked')
        assert not deliver(order.event, self.marker)


class Store:
    def __init__(self, *results):
        self.results = list(results)
        self.count = 0
        self.item = None

    def perform(self, action, ref, *, value=None, consume=None):
        if action == 'add':
            self.count += 1
            if self.results:
                return self.results.pop(0)
            if self.item:
                return 'label_exists'
            self.item = (ref, value)
            return 'saved'
        if action == 'apply':
            assert self.item[0] == ref
            return 'used' if consume(self.item[1]) else 'unconfirmed'
        raise AssertionError('unexpected operation')


class Receipts(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.identity = Identity(self.root, 'owner', 'task', 'local', 'test')
        self.order = Creation(
            'owner', 'https://example.com', 'account', 'project', 'new request', 'service', 'Key'
        )

    def issue(self, issuer, store, order=None, active=lambda: True):
        result = receive_new(
            self.identity,
            'tab',
            'doc',
            order or self.order,
            issuer,
            active=active,
            vault=Vault(self.root, store),
        )
        self.assertNotIn(issuer.marker, str(result))
        for f in self.root.rglob('*'):
            if f.is_file():
                self.assertNotIn(issuer.marker.encode(), f.read_bytes())
        return result

    def test_no_new_issuance_without_bound_workspace_storage(self):
        issuer = Issuer()
        with patch('original_engine.vault.Keychain', side_effect=OSError('unavailable')):
            for vault in (Vault(self.root), Vault(self.root / 'other', Store())):
                result = receive_new(
                    self.identity, 'tab', 'doc', self.order, issuer, active=lambda: True, vault=vault
                )
                self.assertEqual((result['creation'], result['storage']), ('not_attempted', 'unavailable'))
        self.assertEqual(issuer.calls, 0)

    def test_reconciliation_when_storage_offline_keeps_creation_result(self):
        issuer = Issuer()
        self.assertTrue(self.issue(issuer, Store())['success'])
        with patch('original_engine.vault.Keychain', side_effect=OSError('unavailable')):
            result = receive_new(self.identity, 'tab', 'doc', self.order, issuer, active=lambda: True)
        self.assertEqual((result['creation'], result['storage']), ('verified', 'verified'))
        self.assertEqual(issuer.calls, 1)

    def test_retry_add_only_never_create_twice(self):
        issuer = Issuer()
        store = Store('locked')
        for _ in range(2):
            result = self.issue(issuer, store)
            self.assertTrue(result['success'])
        self.assertEqual((issuer.calls, store.count), (1, 2))
        self.assertFalse(issuer.late(self.order.event, issuer.marker))
        self.assertFalse(self.issue(issuer, store, replace(self.order, label='new'))['success'])

    def test_storage_failed_does_not_rotate(self):
        issuer = Issuer()
        store = Store('locked', 'locked')
        for _ in range(2):
            result = self.issue(issuer, store)
            self.assertEqual((result['creation'], result['storage']), ('verified', 'locked'))
        self.assertEqual((issuer.calls, store.count), (1, 2))

    def test_lost_site_evidence_never_reports_fresh_success_or_creates_again(self):
        issuer, store = Issuer(), Store()
        self.assertTrue(self.issue(issuer, store)['success'])
        issuer.state = lambda order: 'ready'
        result = self.issue(issuer, store)
        self.assertFalse(result['success'])
        self.assertEqual(result['creation'], 'held')
        self.assertEqual((issuer.calls, store.count), (1, 1))

    def test_target_disappears_during_final_site_proof(self):
        issuer, store = Issuer(), Store()
        active = True

        def state(order):
            nonlocal active
            if issuer.calls:
                active = False
                return 'verified'
            return 'ready'

        issuer.state = state
        result = self.issue(issuer, store, active=lambda: active)
        self.assertFalse(result['success'])
        self.assertEqual((issuer.calls, store.count), (1, 1))

    def test_collision_never_overwrites(self):
        issuer = Issuer()
        store = Store('label_exists')
        self.assertEqual(self.issue(issuer, store)['storage'], 'label_exists')
        self.assertEqual(store.count, 1)

    def test_masked_never_saved(self):
        store = Store()
        self.assertEqual(self.issue(Issuer('masked'), store)['storage'], 'not_available')
        self.assertEqual(store.count, 0)

    def test_cancel_before_issue(self):
        issuer = Issuer()
        self.assertFalse(self.issue(issuer, Mock(), active=lambda: False)['success'])
        self.assertEqual(issuer.calls, 0)

    def test_uncertain_result_prevents_second_creation(self):
        issuer = Issuer('crash')
        store = Store()
        self.assertEqual(self.issue(issuer, store)['creation'], 'unconfirmed')
        self.assertEqual(self.issue(issuer, store)['creation'], 'held')
        second = replace(self.order, event='another')
        self.assertEqual(self.issue(issuer, store, second)['creation'], 'held')
        self.assertEqual((issuer.calls, store.count), (1, 0))
