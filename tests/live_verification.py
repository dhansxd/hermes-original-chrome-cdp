"""Run the native dispatcher with local UI fixtures. No account or external challenge required."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys


class Verification(unittest.TestCase):
    def setUp(self):
        from approval import context, gate

        self.addCleanup(verify_cleanup, window_keys(), 10)
        home = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'home'
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        self.provider = self.enterContext(test_host(home, source))
        self.task = Task(home)
        # Simulate consent only for this test's disposable session, as in Hermes's harness tests.
        token = context.set_current_session_key(self.task.id)
        self.addCleanup(context.reset_current_session_key, token)
        gate.approve_session(self.task.id, 'browser_exec')
        self.addCleanup(gate.clear_session, self.task.id)
        self.addCleanup(self.task.end)

    def test_late_system_dialog_on_original_tab(self):
        document = "print(current_tab()['targetId'], js('performance.timeOrigin'))"
        original = self.task.run(document)
        observed = self.task.call('chrome_profiles', action='auth_prompt')
        self.assertEqual(observed['scope'], 'chrome')
        self.assertIn(observed['state'], ('visible', 'no_prompt'))
        print('MACOS_INSPECTION', observed['state'], flush=True)
        self.task.run("""
js('''document.body.insertAdjacentHTML('afterbegin',
    '<label><input id="check" type="checkbox">Saya bukan robot</label>');
    window.presses = 0;
    document.querySelector('#check').addEventListener('change', () => window.presses++);
''')
js("document.querySelector('#check').click()")
assert js('window.presses') == 1
""")
        plugin = sys.modules[type(self.provider).__module__]
        auth = sys.modules[plugin.auth_prompt.__module__]
        biometric = {'request': 'password_autofill'}
        with patch.object(auth, '_chrome_dialog', side_effect=[False, biometric, biometric, False]):
            result = self.task.call('chrome_profiles', action='auth_prompt', wait_for_prompt=True)
            self.assertEqual((result['scope'], result['state']), ('chrome', 'visible'))
            cleared = self.task.call('chrome_profiles', action='auth_prompt', wait_for_verification=True)
            self.assertEqual(cleared['state'], 'no_prompt')
        self.assertEqual(self.task.run(document), original)
        self.assertEqual(self.task.run("print(js('window.presses'))").strip(), '1')
