import json
import sqlite3
import sys
import tempfile
import time
from threading import Timer
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from site_learning import ITEM_SELECTOR, ClickCatalog, PageLearning, cached_action, page_key
from site_learning import visual_check_code


class SiteLearningTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.catalog = ClickCatalog(Path(temp) / 'learned-controls.sqlite3')
        self.url = ['https://example.com', '/settings']
        self.origin, self.page = page_key(self.url)

    def record(self, element, state='aria-expanded', value='true'):
        self.catalog.record([(self.origin, self.page, ('Show details', element, state, value))])

    def test_observation_without_confirmed_effect_does_not_create_playable_control(self):
        self.record('button-a', '', '')
        self.assertEqual(self.catalog.list(self.origin, self.page), [])
        with self.catalog.open() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM controls').fetchone()[0], 1)

    def test_catalog_read_or_write_error_does_not_block_a_named_dom_click(self):
        candidate = dict(label='Show details', element_id='button-a', state='aria-expanded', value='true')
        command = {'action': 'click', 'params': {'target': 'Show details'}}
        for operation in ('list', 'record'):
            with self.subTest(operation=operation):
                run = Mock(side_effect=[self.url, candidate, 'verified'])
                with patch.object(self.catalog, operation, side_effect=sqlite3.OperationalError('database is locked')):
                    result = cached_action(self.catalog, command, run)
                self.assertTrue(result['success'], result)
                self.assertEqual(result['source'], 'dom')
                self.assertEqual(sum(call.kwargs.get('click', False) for call in run.call_args_list), 1)

    def test_shared_buttons_respect_site_and_disabled_state(self):
        self.record('button-a')
        other_page = page_key([self.origin, '/another-project'])[1]
        self.assertEqual([row['element_id'] for row in self.catalog.site_buttons(
            self.origin, other_page, 'Show details')], ['button-a'])
        self.assertEqual(self.catalog.site_buttons('https://another.example', other_page), [])
        self.catalog.set_site_state(self.origin, 'disable')
        self.assertEqual(self.catalog.site_buttons(self.origin, other_page), [])

    def test_shared_button_carries_its_verified_panel_selector_to_other_pages(self):
        self.record('settings', state='selector-visible', value='settings-panel')
        other_page = page_key([self.origin, '/another-project'])[1]
        control, = self.catalog.site_buttons(self.origin, other_page, 'Show details')
        self.assertEqual(control['opens'], 'settings-panel')

    def test_portable_catalog_reuses_verified_alias_on_a_new_device(self):
        self.catalog.record([(self.origin, self.page,
                              ('Show details', 'private-dynamic-id', 'aria-expanded', 'true'))],
                            target='Open panel')
        self.record('pending-id', '', '')
        data = self.catalog.export_buttons()
        self.assertEqual(data, {'version': 1, 'sites': {self.origin: [
            {'target': 'Open panel', 'label': 'Show details'},
            {'target': 'Show details', 'label': 'Show details'},
        ]}})
        self.assertNotIn(self.page, json.dumps(data))
        other = ClickCatalog(self.catalog.path.with_name('other.sqlite3'))
        self.assertEqual(other.import_buttons(data), 2)
        self.assertEqual(other.import_buttons(data), 0)
        self.assertEqual(other.labels(self.origin), ['Open panel', 'Show details'])
        current = [self.origin, '/another-project']
        candidate = dict(label='Show details', element_id='new-profile-id', state='aria-expanded', value='true')
        run = Mock(side_effect=[current, candidate, 'verified'])
        result = cached_action(other, {'action': 'click', 'params': {'target': 'Open panel'}}, run)
        self.assertEqual((result['success'], result['source']), (True, 'catalog'))
        self.assertIn('Show details', run.call_args_list[1].args[0])
        self.assertEqual(sum(call.kwargs.get('click', False) for call in run.call_args_list), 1)

    def test_catalog_import_keeps_local_controls_and_rejects_partial_invalid_import(self):
        self.record('button-a')
        self.catalog.import_buttons({'version': 1, 'sites': {self.origin: [
            {'target': 'show details', 'label': 'Different'},
            {'target': 'Open project', 'label': 'Open project', 'link': True},
        ]}})
        self.assertEqual(self.catalog.button_hints(self.origin, 'Show details'), [])
        self.assertEqual(self.catalog.labels(self.origin), ['Open project', 'Show details'])
        with self.assertRaises(ValueError):
            self.catalog.import_buttons({'version': 1, 'sites': {
                'https://example.net': [{'target': 'Okay', 'label': 'Okay'}],
                'https://example.org': [{'target': 'Okay', 'code': 'do something'}],
            }})
        self.assertNotIn('https://example.net', self.catalog.sites())

    def test_learning_retries_a_transient_write_lock_without_losing_peer_updates(self):
        learner = PageLearning(self.catalog)
        first = (self.origin, self.page, ('First', 'one', 'aria-expanded', 'true'))
        second = (self.origin, self.page, ('Second', 'two', 'aria-expanded', 'true'))
        learner.observations.append(first)
        with patch.object(self.catalog, 'record', side_effect=sqlite3.OperationalError('database is locked')):
            learner.flush()
        ClickCatalog(self.catalog.path).record([second])
        learner.flush()
        self.assertEqual(self.catalog.labels(self.origin), ['First', 'Second'])

    def test_visual_continuation_requires_unchanged_pixels_outside_playing_video(self):
        before = {'fingerprint':'a', 'static':'same page', 'video_boxes':[[.1,.1,.3,.4]]}
        for point, still, expected in [([.8,.5], 'same page', True), ([.2,.2], 'same page', False),
                                       ([.8,.5], 'changed page', False)]:
            with self.subTest(point=point, still=still):
                scope = {}
                exec(visual_check_code(before, point), scope)
                scope['visual_frame'] = lambda path: {**before, 'fingerprint':'b', 'static':still}
                self.assertEqual(scope['visual_matches'](), expected)

    def test_outdated_click_cannot_clear_newer_learning_for_same_button(self):
        self.record('button-a')
        control, = self.catalog.list(self.origin, self.page)
        old = self.catalog.get(control['id'], self.origin, self.page)
        self.record('button-b')
        self.catalog.stale(old)
        self.record('button-c', '', '')
        current = self.catalog.get(control['id'], self.origin, self.page)
        self.assertEqual(current['element_id'], 'button-b')

    def test_click_requires_current_page_and_never_replays_uncertain_result(self):
        self.record('button-a')
        control, = self.catalog.list(self.origin, self.page)
        command = {'action': 'click', 'params': {'target': control['label']}}
        wrong_page = Mock(side_effect=[['https://another.example', '/settings'], {'reason': 'unmatched'}])
        self.assertFalse(cached_action(self.catalog, command, wrong_page)['dispatched'])
        self.assertEqual(wrong_page.call_count, 2)
        click = Mock(side_effect=[self.url, 'unconfirmed'])
        result = cached_action(self.catalog, command, click)
        self.assertTrue(result['dispatched'])
        self.assertEqual(result['status'], 'needs_inspection')
        self.assertEqual(click.call_count, 2)
        self.assertEqual(self.catalog.list(self.origin, self.page), [control])

    def test_shared_alias_uses_current_link_and_keeps_source_page_proof(self):
        old_route = page_key([self.origin, '/previous-result'])[1]
        old = ('Open report', 'report', 'navigation', old_route)
        self.catalog.record([(self.origin, self.page, old)], target='Read report')
        other = [self.origin, '/other-project']
        destination = '/current-result'
        current = dict(label='Open report', element_id='report', state='navigation', value=destination)
        run = Mock(side_effect=[other, current, destination, 'navigation_dispatched', [self.origin, destination]])
        command = {'action': 'click', 'params': {'target': 'Read report'}}
        result = cached_action(self.catalog, command, run)
        self.assertEqual((result['source'], result['success']), ('catalog', True))
        self.assertIn('"identities": [', run.call_args_list[1].args[0])
        self.assertEqual(sum(call.kwargs.get('click', False) for call in run.call_args_list), 1)
        self.assertEqual(self.catalog.list(self.origin, self.page, 'Read report')[0]['value'], old_route)
        self.assertEqual(self.catalog.list(self.origin, page_key(other)[1], 'Read report')[0]['value'],
                         page_key([self.origin, destination])[1])

    def test_unconfirmed_shared_click_is_not_repeated_or_forgotten_at_source(self):
        self.record('button-a')
        command = {'action': 'click', 'params': {'target': 'Show details'}}
        other = [self.origin, '/other-project']
        candidate = dict(label='Show details', element_id='button-a', state='unverified', value='')
        run = Mock(side_effect=[other, candidate, 'unconfirmed'])
        result = cached_action(self.catalog, command, run)
        self.assertEqual((result['source'], result['reason'], result['dispatched']),
                         ('catalog', 'unconfirmed', True))
        self.assertEqual(run.call_count, 3)
        self.assertEqual(len(self.catalog.list(self.origin, self.page)), 1)
        replayable, = self.catalog.list(self.origin, page_key(other)[1])
        self.assertEqual(replayable['state'], 'clicked')

    def test_find_links_by_display_label_or_suggest_the_verified_destination(self):
        target = '/explore/'
        _, route_hash = page_key([self.origin, target])
        self.record('example-link', state='navigation', value=route_hash)
        self.catalog.record([(self.origin, self.page, ('SearchSearch', 'nav-icon', 'navigation', route_hash))])
        original, = self.catalog.list(self.origin, self.page, 'SearchSearch')
        details = {original['id']: {'label': 'Search', 'destination': target}}
        command = {'action': 'list_learned_controls', 'params': {'label': 'Explore'}}
        result = cached_action(self.catalog, command, Mock(side_effect=[self.url, details]))
        self.assertEqual(result['controls'], [])
        shown = {'id': original['id'], 'label': 'Search', 'destination': target}
        self.assertEqual(result.get('suggestions'), [shown])
        command['params']['label'] = 'Search'
        result = cached_action(self.catalog, command, Mock(side_effect=[self.url, details]))
        self.assertEqual(result['controls'], [shown])
        details[original['id']]['destination'] = '/different/'
        result = cached_action(self.catalog, command, Mock(side_effect=[self.url, details]))
        self.assertFalse(result.get('suggestions'))
        self.assertFalse(result['controls'])

    def test_click_by_visible_link_name_searches_beyond_the_display_list(self):
        destination = '/explore/'
        _, route_hash = page_key([self.origin, destination])
        rows = [('A link', 'first', 'navigation', route_hash)]
        rows.extend((f'Button {i}', f'b{i}', 'aria-expanded', 'true') for i in range(25))
        rows.append(('SearchSearch', 'nav-icon', 'navigation', route_hash))
        self.catalog.record([(self.origin, self.page, row) for row in rows])
        entry, = self.catalog.list(self.origin, self.page, 'SearchSearch')
        details = {entry['id']: {'label': 'Search', 'destination': destination}}
        run = Mock(side_effect=[self.url, details, destination, 'navigation_dispatched',
                                [self.origin, destination]])
        result = cached_action(self.catalog, {'action': 'click', 'params': {'target': 'Search'}}, run)
        self.assertTrue(result['success'], result)
        self.assertEqual((result['source'], result['control']), ('catalog', entry['id']))
        self.assertEqual(sum(call.kwargs.get('click', False) for call in run.call_args_list), 1)

    def test_named_target_reuses_the_verified_visible_label_and_repairs_it(self):
        command = {'action': 'click', 'params': {'target': 'Model picker'}}
        mapping = Mock(return_value=[{'target': 'Model picker', 'selector': '#old-model', 'opens': '#menu'}])
        def candidate(element):
            return {'label': 'Pro', 'element_id': element, 'state': 'selector-visible', 'value': '#menu'}
        run = Mock(side_effect=[self.url, candidate('a'), 'verified'])
        self.assertTrue(cached_action(self.catalog, command, run, button_hints=mapping)['success'])
        mapping.reset_mock()
        run = Mock(side_effect=[self.url, 'verified'])
        self.assertEqual(cached_action(self.catalog, command, run, button_hints=mapping)['source'], 'catalog')
        mapping.assert_not_called()
        mapping.return_value = []
        run = Mock(side_effect=[self.url, 'unmatched', candidate('b'), 'verified'])
        self.assertTrue(cached_action(self.catalog, command, run, button_hints=mapping)['repaired'])
        run = Mock(side_effect=[self.url, 'verified'])
        self.assertEqual(cached_action(self.catalog, command, run)['source'], 'catalog')

    def test_stale_button_hint_rejoins_same_click_without_repeating_uncertain_dispatch(self):
        target = {'action': 'click', 'params': {'target': 'Show details'}}
        candidate = {'label':'Show details','element_id':'b','state':'aria-expanded','value':'true'}
        hints = lambda *_: [{'target': 'Show details', 'label': 'Old UI'}]
        run = Mock(side_effect=[self.url, {'reason': 'unmatched'}, candidate, 'verified'])
        repaired = cached_action(self.catalog, target, run, button_hints=hints)
        self.assertTrue(repaired['success'])
        self.assertTrue(repaired['repaired'])
        fresh = ClickCatalog(self.catalog.path.with_name('other.sqlite3'))
        run = Mock(side_effect=[self.url, candidate, 'unconfirmed'])
        uncertain = cached_action(fresh, target, run, button_hints=hints)
        self.assertEqual((uncertain['reason'], uncertain['dispatched'], run.call_count), ('unconfirmed', True, 3))

    def test_gemini_picker_waits_for_its_button_before_falling_back(self):
        url = ['https://gemini.google.com', '/app']
        target = {'action': 'click', 'params': {'target': 'Model picker'}}
        mapping = {'selector': '#model', 'opens': '#menu'}
        candidate = {'label': 'Pro', 'element_id': 'model', 'state': 'selector-visible', 'value': '#menu'}
        run = Mock(side_effect=[url, {'reason': 'unmatched'}, True, candidate, 'verified'])
        result = cached_action(None, target, run, button_hints=lambda *_: [mapping])
        self.assertTrue(result['success'])
        self.assertEqual(result['source'], 'catalog')
        self.assertTrue(run.call_args_list[2].kwargs['until'])
        self.assertEqual(sum(call.kwargs.get('click', False) for call in run.call_args_list), 1)

    def test_recorder_ignores_clicks_outside_native_evaluation(self):
        learner = PageLearning(self.catalog)
        wire = Mock()
        wire.call.return_value = {'identifier': 'fixture-observer'}
        learner.attach(wire, 'tab')
        payload = json.dumps({'url': self.url, 'label': 'Show details', 'element': 'button-a',
                              'state': 'aria-expanded', 'value': 'true'})
        self.assertTrue(learner.event('tab', {'name': learner.binding, 'payload': payload}))
        self.assertFalse(learner.event('tab', {'name': 'other_binding', 'payload': payload}))
        self.assertFalse(learner.observations)


    def test_silent_click_is_saved_and_replayed_once(self):
        command = {'action': 'click', 'params': {'target': 'Options'}}
        candidate = dict(label='Options', element_id='more', state='unverified', value='')
        first = Mock(side_effect=[self.url, candidate, 'clicked'])
        second = Mock(side_effect=[self.url, 'clicked'])
        for run, source in ((first, 'dom'), (second, 'catalog')):
            result = cached_action(self.catalog, command, run)
            self.assertEqual((result['success'], result['source'], result['status']), (True, source, 'clicked'))
            self.assertEqual(sum(call.kwargs.get('click', False) for call in run.call_args_list), 1)

    def test_row_button_round_trips_and_is_removed_with_its_site(self):
        hint = {'target': 'Options {item}', 'selector': 'button[data-action=options]', 'scope_depth': 2}
        self.catalog.record([(self.origin, self.page, hint)])
        exported = self.catalog.export_buttons()
        self.assertEqual(exported['sites'][self.origin], [hint])
        restored = ClickCatalog(self.catalog.path.with_name('restored.sqlite3'))
        restored.import_buttons(exported)
        self.assertEqual(restored.button_hints(self.origin, 'Options another item'), [hint])
        restored.set_site_state(self.origin, 'remove')
        self.assertEqual(restored.button_hints(self.origin, 'Options another item'), [])

    def test_open_item_identity_round_trips_without_the_destination_path(self):
        self.catalog.record([(self.origin, self.page, ('Play', '', 'item-opened', 'route'))])
        exported = self.catalog.export_buttons()
        hint = {'target': 'Play', 'label': 'Play', 'selector': ITEM_SELECTOR}
        self.assertEqual(exported['sites'][self.origin], [hint])
        restored = ClickCatalog(self.catalog.path.with_name('restored.sqlite3'))
        restored.import_buttons(exported)
        self.assertEqual(restored.button_hints(self.origin, 'Play'), [hint])

    def test_delayed_proof_is_read_only_in_the_original_attachment(self):
        learner = PageLearning(self.catalog)
        wire = Mock()
        wire.call.return_value = {'identifier': 'fixture-observer'}
        for sid in ('tab', 'peer'):
            learner.attach(wire, sid)
        watch = {'name': learner.binding, 'executionContextId': 12, 'payload': json.dumps({
            'url': self.url, 'label': 'Show details', 'element': 'button-a', 'watch': '12-3-1'
        })}

        def first(method, params, sid, **kwargs):
            if params.get('contextId') == 12:
                return {'result': {'value': None}}
            learner.event(sid, watch)
            return {}

        wire.call.side_effect = first
        learner.evaluate(wire, 'Runtime.evaluate', {}, 'tab')
        wire.call.reset_mock()
        wire.call.side_effect = None
        learner.evaluate(wire, 'Runtime.evaluate', {}, 'peer')
        self.assertEqual(wire.call.call_count, 1)
        learner.flush()
        self.assertEqual(self.catalog.list(self.origin, self.page), [])

        def read(method, params, sid, **kwargs):
            if 'contextId' in params:
                self.assertEqual((sid, params['contextId']), ('tab', 12))
                return {'result': {'value': {'state': 'control-feedback', 'value': 'replaced'}}}
            return {}

        wire.call.side_effect = read
        with patch('site_learning.time.monotonic', return_value=time.monotonic() + 600):
            learner.evaluate(wire, 'Runtime.evaluate', {}, 'tab')
        learner.flush()
        control, = self.catalog.list(self.origin, self.page)
        self.assertEqual(control['state'], 'control-feedback')
        wire.call.reset_mock()
        learner.evaluate(wire, 'Runtime.evaluate', {}, 'tab')
        self.assertEqual(wire.call.call_count, 1)

    def test_pointer_learning_matches_the_actual_event_once_in_the_same_attachment(self):
        learner = PageLearning(self.catalog)
        wire = Mock()
        wire.call.return_value = {'identifier': 'fixture-observer'}
        learner.attach(wire, 'tab')
        learner.attach(wire, 'peer')
        method = 'Input.dispatchMouseEvent'
        options = {'x': 40.4, 'y': 20, 'button': 'left', 'clickCount': 1}
        pressed = dict(options, type='mousePressed')
        released = dict(options, type='mouseReleased')
        control = {'url': self.url, 'label': 'Show details', 'element': 'button-a',
                   'state': '', 'value': '', 'observation': '12-3-1'}

        def emit(sid, points):
            payload = json.dumps({**control, 'points': points})
            self.assertTrue(learner.event(sid, {'name': learner.binding, 'payload': payload,
                                                 'executionContextId': 12}))

        emit('tab', [[40, 20]])
        learner.pointer(wire, method, pressed, 'tab')

        def release(command, params, sid, **kwargs):
            if command == 'Runtime.evaluate':
                self.assertEqual(sid, 'tab')
                self.assertEqual(params['contextId'], 12)
                self.assertEqual(len(learner.observations), 1)
                return {'result': {'value': {'state': 'aria-expanded', 'value': 'true'}}}
            emit('peer', [[40, 20]])
            emit('tab', [[90, 20]])
            self.assertFalse(learner.observations)
            emit('tab', [[60, 30], [40, 20]])
            emit('tab', [[40, 20]])
            return {}

        wire.call.side_effect = release
        result = learner.pointer(wire, method, released, 'tab')
        self.assertEqual(result, {})
        self.assertEqual(len(learner.observations), 2)
        emit('tab', [[40, 20]])
        self.assertEqual(len(learner.observations), 2)
        learner.flush()
        control, = self.catalog.list(self.origin, self.page)
        self.assertEqual(control['label'], 'Show details')

    def test_pointer_learns_when_observation_arrives_after_cdp_release_reply(self):
        learner = PageLearning(self.catalog)
        wire = Mock()
        wire.call.return_value = {'identifier': 'fixture-observer'}
        learner.attach(wire, 'tab')
        method = 'Input.dispatchMouseEvent'
        options = {'x': 40, 'y': 20, 'button': 'left', 'clickCount': 1}
        learner.pointer(wire, method, dict(options, type='mousePressed'), 'tab')
        payload = json.dumps({'url': self.url, 'label': 'Show details', 'element': 'button-a',
                              'state': '', 'value': '', 'observation': '12-3-1', 'points': [[40, 20]]})
        event = {'name': learner.binding, 'payload': payload, 'executionContextId': 12}
        delayed = Timer(.03, learner.event, args=('tab', event))

        def release(command, params, sid, **kwargs):
            if command == 'Runtime.evaluate':
                return {'result': {'value': {'state': 'aria-expanded', 'value': 'true'}}}
            delayed.start()
            return {}

        wire.call.side_effect = release
        self.assertEqual(learner.pointer(wire, method, dict(options, type='mouseReleased'), 'tab'), {})
        delayed.join(1)
        learner.flush()
        self.assertEqual([item['label'] for item in self.catalog.list(self.origin, self.page)], ['Show details'])

    def test_pointer_dispatch_failure_releases_observation_state(self):
        learner = PageLearning(self.catalog)
        wire = Mock()
        wire.call.return_value = {'identifier': 'fixture-observer'}
        learner.attach(wire, 'tab')
        method = 'Input.dispatchMouseEvent'
        options = {'x': 40, 'y': 20, 'button': 'left', 'clickCount': 1}
        learner.pointer(wire, method, dict(options, type='mousePressed'), 'tab')
        wire.call.side_effect = TimeoutError('fixture timed out')
        with self.assertRaises(TimeoutError):
            learner.pointer(wire, method, dict(options, type='mouseReleased'), 'tab')
        self.assertFalse(learner.releasing)
        self.assertFalse(learner.pressed)
