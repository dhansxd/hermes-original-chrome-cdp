"""Exercise registration and native vault sign-in on a loopback fixture."""
import base64
import os
import secrets
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import hermes_yaml as yaml
from agent.vault_backends import unlock
from agent.vault_store import get_vault_store, totp_now

from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys


ACCOUNT = 'tester@example.invalid'


class Portal(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def page(self, html):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(html.encode())

    def do_GET(self):
        if self.path == '/join':
            # Simulate a manager offering a new credential on focus. The
            # browser task only sees whether the two controls are populated.
            return self.page('''<form id="signin" method="post" action="/login">
                <input type="email" name="email" autocomplete="username" required>
                <input type="password" name="password" autocomplete="current-password" required>
                <button>Sign in</button></form>
                <form id="join" method="post" action="/register">
                <input name="display" required>
                <input type="email" name="email" autocomplete="email" required>
                <input type="password" name="password" autocomplete="new-password" required>
                <input type="password" name="confirm" autocomplete="new-password" required>
                <button>Register</button></form>
                <script>
                const fields = document.querySelector('#join').elements;
                fields.password.onfocus = () => {
                    if (fields.email.validity.valid && fields.display.validity.valid)
                        fields.password.value = fields.confirm.value = crypto.randomUUID();
                };
                </script>''')
        if self.path == '/identify':
            return self.page('''<form method="post" action="/identify">
                <input type="email" name="email" autocomplete="username" required>
                <button id="next">Next</button></form>''')
        if self.path != '/' or self.server.stage != 'out':
            return self.send_error(404)
        self.page('''<form method="post" action="/login">
            <input type="email" name="email" autocomplete="username" required>
            <input type="password" name="password" autocomplete="current-password" required>
            <button id="login">Sign in</button></form>''')

    def do_POST(self):
        site = self.server
        values = parse_qs(self.rfile.read(int(self.headers['Content-Length'])).decode())
        if self.path == '/register' and site.stage == 'out':
            if (values.get('email') == [ACCOUNT] and values.get('display') == ['Test Member']
                    and values.get('password') and values['password'] == values.get('confirm')
                    and values['password'] != [site.password]):
                site.stage = 'registered'
                site.receipt = secrets.token_hex(12)
                return self.page(f'<p id="registered">{site.receipt}</p>')
        elif self.path == '/identify' and site.stage == 'out' and values.get('email') == [ACCOUNT]:
            site.stage = 'identified'
            return self.page('''<form method="post" action="/login">
                <input type="password" name="password" autocomplete="current-password" required>
                <button id="login">Sign in</button></form>''')
        elif self.path == '/login' and site.stage in ('out', 'identified'):
            if ((site.stage == 'identified' or values.get('email') == [ACCOUNT])
                    and values.get('password') == [site.password]):
                site.stage = 'challenge'
                if site.email_code:
                    boxes = '<input name="otp" autocomplete="one-time-code" maxlength="1" required>' * 6
                    return self.page(f'''<form id="challenge" method="post" action="/verify"
                            oninput="if (this.checkValidity()) this.requestSubmit()">
                        Enter the code we emailed you. {boxes}</form>''')
                return self.page('''<form method="post" action="/verify">
                    <input name="otp" autocomplete="one-time-code" required>
                    <button id="verify">Verify</button></form>''')
        elif self.path == '/verify' and site.stage == 'challenge':
            now = time.time()
            if site.email_code:
                accepted = values.get('otp') == list(site.email_code)
            else:
                accepted = any(values.get('otp') == [totp_now(site.key, at=t)] for t in (now, now - 30))
            if accepted:
                site.stage = 'in'
                site.receipt = secrets.token_hex(12)
                return self.page(f'''<p id="result">{ACCOUNT} {site.receipt}</p>
                    <form method="post" action="/logout"><button id="logout">Log out</button></form>''')
        elif self.path == '/logout' and site.stage == 'in':
            site.stage = 'out'
            return self.page('<p id="out">Signed out</p>')
        self.send_error(403)


class SavedLogin(unittest.TestCase):
    def setUp(self):
        self.addCleanup(verify_cleanup, window_keys(), 8)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'home'
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        self.enterContext(test_host(self.home, source))
        config = self.home / 'config.yaml'
        settings = yaml.safe_load(config.read_text())
        settings['browser']['allow_private_urls'] = True
        config.write_text(yaml.safe_dump(settings))

        self.site = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Portal))
        self.site.stage = 'out'
        self.site.email_code = None
        self.site.password = secrets.token_urlsafe(24)
        self.site.key = base64.b32encode(secrets.token_bytes(20)).decode()
        self.host = f'127.0.0.1:{self.site.server_port}'
        self.origin = f'http://{self.host}'
        threading.Thread(target=self.site.serve_forever, daemon=True).start()
        self.addCleanup(self.site.shutdown)

        self.vault = get_vault_store()
        self.assertEqual(self.vault._base.resolve(), self.home / 'vault')
        self.assertFalse(self.vault.has_items())
        self.login = {'identifier_type': 'email', 'identifier': ACCOUNT, 'password': self.site.password}

    def open_form(self, task):
        task.run(f"goto_url({self.origin!r}); assert wait_for_element('#login', timeout=10)")

    def login_handle(self, task):
        items = task.call('browser_vault', action='list')['items']
        handle, = [item['handle'] for item in items
                   if item.get('origin') == self.origin and item.get('identifier') == ACCOUNT]
        return handle

    def submit_login(self, task, handle=None):
        handle = handle or self.login_handle(task)
        task.call('browser_vault', action='fill', handle=handle)
        task.run("""js("document.querySelector('#login').click()")
assert wait_for_element('form[action="/verify"]', timeout=10)""")
        return handle

    def assert_signed_in(self, task):
        result = task.run("""assert wait_for_element('#logout', timeout=10)
print(js("document.querySelector('#result').textContent"))""")
        self.assertEqual(self.site.stage, 'in')
        self.assertEqual(result.strip(), f'{ACCOUNT} {self.site.receipt}')

    def test_email_code_with_a_saved_authenticator_key(self):
        self.site.email_code = f'0{secrets.randbelow(100000):05d}'
        self.vault.add_item('login', 'Test portal', {**self.login, 'otp_secret': self.site.key},
                            origin=self.origin)
        prompts = []
        self.addCleanup(unlock.set_code_prompt_callback, unlock.get_code_prompt_callback())

        def request_code(site, _):
            prompts.append(site)
            return self.site.email_code

        unlock.set_code_prompt_callback(request_code)
        task = Task(self.home)
        self.addCleanup(task.end)
        self.open_form(task)
        self.submit_login(task)
        # The page asks for email, even though this login also has a TOTP key.
        code = task.call('browser_vault', action='enter_code')
        self.assertEqual(code['source'], 'user')
        self.assertEqual(prompts, [self.host])
        self.assertEqual(code['filled_fields'], 6)
        self.assert_signed_in(task)

    def test_first_login_with_save_requested_and_interactive_prompts(self):
        prompts = []

        def request_login(origin, host):
            prompts.append(('login', origin))
            return self.login.copy()

        def request_code(site, _):
            prompts.append(('code', site))
            return totp_now(self.site.key)

        self.addCleanup(unlock.set_unlock_prompt_callback, unlock.get_unlock_prompt_callback())
        self.addCleanup(unlock.set_save_login_prompt_callback, unlock.get_save_login_prompt_callback())
        self.addCleanup(unlock.set_code_prompt_callback, unlock.get_code_prompt_callback())
        unlock.set_unlock_prompt_callback(lambda *_: self.fail('unexpected unlock'))
        unlock.set_save_login_prompt_callback(request_login)
        unlock.set_code_prompt_callback(request_code)

        task = Task(self.home)
        self.addCleanup(task.end)
        task.run(f"goto_url('{self.origin}/identify'); assert wait_for_element('#next', timeout=10)")
        self.assertFalse(task.call('browser_vault', action='list')['items'])
        saved = task.call('browser_vault', action='save_login')
        self.assertEqual(saved['origin'], self.origin)
        self.assertTrue(saved['fill']['success'])
        self.assertTrue(saved['fill']['identifier_filled'])
        self.assertEqual(saved['fill']['filled_fields'], 1)
        task.run("""js("document.querySelector('#next').click()")
assert wait_for_element('#login', timeout=10)""")
        handle = self.submit_login(task, saved['handle'])
        code = task.call('browser_vault', action='enter_code', handle=handle)
        self.assertEqual(code['source'], 'user')
        task.run("""js("document.querySelector('#verify').click()")""")
        self.assert_signed_in(task)
        self.assertEqual(prompts, [('login', self.origin), ('code', self.host)])
        self.assertEqual(self.login_handle(task), handle)

    def test_registration_leaves_adjacent_login_untouched(self):
        self.vault.add_item('login', 'Test portal', self.login, origin=self.origin)
        task = Task(self.home)
        self.addCleanup(task.end)
        task.run(f"goto_url('{self.origin}/join'); assert wait_for_element('#join', timeout=10)")
        result = task.run(f"""fill_input('#join [name=display]', 'Test Member')
fill_input('#join [name=email]', {ACCOUNT!r})
assert js("document.querySelector('#join').matches(':invalid')")
rect = js("document.querySelector('#join [name=password]').getBoundingClientRect().toJSON()")
click_at_xy(rect['x'] + 8, rect['y'] + 8)
assert wait_for_element('#join:valid', timeout=5)
assert js("Array.from(document.querySelectorAll('#signin input')).every(e => !e.value)")
js("document.querySelector('#join button').click()")
assert wait_for_element('#registered', timeout=10)
print(js("document.querySelector('#registered').textContent"))""")
        self.assertEqual(self.site.stage, 'registered')
        self.assertEqual(result.strip(), self.site.receipt)
        self.assertEqual(len(task.call('browser_vault', action='list')['items']), 1)

    def test_split_login_reuses_handle_on_password_step(self):
        self.vault.add_item('login', 'Test portal', self.login, origin=self.origin)
        task = Task(self.home)
        self.addCleanup(task.end)
        task.run(f"goto_url('{self.origin}/identify'); assert wait_for_element('#next', timeout=10)")
        handle = self.login_handle(task)
        task.call('browser_vault', action='fill', handle=handle)
        task.run("""js("document.querySelector('#next').click()")
assert wait_for_element('#login', timeout=10)""")
        self.assertEqual(self.site.stage, 'identified')
        self.submit_login(task, handle)
        self.assertEqual(self.site.stage, 'challenge')

    def test_missing_login_and_missing_key_without_interactive_prompts(self):
        task = Task(self.home)
        self.addCleanup(task.end)
        self.open_form(task)
        save = task.call('browser_vault', action='save_login', expect_success=False)
        self.assertEqual(save.get('error_type'), 'prompt_unavailable')
        self.assertFalse(self.vault.has_items())
        self.vault.add_item('login', 'Test portal', self.login, origin=self.origin)
        handle = self.submit_login(task)
        code = task.call('browser_vault', action='enter_code', handle=handle, expect_success=False)
        self.assertEqual(code.get('error_type'), 'prompt_unavailable')
        self.assertEqual(self.site.stage, 'challenge')

    def test_new_task_uses_saved_login_and_totp_after_logout(self):
        self.vault.add_item('login', 'Test portal', {**self.login, 'otp_secret': self.site.key},
                            origin=self.origin)
        receipts = set()
        for _ in range(2):
            task = Task(self.home)
            try:
                self.open_form(task)
                handle = self.submit_login(task)
                code = task.call('browser_vault', action='enter_code', handle=handle)
                self.assertNotEqual(code['source'], 'user')
                task.run("""js("document.querySelector('#verify').click()")""")
                self.assert_signed_in(task)
                receipts.add(self.site.receipt)
                task.run("""js("document.querySelector('#logout').click()")
assert wait_for_element('#out', timeout=10)""")
                self.assertEqual(self.site.stage, 'out')
            finally:
                task.end()
        self.assertEqual(len(receipts), 2)
