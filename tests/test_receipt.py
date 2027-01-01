import secrets
import sys
import tempfile
import unittest
from contextlib import nullcontext
from threading import RLock
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.receipt import Creation, provision, receive_new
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
        if action in ('delete', 'update'):
            if not self.item or self.item[0] != ref:
                return 'not_found'
            self.item = None if action == 'delete' else (ref, value)
            return 'deleted' if action == 'delete' else 'updated'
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
        self.assertFalse(result['success'])
        self.assertEqual(result['current_storage'], 'unavailable')

    def test_deletion_then_label_reuse_never_revalidates_the_old_delivery(self):
        issuer, store = Issuer(), Store()
        self.assertTrue(self.issue(issuer, store)['success'])
        vault = Vault(self.root, store)
        ref = store.item[0]
        self.assertEqual(vault.remove(ref), 'deleted')
        self.assertEqual(vault.save(ref, secrets.token_urlsafe(19)), 'saved')
        result = self.issue(issuer, store)
        self.assertFalse(result['success'])
        self.assertEqual((result['creation'], result['storage']), ('verified', 'verified'))
        self.assertEqual(result['current_storage'], 'binding_changed')
        self.assertEqual((issuer.calls, store.count), (1, 2))

    def test_update_invalidates_just_that_delivery_not_a_new_request(self):
        issuer, store = Issuer(), Store()
        self.issue(issuer, store)
        vault = Vault(self.root, store)
        ref = store.item[0]
        self.assertEqual(vault.save(ref, secrets.token_urlsafe(19), replace=True), 'updated')
        self.assertFalse(self.issue(issuer, store)['success'])
        self.assertEqual(vault.remove(ref), 'deleted')
        other = Issuer()
        order = replace(self.order, event='new authorized request')
        self.assertTrue(self.issue(other, store, order)['success'])
        self.assertFalse(self.issue(issuer, store)['success'])
        self.assertTrue(self.issue(other, store, order)['success'])
        self.assertEqual((issuer.calls, other.calls, store.count), (1, 1, 2))

    def test_refused_edit_does_not_forge_or_invalidate_evidence(self):
        issuer, store = Issuer(), Store()
        result = self.issue(issuer, store)
        self.assertEqual(result['current_storage'], 'verified_at_delivery')
        ref = store.item[0]
        backend = Mock()
        backend.perform.return_value = 'locked'
        self.assertEqual(Vault(self.root, backend).remove(ref), 'locked')
        result = self.issue(issuer, backend)
        self.assertTrue(result['success'])
        self.assertEqual(result['current_storage'], 'not_rechecked')
        backend.perform.assert_called_once_with('delete', ref)

    def test_edit_during_delivery_cannot_confirm_stale_item(self):
        issuer = Issuer()
        root = self.root

        class EditingStore(Store):
            def perform(self, action, ref, **kwargs):
                result = super().perform(action, ref, **kwargs)
                if action == 'apply':
                    Vault(root, self).remove(ref)
                return result

        def create(order, deliver):
            issuer.calls += 1
            issuer.accepted = deliver(order.event, issuer.marker)

        issuer.create_once = create
        store = EditingStore()
        result = self.issue(issuer, store)
        self.assertFalse(issuer.accepted)
        self.assertFalse(result['success'])
        self.assertEqual(result['current_storage'], 'binding_changed')
        self.assertEqual((issuer.calls, store.count), (1, 1))

    def test_interrupted_edit_never_claims_current_availability(self):
        issuer, store = Issuer(), Store()
        self.issue(issuer, store)
        backend = Mock()
        backend.perform.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            Vault(self.root, backend).remove(store.item[0])
        result = self.issue(issuer, store)
        self.assertFalse(result['success'])
        self.assertEqual(result['current_storage'], 'change_uncertain')
        self.assertEqual((issuer.calls, store.count), (1, 1))

    def test_overlapping_cancel_cannot_clear_another_mutation(self):
        issuer, store = Issuer(), Store()
        self.issue(issuer, store)
        backend = Mock()
        intermediate = []

        def cancelled(action, ref):
            intermediate.append(self.issue(issuer, store))
            intermediate.append(Vault(self.root, store).remove(ref))
            return 'cancelled'

        backend.perform.side_effect = cancelled
        self.assertEqual(Vault(self.root, backend).remove(store.item[0]), 'cancelled')
        self.assertEqual(intermediate[0]['current_storage'], 'change_uncertain')
        self.assertFalse(intermediate[0]['success'])
        self.assertEqual(intermediate[1], 'deleted')
        self.assertFalse(self.issue(issuer, store)['success'])
        self.assertEqual((issuer.calls, store.count), (1, 1))

    def test_other_bound_label_unchanged_and_no_secrets_in_ledger(self):
        issuer, store = Issuer(), Store()
        self.issue(issuer, store)
        other = Issuer()
        other_store = Store()
        different = replace(self.order, label='Other', event='another')
        self.assertTrue(self.issue(other, other_store, different)['success'])
        marker = secrets.token_urlsafe(20)
        self.assertEqual(Vault(self.root, store).save(store.item[0], marker, replace=True), 'updated')
        self.assertTrue(self.issue(other, other_store, different)['success'])
        self.assertFalse(self.issue(issuer, store)['success'])
        for path in self.root.rglob('*'):
            if path.is_file():
                self.assertNotIn(marker.encode(), path.read_bytes())

    def test_reject_delivery_on_another_thread_before_vault_access(self):
        issuer, store = Issuer(), Store()

        def create(order, deliver):
            issuer.calls += 1
            with ThreadPoolExecutor(1) as pool:
                issuer.accepted = pool.submit(deliver, order.event, issuer.marker).result(2)

        issuer.create_once = create
        result = self.issue(issuer, store)
        self.assertEqual(store.count, 0)
        self.assertFalse(issuer.accepted)
        self.assertFalse(result['success'])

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

    def test_unflagged_truncated_value_is_not_a_delivery(self):
        for i, mask in enumerate(('...', '…', '***', '•••', '●●●')):
            issuer, store = Issuer(), Store()
            issuer.marker = 'prefix' + mask + 'suffix'
            order = replace(self.order, event=str(i))
            self.assertEqual(self.issue(issuer, store, order)['storage'], 'not_available')
            self.assertEqual((issuer.calls, store.count), (1, 0))

    def test_view_without_storage_or_reissue(self):
        issuer = Issuer()
        displayed = []

        def view(value):
            displayed.append(value == issuer.marker)
            return True

        def run():
            return receive_new(self.identity, 'tab', 'doc', self.order, issuer, active=lambda: True, display=view)

        with patch('original_engine.receipt.Vault', side_effect=AssertionError('no storage')):
            result = run()
            self.assertEqual((result['creation'], result['display'], result['storage']),
                             ('verified', 'viewed', 'not_requested'))
            self.assertNotIn(issuer.marker, str(result))
            self.assertEqual(run()['display'], 'previously_viewed')
        self.assertEqual(issuer.calls, 1)
        self.assertEqual(displayed, [True])

    def test_delayed_private_view_rechecks_document_before_display(self):
        from original_engine.channels import Channels

        channels = Channels(lambda: None, None, workspace=self.root)
        self.addCleanup(channels.close)
        ctx = dict(platform='desktop', actor='', chat_id='', chat_type='')
        owner, _ = channels.principal(**ctx)
        task = Mock(identity=replace(self.identity, conversation=owner), _state=RLock(), pending=None,
                    phase='active', _phase='active', pause_epoch=0, _private_binding=None)
        task.engine.target = 'tab'
        relay = Mock(lock=RLock(), private_phase=True)
        for changed in (False, True):
            order = replace(self.order, owner=owner, event=str(changed))
            issuer = Issuer()
            seen = []
            metadata = []

            def render(value):
                seen.append(value == issuer.marker)
                return True

            def open_view(request):
                metadata.append((request.describe(), request.summary()))
                if changed:
                    status.return_value = ('verified', ('new-doc',))
                result = request.reveal(owner, render)
                return request.receive(owner, 'done') if result == 'showing' else result

            def show(reveal):
                return channels.show_result(order, reveal, task, 'route', ctx)

            with (
                patch('original_engine.private_session.private_page', return_value=nullcontext((relay, 's', 'tab'))),
                patch('original_engine.continuity.page_status', return_value=('verified', ('doc',))) as status,
                patch('original_engine.channels.desktop', side_effect=open_view) as presenter,
            ):
                result = provision(task, order, issuer, display=show, from_tool=True)
            presenter.assert_called_once()
            details, summary = metadata[0]
            self.assertEqual((details['profile'], details['project'], details['account_hint']),
                             ('test', order.project, 'a•••t'))
            self.assertNotIn(issuer.marker, str(details) + summary)
            self.assertEqual(seen, [] if changed else [True])
            self.assertEqual(result['display'], 'unconfirmed' if changed else 'viewed')
            self.assertEqual((issuer.calls, result['storage'], task.pending), (1, 'not_requested', None))
            self.assertNotIn(issuer.marker, str(result))

    def test_site_result_saved_to_write_only_item_never_requests_its_contents(self):
        from original_engine.exchange import Stores

        stores = Stores(self.root)
        issuer, backend, item = Issuer(), Store(), Store()
        backend.capabilities = {'save', 'view'}
        item.capabilities = {'save'}
        item.perform = Mock(wraps=item.perform)
        backend.for_item = Mock(return_value=item)
        stores.register('choice', backend)
        vault, ref = stores.resolve('choice', self.order.kind, self.order.label, operation='save')
        for _ in range(2):
            result = receive_new(self.identity, 'tab', 'doc', self.order, issuer, active=lambda: True,
                                 vault=vault, item=ref)
            self.assertEqual((result['creation'], result['storage']), ('verified', 'saved_unverified'))
            self.assertEqual(result['current_storage'], 'unverified')
            self.assertNotIn(issuer.marker, str(result))
        self.assertEqual(issuer.calls, 1)
        self.assertEqual([c.args[0] for c in item.perform.call_args_list], ['add'])

    def test_missing_configuration_keeps_the_verified_creation_on_recheck(self):
        issuer = Issuer()
        store = Store('provider_configuration_required')
        for _ in range(2):
            result = self.issue(issuer, store)
            self.assertEqual((result['creation'], result['storage']), ('verified', 'provider_configuration_required'))
        self.assertEqual((issuer.calls, store.count), (1, 1))

    def test_selected_provider_is_not_retried_after_refusal(self):
        issuer = Issuer()
        store = Store('locked')
        vault = Vault(self.root, store)
        ref = vault.item(self.order.kind, self.order.label, provider='choice')
        for _ in range(2):
            result = receive_new(self.identity, 'tab', 'doc', self.order, issuer, active=lambda: True,
                                 vault=vault, item=ref)
            self.assertEqual((result['creation'],result['storage']),('verified','locked'))
        self.assertEqual((issuer.calls, store.count), (1, 1))

    def test_invalid_label_is_rejected_before_calling_a_connector(self):
        with self.assertRaisesRegex(ValueError, 'invalid_receipt'):
            replace(self.order, label='x' * 101)

    def test_authorization_errors_or_intervening_pause_never_issue(self):
        task = Mock(identity=self.identity, _state=RLock(), phase='active', pause_epoch=0)
        task.engine.target = 'tab'
        for mode in ('error', 'auth_pause', 'probe_pause', 'delivery_pause'):
            issuer, store = Issuer(), Store()

            def authorized(*_):
                if mode == 'error':
                    raise RuntimeError(issuer.marker)
                if mode == 'auth_pause':
                    task.pause_epoch += 1
                return True

            def state(*_):
                if mode == 'probe_pause':
                    task.pause_epoch += 1
                return 'verified' if issuer.calls else 'ready'

            def interrupted(order, deliver):
                issuer.calls += 1
                task.pause_epoch += 1
                self.assertFalse(deliver(order.event, issuer.marker))

            issuer.authorized = authorized
            issuer.state = state
            issuer.create_once = interrupted
            with (
                patch(
                    'original_engine.private_session.private_page',
                    return_value=nullcontext((Mock(), 'session', 'tab')),
                ),
                patch('original_engine.continuity.page_status', return_value=('verified', ('doc',))),
            ):
                result = provision(task, self.order, issuer, vault=Vault(self.root, store))
            self.assertNotIn(issuer.marker, str(result))
            self.assertFalse(result['success'])
            self.assertEqual((issuer.calls, store.count), (int(mode == 'delivery_pause'), 0))
            if mode in ('error', 'auth_pause'):
                self.assertEqual(result['creation'], 'not_authorized')

    def test_cancel_before_issue(self):
        issuer = Issuer()
        self.assertFalse(self.issue(issuer, Mock(), active=lambda: False)['success'])
        self.assertEqual(issuer.calls, 0)

    def test_document_changes_while_protecting_result(self):
        issuer, store = Issuer(), Store()
        current = {'doc'}
        result = receive_new(
            self.identity, 'tab', 'doc', self.order, issuer, active=lambda: 'doc' in current,
            vault=Vault(self.root, store), before_issue=current.clear,
        )
        self.assertFalse(result['success'])
        self.assertEqual((issuer.calls, store.count), (0, 0))

    def test_uncertain_result_prevents_second_creation(self):
        issuer = Issuer('crash')
        store = Store()
        self.assertEqual(self.issue(issuer, store)['creation'], 'unconfirmed')
        self.assertEqual(self.issue(issuer, store)['creation'], 'held')
        second = replace(self.order, event='another')
        self.assertEqual(self.issue(issuer, store, second)['creation'], 'held')
        self.assertEqual((issuer.calls, store.count), (1, 0))
