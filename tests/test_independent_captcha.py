"""Independent CAPTCHA observations. No browser, credentials or network."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from original_engine.fixed import ACTIONS


class IndependentCaptcha(unittest.TestCase):
    def setUp(self):
        self.tab = Mock(return_value={'targetId': 'owner'})
        self.js = Mock()
        worker = dict(js=self.js, current_tab=self.tab)
        exec(ACTIONS, worker)
        self.step = worker['_oc_step']

    def read(self, *samples, target='owner', document=1, wait=False):
        self.js.side_effect = [document, *samples]
        reply = self.step(dict(operation='captcha_status', module_root=str(ROOT),
                               target=target, wait_for_change=wait))
        self.assertEqual(reply['target'], target)
        return reply['state']

    def test_second_form_wakes_wait_while_tab_stays_visible(self):
        for state in ('checked', 'expired', 'closed', 'error', 'user_action_required'):
            with self.subTest(state=state), patch('original_engine.verification.time.sleep') as sleep:
                def sample(value):
                    return [[1, 'visible'], [[1, 'turnstile', 'visible'], [2, 'hcaptcha', value]]]

                result = self.read(sample('visible'), sample(state), wait=True)
                self.assertTrue(result['changed'])
                self.assertEqual(result['state'], 'visible')
                self.assertEqual(result['widgets'], [
                    dict(form=1, provider='turnstile', state='visible'),
                    dict(form=2, provider='hcaptcha', state=state),
                ])
                sleep.assert_called_once_with(.5)

    def test_disappearance_and_return_are_not_login_evidence(self):
        seen = [[1, 'checked'], [[0, 'recaptcha', 'checked']]]
        absent = [[1, 'no_prompt'], []]
        self.assertIsNone(self.read(seen)['widgets'][0]['form'])
        self.assertEqual(self.read(absent)['transition'], 'disappeared')
        self.assertNotIn('transition', self.read(absent))
        self.assertEqual(self.read(seen), dict(scope='tab', kind='captcha', state='checked',
                         widgets=[dict(form=None, provider='recaptcha', state='checked')],
                         transition='reappeared'))
        self.assertNotIn('transition', self.read(seen))

    def test_wait_notices_a_return_between_calls_without_sleeping(self):
        visible = [[1, 'visible'], [[1, 'turnstile', 'visible']]]
        self.read(visible)
        self.read([[1, 'no_prompt'], []])
        with patch('original_engine.verification.time.sleep') as sleep:
            result = self.read(visible, wait=True)
            sleep.assert_not_called()
        self.assertTrue(result['changed'])
        self.assertEqual(result['transition'], 'reappeared')

    def test_wait_notices_changes_between_calls_with_another_form_still_visible(self):
        def sample(state):
            rows = [[1, 'turnstile', 'visible']]
            if state:
                rows.append([2, 'hcaptcha', state])
            return [[1, 'visible'], rows]

        self.read(sample('visible'))
        for state in ('expired', 'visible', 'error', 'closed', None, 'visible', 'checked'):
            with self.subTest(state=state), patch('original_engine.verification.time.sleep') as sleep:
                result = self.read(sample(state), wait=True)
                sleep.assert_not_called()
                self.assertTrue(result['changed'])
                self.assertEqual(result['state'], 'visible')
                self.assertNotIn('transition', result)  # the tab never cleared
                self.assertEqual(len(result['widgets']), 2 if state else 1)
                self.assertNotIn('transition', self.read(sample(state)))

    def test_same_sample_does_not_wake_twice_or_cross_documents(self):
        def sample(doc, state):
            return [[doc, 'visible'], [[1, 'turnstile', state]]]

        self.read(sample(1, 'visible'))
        with patch('original_engine.verification.time.sleep') as sleep:
            self.assertEqual(self.read(sample(1, 'expired'), wait=True)['widgets'][0]['state'], 'expired')
            sleep.assert_not_called()
            self.assertEqual(self.read(sample(1, 'expired'), sample(1, 'visible'), wait=True)
                             ['widgets'][0]['state'], 'visible')
            sleep.assert_called_once_with(.5)
            sleep.reset_mock()
            self.read(sample(1, 'visible'))
            self.read(sample(2, 'error'), sample(2, 'visible'), document=2, wait=True)
            sleep.assert_called_once_with(.5)

    def test_no_history_across_document_or_tab(self):
        self.read([[1, 'visible'], []])
        self.read([[1, 'no_prompt'], []])
        self.tab.return_value = {'targetId': 'peer'}
        self.assertNotIn('transition', self.read([[1, 'visible'], []], target='peer'))
        self.tab.return_value = {'targetId': 'owner'}
        self.assertNotIn('transition', self.read([[2, 'visible'], []], document=2))
        changed = self.read([[3, 'visible'], [[1, 'unknown', 'checked']]], document=2)
        self.assertEqual(changed, dict(scope='tab', kind='captcha', state='document_changed'))

    def test_invalid_observation_and_tab_switch_do_not_return_data(self):
        for rows in (None, [[True, 'unknown', 'visible']], [[1, 'unknown', 'not-a-state']]):
            self.assertEqual(self.read([[1, 'visible'], rows]), dict(error='captcha_observation_incomplete'))
        self.tab.side_effect = [{'targetId': 'owner'}] * 2 + [{'targetId': 'peer'}]
        self.assertEqual(self.read([[1, 'visible'], []]), dict(error='captcha_observation_incomplete'))

    def test_no_progress_has_one_bounded_wait(self):
        with patch('original_engine.verification.time') as clock:
            clock.monotonic.side_effect = lambda: .5 * clock.sleep.call_count
            result = self.read(*([[[1, 'visible'], []]] * 20), wait=True)
            self.assertFalse(result['changed'])
            self.assertEqual(clock.sleep.call_count, 19)
