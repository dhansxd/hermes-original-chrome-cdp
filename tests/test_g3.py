"""Focused checks for the independent tool's optional G3 shortcuts."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.catalog import scope
from original_engine.harness import EngineError
from original_engine.router import Intent, Router
from original_engine.task import Identity


class Shortcuts(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.origin = 'https://reports.example'
        self.page = dict(origin=self.origin, path='/', document='1', frame='main', language='id', layout='wide')
        self.engine = Mock(target='a')
        self.router = Router(Identity(home, 'session', 'task', 'local', 'Default'), self.engine)
        self.rows = [dict(role='button', label='Details', expanded=False, node='one'),
                     dict(role='link', label='Reports', node='two')]
        self.clicks = []
        self.complete = False
        self.engine.ui.side_effect = self.ui

    def ui(self, spec):
        mode = spec['mode']
        if mode == 'page':
            return dict(status='page', page=self.page.copy())
        if mode == 'controls':
            return dict(status='verified', content=[r.copy() for r in self.rows])
        if mode in ('proof', 'act') and self.complete:
            return dict(status='verified')
        if mode == 'proof':
            return dict(status='ready')
        if mode == 'resolve':
            return dict(status='matched', locator='button:nth-of-type(1)')
        if mode == 'act':
            if spec.get('node') and spec['node'] != self.rows[0]['node']:
                return dict(status='stale_reference')
            self.clicks.append(spec['label'])
            self.complete = True
            return dict(status='dispatched')
        self.fail(mode)

    def run_site(self, **values):
        return self.router.run(Intent.parse(dict(origin=self.origin, **values)))

    def controls(self, **query):
        return self.run_site(action='read_controls', effect='read', compact=True, **query)

    def test_compact_scope_and_status_changes(self):
        self.rows.extend(dict(role='link', label='Item '+str(i), node=str(i)) for i in range(5))
        before = self.controls()
        self.assertNotIn('node', before['content'][0])
        after = self.controls(since=before['snapshot'])
        self.assertEqual(after['content'], [])
        self.rows[0].update(expanded=True)
        delta = self.controls(since=after['snapshot'])
        self.assertTrue(delta['delta'])
        self.assertEqual(len(delta['content']), 1)
        self.assertTrue(delta['content'][0]['expanded'])
        self.assertLess(len(json.dumps(delta)), len(json.dumps(before)))
        self.assertFalse(self.controls(since=delta['snapshot'], label='Details')['delta'])
        self.page['document'] = '2'
        self.assertFalse(self.controls(since=delta['snapshot'])['delta'])

    def test_ref_rechecks_destination_and_never_clicks_a_replacement(self):
        ref = self.controls()['content'][0]['ref']
        self.rows[0].update(node='new')
        request = dict(action='details', expect='More', ref=ref)
        changed = self.run_site(**request)
        self.assertEqual(changed['status'], 'stale_reference')
        new = changed['content'][0]['ref']
        self.assertNotEqual(new, ref)
        self.complete = True
        self.assertEqual(self.run_site(**dict(request, ref=new))['status'], 'verified')
        self.assertFalse(self.clicks)
        self.engine.target = 'b'
        self.complete = False
        self.assertEqual(self.run_site(**dict(request, ref=new))['status'], 'stale_reference')
        self.assertFalse(self.clicks)

    def test_current_ref_is_a_named_navigation_not_a_coordinate(self):
        ref = self.controls()['content'][0]['ref']
        self.assertEqual(self.run_site(action='details', ref=ref, expect='More')['status'], 'verified')
        self.assertEqual(self.clicks, ['Details'])
        self.engine.upstream.assert_not_called()
        with self.assertRaises(EngineError):
            self.run_site(action='details', ref=ref, cli={'helper': 'click_at_xy'})
        self.assertNotIn(ref.encode(), self.router.catalog.path.read_bytes())

    def learn(self):
        actions = ['details', 'reports']
        variants = [scope(self.page, action, row['role'], row['label'], '')
                    for action, row in zip(actions, self.rows)]
        catalog = self.router.catalog
        catalog.extension(self.origin, create=True)
        for task in ('first', 'second'):
            for action, variant in zip(actions, variants):
                catalog.record(self.origin, variant, action, 'button:nth-of-type(1)', task, 0)
            catalog.sequence(self.origin, task, actions, variants=variants)
        code, = (code for code, plan in catalog.recipes(self.origin).items()
                 if [step['variant'] for step in plan] == variants)
        return code, variants

    def test_verified_label_repair_preserves_old_recipe_without_guessing(self):
        code, variants = self.learn()
        self.rows[0].update(label='More details')
        def renamed(spec):
            if spec.get('label') == 'Details' and spec['mode'] in ('act', 'resolve'):
                return dict(status='no_control')
            return self.ui(spec)
        self.engine.ui.side_effect = renamed
        missed = self.run_site(action='details', label='Details', expect='Panel')
        self.assertEqual(missed['status'], 'no_control')
        self.assertEqual([c['label'] for c in missed['content']], ['More details'])
        self.assertFalse(self.clicks)
        catalog = self.router.catalog
        before = catalog.extension(self.origin)
        result = self.run_site(action='details', ref=missed['content'][0]['ref'], expect='Panel')
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(self.clicks, ['More details'])
        self.assertIn(code, catalog.recipes(self.origin))
        self.assertGreater(int(catalog.extension(self.origin)['version']), int(before['version']))
        self.assertEqual(len(catalog.drafts(self.origin)), 1)
        self.assertEqual(catalog.lookup(self.origin, variants[0])['state'], 'active')
        catalog.restore_extension(self.origin, before['id'], before['version'])
        self.assertIn(code, catalog.recipes(self.origin))

    def test_recipe_by_name_or_id_uses_live_controls_and_fresh_proofs(self):
        code, _ = self.learn()
        recipe, = self.router.capabilities()['recipes']
        visit = dict(step_0='First proof', step_1='Second proof')
        self.assertEqual(self.run_site(recipe=code)['status'], 'recipe_steps_required')
        self.assertFalse(self.clicks)
        seen = []
        def step(spec):
            if spec['mode'] == 'act':
                self.complete = False
                seen.append(spec['expect'])
            return self.ui(spec)
        self.engine.ui.side_effect = step
        for name in (recipe['name'], code):
            self.assertEqual(self.run_site(recipe=name, parameters=visit),
                             dict(status='verified', completed=2, route='recipe'))
        self.assertEqual(seen, list(visit.values()) * 2)
        self.assertEqual(self.clicks, ['Details', 'Reports'] * 2)
        self.assertNotIn(b'First proof', self.router.catalog.path.read_bytes())

    def test_partial_recipe_resumes_only_the_remaining_step(self):
        code, _ = self.learn()
        self.rows.pop()
        order = dict(recipe=code, parameters={'step_0': 'Details open', 'step_1': 'Reports open'})
        result = self.run_site(**order)
        self.assertEqual(result['completed'], 1)
        self.assertEqual(self.clicks, ['Details'])
        self.complete = False
        self.rows = [dict(role='link', label='Reports', node='two')]
        self.assertEqual(self.run_site(**order)['completed'], 2)
        self.assertEqual(self.clicks, ['Details', 'Reports'])

    def test_recipe_can_resume_with_full_steps_without_repeating_the_first_click(self):
        code, _ = self.learn()
        self.rows.pop()
        result = self.run_site(recipe=code, parameters=dict(step_0='Opened', step_1='Ready'))
        self.assertEqual((result['status'], result['completed']), ('recipe_steps_required', 1))
        self.complete = False
        steps = [dict(origin=self.origin, action='details', label='Details', expect='Opened'),
                 dict(origin=self.origin, action='reports', role='link', label='Reports', expect='Ready')]
        wrong = [dict(steps[0], expect='Different outcome'), steps[1]]
        self.assertEqual(self.run_site(recipe=code, steps=wrong)['status'], 'recipe_mismatch')
        self.assertEqual(self.run_site(recipe=code, steps=steps)['status'], 'verified')
        self.assertEqual(self.clicks, ['Details', 'Reports'])

    def test_a_lost_receipt_does_not_repeat_the_press(self):
        code, _ = self.learn()
        request = dict(recipe=code, parameters=dict(step_0='More', step_1='Report'))
        def uncertain(spec):
            result = self.ui(spec)
            self.complete = False
            return result
        self.engine.ui.side_effect = uncertain
        self.router.clock = Mock(side_effect=[0, 2])
        self.assertEqual(self.run_site(**request)['status'], 'unconfirmed')
        self.assertEqual(self.run_site(**request)['status'], 'already_dispatched')
        self.assertEqual(self.clicks, ['Details'])

    def test_recipe_rejects_ambiguous_name_and_does_not_guess_on_a_changed_page(self):
        code, _ = self.learn()
        name = self.router.capabilities()['recipes'][0]['name']
        self.page['language'] = 'en'
        args = dict(step_0='Open', step_1='Ready')
        self.assertEqual(self.run_site(recipe=code, parameters=args)['status'], 'recipe_steps_required')
        self.learn()
        self.assertEqual(self.run_site(recipe=name, parameters=args)['status'], 'conflict')
        self.assertFalse(self.clicks)

    def test_chrome_recipe_maps_stable_names_and_live_parameters(self):
        from unittest.mock import patch
        from original_engine.catalog import CHROME
        from original_engine.effects import key
        names = ['press.panel', 'fill.query']
        variants = [key(n, '') for n in names]
        for task in ('first', 'second'):
            for name, variant in zip(names, variants):
                self.router.catalog.record(CHROME, variant, name, name.split('.')[0]+':'+key(name), task, 0)
            self.router.catalog.sequence(CHROME, task, names, variants=variants)
        code, = self.router.catalog.recipes(CHROME)
        request = Intent.parse(dict(surface='chrome', recipe=code,
                                    parameters=dict(step_1={'value': 'fresh text'})))
        with patch('original_engine.chrome_ui.operate', return_value={'verified': True}) as operate:
            self.assertEqual(self.router.run(request)['completed'], 2)
            self.assertEqual([c.args[2].name for c in operate.call_args_list], ['panel', 'query'])
            self.assertEqual(operate.call_args.args[2].parameters, {'value': 'fresh text'})

    def test_columns_project_public_json_preserving_empty_and_partial_rows(self):
        data = [dict(name='', count=0, note=None, extra='unrequested'), dict(count=True, note='ok')]
        self.engine.read_page.return_value = dict(status='verified', content=json.dumps(data), route='dom')
        request = dict(action='read_page', effect='read')
        reply = self.run_site(**request, columns={'name': 'string', 'count': 'integer', 'note': 'string?'})
        self.assertFalse(reply['complete'])
        self.assertEqual(reply['content'], [dict(name='', count=0, note=None), dict(note='ok')])
        self.assertEqual(reply['issues'], [{'row': 1, 'missing': ['name'], 'wrong_type': ['count']}])
        self.assertNotIn('unrequested', str(reply))
        self.assertEqual(self.run_site(**request)['content'], json.dumps(data))
        self.engine.read_page.return_value = dict(status='verified', content='[]')
        empty = self.run_site(**request, columns={'name': 'string'})
        self.assertTrue(empty['complete'])
        self.assertEqual(empty['content'], [])

    def test_columns_use_existing_cli_and_never_turn_a_write_into_a_read(self):
        call = {'helper': 'js', 'args': ['({name:"Report"})']}
        self.engine.upstream.return_value = dict(status='dispatched', output={'name': 'Report', 'extra': 'omit'})
        reply = self.run_site(effect='read', cli=call, columns={'name': 'string'})
        self.assertEqual(reply['content'], {'name': 'Report'})
        self.assertNotIn('output', reply)
        self.assertTrue(reply['complete'])
        for bad in ({}, {'name': 'unknown'}, {'name': []}):
            with self.assertRaises(EngineError):
                self.run_site(effect='read', cli=call, columns=bad)
        with self.assertRaises(EngineError):
            self.run_site(action='publish', label='Publish', columns={'name': 'string'})
        self.engine.upstream.assert_called_once()
        self.assertFalse(self.clicks)
