"""Exercise native vault sign-in across two Chrome tasks on a loopback fixture."""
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

import yaml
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
        if self.path != '/' or self.server.stage != 'out':
            return self.send_error(404)
        self.page('''<form method="post" action="/login">
            <input type="email" name="email" autocomplete="username" required>
            <input type="password" name="password" autocomplete="current-password" required>
            <button id="login">Sign in</button></form>''')

    def do_POST(self):
        site = self.server
        values = parse_qs(self.rfile.read(int(self.headers['Content-Length'])).decode())
        if self.path == '/login' and site.stage == 'out':
            if values.get('email') == [ACCOUNT] and values.get('password') == [site.password]:
                site.stage = 'challenge'
                return self.page('''<form method="post" action="/verify">
                    <input name="otp" autocomplete="one-time-code" required>
                    <button id="verify">Verify</button></form>''')
        elif self.path == '/verify' and site.stage == 'challenge':
            now = time.time()
            if any(values.get('otp') == [totp_now(site.key, at=t)] for t in (now, now - 30)):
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
        self.site.password = secrets.token_urlsafe(24)
        self.site.key = base64.b32encode(secrets.token_bytes(20)).decode()
        self.origin = f'http://127.0.0.1:{self.site.server_port}'
        threading.Thread(target=self.site.serve_forever, daemon=True).start()
        self.addCleanup(self.site.shutdown)

        self.vault = get_vault_store()
        self.assertEqual(self.vault._base.resolve(), self.home / 'vault')
        self.assertFalse(self.vault.has_items())
        self.login = {'identifier_type': 'email', 'identifier': ACCOUNT, 'password': self.site.password}

    def open_form(self, task):
        task.run(f"goto_url({self.origin!r}); assert wait_for_element('#login', timeout=10)")

    def submit_login(self, task):
        items = task.call('browser_vault', action='list')['items']
        handle, = [item['handle'] for item in items
                   if item.get('origin') == self.origin and item.get('identifier') == ACCOUNT]
        task.call('browser_vault', action='fill', handle=handle)
        task.run("""js("document.querySelector('#login').click()")
assert wait_for_element('#verify', timeout=10)""")
        return handle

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
                result = task.run("""js("document.querySelector('#verify').click()")
assert wait_for_element('#logout', timeout=10)
print(js("document.querySelector('#result').textContent"))""")
                self.assertEqual(result.strip(), f'{ACCOUNT} {self.site.receipt}')
                receipts.add(self.site.receipt)
                task.run("""js("document.querySelector('#logout').click()")
assert wait_for_element('#out', timeout=10)""")
                self.assertEqual(self.site.stage, 'out')
            finally:
                task.end()
        self.assertEqual(len(receipts), 2)
