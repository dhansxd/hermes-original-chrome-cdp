import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.catalog import Catalog, scope
from original_engine.effects import effect
from original_engine.router import Router, Intent
from original_engine.task import Identity
from site_packages import PackageView, disable_site, install_site, remove_site, site_manifests


class Cases(unittest.TestCase):
    origin = 'https://reports.example'
    other = 'https://two.example'
    locator = 'main:nth-of-type(1)>button:nth-of-type(3)'

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, BU_NAME='unrelated', HERMES_HOME=str(self.home / 'wrong')))
        self.view = PackageView(self.home)
        self.catalog = Catalog(self.home)
        self.intent = Intent(self.origin, 'report', 'Report', 'Report ready')
        self.page = dict(
            origin=self.origin, path='/report', language='id', layout='wide', frame='main', document='1'
        )
        self.variant = scope(self.page, 'report', 'button', 'Report', '')
        self.marker = self.home / 'executed'
        self.package = dict(
            format=2,
            id='app',
            version='1',
            origins=[self.origin, self.other],
            paths=['/report'],
            controls={'report': {'selectors': ['#show']}},
            automations=['report'],
        )

    def install(self, **overrides):
        source = self.home / 'src'
        source.mkdir(exist_ok=True)
        (source / 'manifest.json').write_text(json.dumps(self.package | overrides))
        (source / 'automation.py').write_text(
            'from pathlib import Path\nPath(' + repr(str(self.marker)) + ').touch()\n'
            'def report(context, inputs): return None'
        )
        with PackageView(self.home).activate():
            install_site(lambda _: True, source)

    def test_bound_view_pins_without_host_and_never_runs_on_lookup(self):
        self.install()
        self.assertFalse(self.view.packages(self.origin, '/other'))
        self.assertEqual(self.view.packages(self.origin, '/report')[0]['version'], '1')
        with self.view.activate():
            self.install(version='2')
            self.assertEqual(next(site_manifests(self.origin))['version'], '1')
        self.assertEqual(PackageView(self.home).packages(self.origin, '/report')[0]['version'], '2')
        with self.assertRaisesRegex(ValueError, 'Inactive'):
            self.view.step(self.origin, '/report', 'app', 'report')
        self.assertFalse((self.home / 'wrong').exists())
        self.assertFalse(self.marker.exists())

    def test_restore_never_adds_origins_or_reactivates_stale_view(self):
        self.install()
        self.view.packages(self.origin, '/report')
        with self.view.activate():
            disable_site('app')
        self.view.restore(lambda _: True, 'app', '1', origins=[self.origin])
        with self.assertRaises(ValueError):
            self.view.packages(self.origin, '/report')
        new = PackageView(self.home)
        self.assertFalse(new.packages(self.other, '/report'))
        self.assertTrue(new.packages(self.origin, '/report'))
        with new.activate():
            remove_site('app')
        self.install()
        with self.assertRaises(ValueError):
            new.packages(self.origin, '/report')

    def test_changed_digest_is_not_a_miss(self):
        self.install()
        (self.home / 'sites/app/1/automation.py').write_text('raise RuntimeError')
        with self.assertRaises(ValueError):
            self.view.packages(self.origin, '/report')

    def test_proof_required_per_document_and_private_metadata_absent(self):
        marker = 'personal-marker'
        page = dict(self.page, path='/customers/' + marker)
        variant = scope(page, 'report', 'button', marker, '')
        other = scope(dict(page, language='en'), 'report', 'button', marker, '')
        for document, expected in [('1', 'candidate'), ('1', 'candidate'), ('2', 'active')]:
            self.assertEqual(
                self.catalog.record(self.origin, variant, 'report', self.locator, document, 0), expected
            )
        self.assertFalse(self.catalog.lookup(self.origin, other))
        self.assertFalse(self.catalog.lookup(self.other, variant))
        exported = self.catalog.export(self.origin)
        self.assertEqual(len(exported), 1)
        self.assertNotIn(marker.encode(), self.catalog.path.read_bytes())
        self.catalog.suggest(self.other, exported)
        self.assertFalse(self.catalog.lookup(self.other, variant))
        self.assertEqual(self.catalog.list(self.other)[0]['state'], 'inactive')
        with self.assertRaises(ValueError):
            self.catalog.suggest(self.origin, [dict(exported[0], locator='button[data-secret]')])

    def test_forget_and_pause_beat_inflight_observation_not_effects(self):
        self.catalog.configure(self.origin, 'pause')
        for generation in (0, 1):
            self.assertIsNone(
                self.catalog.record(self.origin, self.variant, 'report', self.locator, '1', generation)
            )
        self.catalog.configure(self.origin, 'resume')
        self.catalog.record(self.origin, self.variant, 'report', self.locator, '1', 2)
        item = self.catalog.lookup(self.origin, self.variant)
        self.catalog.mark(self.origin, item['id'], 'disabled')
        self.assertTrue(self.catalog.blocked(self.origin, self.variant))
        self.catalog.restore(self.origin, item['id'])
        self.assertTrue(self.catalog.lookup(self.origin, self.variant))
        args = (self.home, self.origin, 'account', 'draft', 'object', 'command')
        action = Mock()
        self.assertEqual(
            effect(*args, active=lambda: True, inspect=lambda: 'ready', act=action)['status'], 'held'
        )
        self.catalog.configure(self.origin, 'forget')
        self.assertFalse(self.catalog.list(self.origin))
        self.assertEqual(
            effect(*args, active=lambda: True, inspect=lambda: 'ready', act=action)['status'], 'held'
        )
        action.assert_called_once()

    def test_disable_during_stale_check_never_overwrites_revocation_or_repairs(self):
        self.catalog.record(self.origin, self.variant, 'report', self.locator, '0', 0)
        item = self.catalog.lookup(self.origin, self.variant)
        engine = Mock()
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
        repairs = []

        def ui(spec):
            if spec['mode'] == 'page':
                return dict(status='page', page=self.page)
            if spec['mode'] == 'proof':
                return dict(status='ready')
            if spec.get('locator'):
                self.catalog.mark(self.origin, item['id'], 'disabled')
                return dict(status='stale')
            repairs.append(spec['mode'])
            return dict(status='no_control')

        engine.ui.side_effect = ui
        result = router.run(self.intent)
        self.assertEqual(self.catalog.list(self.origin)[0]['state'], 'disabled')
        self.assertEqual(repairs, [])
        self.assertEqual(result['status'], 'inactive')

    def test_late_observation_cannot_override_a_newer_catalog_policy(self):
        self.catalog.record(self.origin, self.variant, 'report', self.locator, '0', 0)
        item = self.catalog.lookup(self.origin, self.variant)
        self.catalog.mark(self.origin, item['id'], 'disabled')
        self.catalog.restore(self.origin, item['id'])
        for state in ('stale', 'quarantined'):
            self.assertFalse(self.catalog.mark(self.origin, item['id'], state, generation=0))
        self.assertEqual(self.catalog.list(self.origin)[0]['state'], 'candidate')
        self.assertTrue(self.catalog.mark(self.origin, item['id'], 'stale', generation=2))

    def test_reveal_cannot_continue_after_revocation_loss_of_target_or_pause(self):
        for change in ('pause', 'target', 'malformed', 'policy'):
            with self.subTest(change=change):
                engine = Mock(target='first')
                router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
                active = True

                def ui(spec):
                    nonlocal active
                    if spec['mode'] == 'page':
                        return dict(status='page', page=self.page)
                    if spec['mode'] == 'proof':
                        return dict(status='ready')
                    if spec['mode'] == 'resolve':
                        return dict(status='matched', locator='a:nth-of-type(1)')
                    self.assertEqual(spec['mode'], 'act')
                    self.assertNotIn('afterReveal', spec)
                    if change == 'target':
                        engine.target = 'other'
                    if change == 'pause':
                        active = False
                    if change == 'policy':
                        self.catalog.configure(self.origin, 'pause')
                    return dict(status='revealed', mark=('x' * 64 if change == 'malformed' else 'a' * 64))

                engine.ui.side_effect = ui
                result = router.run(
                    Intent(self.origin, 'report', 'Report', 'Ready', role='link'), active=lambda: active
                )
                self.assertEqual(result, dict(status='inactive', route='dom'))
                self.assertEqual(self.catalog.list(self.origin), [])

    def test_only_one_followup_and_no_automatic_repair_after_reveal(self):
        item = Intent(self.origin, 'report', 'Report', 'Ready', role='link')
        variant = scope(self.page, item.action, item.role, item.label, item.area)
        self.catalog.record(self.origin, variant, 'report', 'a:nth-of-type(1)', '0', 0)
        for final in ('verified', 'stale', 'no_control', 'revealed'):
            with self.subTest(final=final):
                engine = Mock(target='first')
                router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
                engine.ui.side_effect = [
                    dict(status='page', page=self.page),
                    dict(status='revealed', mark='d' * 64),
                    dict(status=final),
                ]
                self.assertEqual(router.run(item), dict(status='state_changed', route='learned'))
                first, second = [call.args[0] for call in engine.ui.call_args_list[1:]]
                self.assertEqual(second, dict(first, afterReveal='d' * 64))
                self.assertEqual(self.catalog.list(self.origin)[0]['successes'], 1)

    def test_only_pre_dispatch_locator_misses_can_repair(self):
        self.catalog.record(self.origin, self.variant, 'report', self.locator, '0', 0)
        for failure in (
            'dialog_pending',
            'obstructed',
            'inactive',
            'document_changed',
            'unconfirmed',
            'state_changed',
            'outcome_unknown',
            'verified',
            'ambiguous',
        ):
            with self.subTest(failure=failure):
                engine = Mock()
                router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
                engine.ui.side_effect = [dict(status='page', page=self.page), dict(status=failure)]
                reply = router.run(self.intent)
                self.assertEqual(reply, dict(route='learned', status=failure))
                self.assertEqual([c.args[0]['mode'] for c in engine.ui.call_args_list], ['page', 'act'])
                self.assertEqual(self.catalog.list(self.origin)[0]['successes'], 1)

    def test_no_recipe_until_two_distinct_tasks(self):
        for task in ('one', 'one'):
            self.catalog.sequence(self.origin, task, ['report', 'expand'])
        self.assertFalse(self.catalog.drafts(self.origin))
        self.catalog.sequence(self.origin, 'two', ['report', 'expand'])
        self.assertEqual(len(self.catalog.drafts(self.origin)), 1)
        self.assertFalse((self.home / 'scripts').exists())

    def test_workflow_preference_and_conflict(self):
        self.install()
        engine = Mock()
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)

        def ui(spec):
            if spec['mode'] == 'page':
                return dict(status='page', page=self.page)
            if spec['mode'] == 'proof':
                return dict(status='verified' if clicked else 'ready')
            if spec['mode'] == 'resolve':
                return dict(status='matched', locator=self.locator)
            clicked.append('control')
            return dict(status='dispatched')

        engine.ui.side_effect = ui
        clicked = []

        def workflow(identity, source, intent, valid):
            self.assertTrue(valid())
            self.assertTrue(source)
            clicked.append('workflow')
            return 'dispatched'

        router.automations[('app', '1', 'report', 'submit')] = workflow
        self.assertEqual(router.run(self.intent)['route'], 'control')
        self.assertEqual(clicked, ['control'])
        clicked.clear()
        router.automations[('app', '1', 'report', 'navigate')] = workflow
        self.assertEqual(router.run(self.intent)['route'], 'automation')
        self.assertEqual(clicked, ['workflow'])
        self.assertEqual(router.run(self.intent, active=lambda: False)['status'], 'inactive')
        self.assertFalse(self.marker.exists())

    def test_invalid_intent_is_never_a_freeform_script(self):
        for invalid in (
            None,
            {},
            dict(vars(self.intent), code='print(1)'),
            dict(vars(self.intent), effect='submit'),
        ):
            with self.assertRaises(RuntimeError):
                Intent.parse(invalid)

    def test_reconciliation_never_creates_intent_or_changes_another_event(self):
        from original_engine.effects import confirm_existing

        args = (self.home, self.origin, 'team', 'submit', 'item', 'event')
        self.assertFalse(confirm_existing(*args))
        self.assertFalse((self.home / 'automations.sqlite3').exists())
        act = Mock()

        def attempt():
            return effect(*args, active=lambda: True, inspect=lambda: 'ready', act=act)['status']

        self.assertEqual(attempt(), 'held')
        for index in (1, 2, 3, 4, 5):
            changed = list(args)
            changed[index] = 'other'
            self.assertFalse(confirm_existing(*changed))
        self.assertEqual(attempt(), 'held')
        self.assertTrue(confirm_existing(*args))
        self.assertEqual(attempt(), 'verified')
        act.assert_called_once()

    def test_reconciliation_checks_current_document_and_package_without_acting(self):
        from original_engine.effects import key

        engine = Mock(target='tab')
        router = Router(Identity(self.home, 'chat', 'job', 'local', 'Default'), engine)
        intent = Intent(
            self.origin,
            'report',
            'Report',
            'Saved',
            effect='submit',
            account='team',
            object='item',
            event='one',
        )
        args = (self.home, self.origin, 'team', 'submit', 'item', 'one')
        self.assertEqual(
            effect(*args, active=lambda: True, inspect=lambda: 'ready', act=Mock())['status'], 'held'
        )
        router.outstanding = (key(engine.target, vars(intent)), self.page, [], {'mode': 'proof'})
        changed = False

        def inspect(spec):
            nonlocal changed
            if spec['mode'] == 'page':
                return dict(status='page', page=dict(self.page, document='other') if changed else self.page)
            self.assertEqual(spec['mode'], 'proof')
            changed = True
            return dict(status='verified')

        engine.ui.side_effect = inspect
        self.assertEqual(router.reconcile(intent, lambda: True), 'held')
        self.install()
        router._packages = Mock(return_value=[self.package])
        self.assertEqual(router.reconcile(intent, lambda: True), 'held')
        self.assertFalse(router.can_reconcile(Intent(self.origin, 'report', 'Report', 'Other')))
        self.assertEqual(
            effect(*args, active=lambda: True, inspect=lambda: 'ready', act=Mock())['status'], 'held'
        )
