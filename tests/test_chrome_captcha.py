"""Tab binding, change detection and time bounds for the read-only CAPTCHA helper."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chrome_captcha import captcha_status


class CaptchaTests(unittest.TestCase):
    def setUp(self):
        self.tab = Mock(return_value={'targetId': 'owner'})
        self.js = Mock(return_value=[1234, 'visible'])

    def inspect(self, wait=False):
        return captcha_status(self.js, self.tab, 'owner', wait_for_change=wait)

    def test_inspection_returns_only_the_observed_state(self):
        self.assertEqual(self.inspect(), {'kind': 'captcha', 'scope': 'tab', 'state': 'visible'})
        self.js.assert_called_once()

    def test_rejects_wrong_target_before_and_during_read(self):
        self.tab.return_value = {'targetId': 'peer'}
        with self.assertRaises(ValueError):
            self.inspect()
        self.js.assert_not_called()
        self.tab.side_effect = [{'targetId': 'owner'}, {'targetId': 'peer'}]
        with self.assertRaises(ValueError):
            self.inspect()
        self.js.assert_called_once()

    def test_wait_stops_on_change_including_navigation(self):
        for sample, state in (([1234, 'user_action_required'], 'user_action_required'),
                              ([1234, 'checked'], 'checked'), ([1234, 'no_prompt'], 'no_prompt'),
                              ([4567, 'no_prompt'], 'document_changed')):
            with self.subTest(state=state), patch('chrome_captcha.time.sleep') as sleep:
                self.js.side_effect = [[1234, 'visible'], sample]
                self.assertEqual(self.inspect(True)['state'], state)
                sleep.assert_called_once()

    def test_unknown_or_broken_result_is_never_clear(self):
        for result in (None, [], [1234, 'unexpected'], [1234, 'visible', 'page data'], [None, 'no_prompt']):
            self.js.return_value = result
            with self.subTest(result=result), self.assertRaises(RuntimeError):
                self.inspect()

    def test_unchanged_page_has_a_bounded_wait(self):
        with patch('chrome_captcha.time') as clock:
            clock.monotonic.side_effect = lambda: .5 * clock.sleep.call_count
            self.assertEqual(self.inspect(True)['state'], 'visible')
            self.assertGreater(clock.sleep.call_count, 0)
            self.assertLessEqual(clock.sleep.call_count, 20)
