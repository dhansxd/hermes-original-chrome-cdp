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
        self.setup = f"""import sys
sys.path.insert(0, {str(source)!r})
from chrome_captcha import captcha_status
target = current_tab()['targetId']
def observe(wait=False):
    return captcha_status(js, current_tab, target, wait_for_change=wait)['state']
"""

    def test_captcha_on_original_tab_then_late_system_dialog(self):
        document = "print(current_tab()['targetId'], js('performance.timeOrigin'))"
        original = self.task.run(document)
        observed = self.task.call('chrome_profiles', action='auth_prompt')
        self.assertEqual(observed['scope'], 'chrome')
        self.assertIn(observed['state'], ('visible', 'no_prompt'))
        print('MACOS_INSPECTION', observed['state'], flush=True)
        self.task.run(self.setup + """
js('''document.body.innerHTML = `
    <label><input id="normal" type="checkbox">Subscribe</label>
    <div hidden><iframe title="reCAPTCHA"></iframe></div>
    <iframe style="opacity:0" title="hCaptcha"></iframe>
    <div aria-hidden="true"><input type="checkbox" aria-label="CAPTCHA"></div>
    <div class="cf-turnstile" style="position:fixed;left:-300px;width:250px;height:80px"></div>
`''')
assert observe() == 'no_prompt'
js('''document.body.innerHTML = '<button>Verify you are human</button><input name="captcha" hidden>' ''')
assert observe() == 'visible'
js("document.querySelector('input').hidden = false")
assert observe() == 'user_action_required'
js('''document.body.innerHTML = '<label><input id="normal" type="checkbox">Subscribe</label>' ''')
js('''document.body.insertAdjacentHTML('afterbegin',
    '<label><input id="check" type="checkbox">Saya bukan robot</label>');
    window.presses = 0;
    document.querySelector('#check').addEventListener('change', () => window.presses++);
''')
assert observe() == 'visible'
js("document.querySelector('#check').click()")
assert observe() == 'checked'
js('''document.body.insertAdjacentHTML('afterbegin',
    '<iframe title="reCAPTCHA challenge" srcdoc="test"></iframe>')''')
result = observe()
assert result == 'user_action_required', result
js("setTimeout(() => document.querySelector('iframe').remove(), 1000); true")
result = observe(True)
assert result == 'checked', result
assert js('window.presses') == 1
assert not js("document.querySelector('#normal').checked")
""")
        plugin = sys.modules[type(self.provider).__module__]
        auth = sys.modules[plugin.auth_prompt.__module__]
        biometric = {'request': 'password_autofill', 'touch_only': True}
        with patch.object(auth, '_chrome_dialog', side_effect=[False, biometric, biometric, False]):
            result = self.task.call('chrome_profiles', action='auth_prompt', wait_for_prompt=True)
            self.assertEqual((result['scope'], result['state'], result['method']), ('chrome', 'visible', 'touch_id'))
            cleared = self.task.call('chrome_profiles', action='auth_prompt', wait_for_verification=True)
            self.assertEqual(cleared['state'], 'no_prompt')
        self.assertEqual(self.task.run(document), original)
        self.assertEqual(self.task.run("print(js('window.presses'))").strip(), '1')

    def test_widget_frames_and_tab_change(self):
        self.task.run(self.setup + """
for source, expected in [
    ('https://www.google.com/recaptcha/api2/anchor', 'visible'),
    ('https://www.google.com/recaptcha/enterprise/bframe', 'user_action_required'),
    ('https://newassets.hcaptcha.com/captcha/test#frame=challenge', 'user_action_required'),
    ('https://challenges.cloudflare.com/cdn-cgi/challenge-platform/h/g/turnstile/test', 'visible'),
    ('https://example.com/recaptcha/api2/anchor', 'no_prompt'),
]:
    # srcdoc keeps the fixture local and prevents loading the frame URL.
    js(f'''document.body.innerHTML = '<iframe srcdoc="local" src="{source}"></iframe>' ''')
    assert observe() == expected, source
js('''document.body.innerHTML = '<iframe title="Widget containing checkbox for hCaptcha security challenge"></iframe>' ''')
assert observe() == 'visible'
new_tab()
try:
    observe()
except ValueError:
    pass
else:
    raise AssertionError('The original target was lost')
switch_tab(target)
assert observe() == 'visible'
""")
