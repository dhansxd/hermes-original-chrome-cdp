"""Stage 1. Real Chrome, native Hermes chat and Gateway, synthetic pages and model."""
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import unittest
from contextlib import closing, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil
from tests.fakes.fake_llm_provider import FakeLLMServer, Text, ToolCall, write_hermes_home
from gateway.status import get_running_pid
from hermes_cli._launchers import runtime_command
from pm.environments import project_python
from pm.paths import repo_root
from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys
from package_lifecycle import PLUGIN_ID, STATE_DIRECTORY


def stop_test_gateway(home):
    """Chat starts an on-demand Gateway. Stop only this disposable profile's processes."""
    pid = get_running_pid(home / 'gateway.pid', cleanup_stale=False)
    if pid:
        with suppress(psutil.NoSuchProcess):
            proc = psutil.Process(pid)
            if proc.environ().get('HERMES_HOME') != str(home) or '--idle-exit' not in proc.cmdline():
                raise AssertionError('Unexpected owner of disposable profile')
            proc.terminate()
            proc.wait(timeout=30)
    for proc in psutil.process_iter(['name']):
        with suppress(psutil.NoSuchProcess, psutil.AccessDenied):
            if ('python' in (proc.info['name'] or '').lower() and proc.cmdline()[1:3] == ['-m', 'browser_harness.daemon']
                    and proc.environ().get('HERMES_HOME') == str(home)):
                proc.terminate()
                proc.wait(timeout=10)


PAGES = {
    'inbox': (
        '<header data-account="shop">Shop</header>'
        '<article data-request="old"><button>Accept</button></article>'
        '<article data-request="new"><button>Accept</button></article>'
        '<article data-request="duplicate"><button>Accept</button><button>Accept</button></article>',
        {'account': {'selector': 'header', 'attribute': 'data-account'},
         'item': {'selector': 'article', 'attribute': 'data-request'}, 'control': 'button'},
        'shop', 'new'),
    'comments': (
        '<aside id="author">Author</aside>'
        '<section><div data-comment="other"><a href="/reply">Reply</a></div>'
        '<div data-comment="chosen"><a href="/reply">Reply</a></div>'
        '<div data-comment="duplicate"><a href="/reply">Reply</a><a href="/reply">Reply</a></div></section>',
        {'account': {'selector': 'aside', 'attribute': 'id'},
         'item': {'selector': 'section div', 'attribute': 'data-comment'}, 'control': 'a'},
        'author', 'chosen'),
}


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == '/favicon.ico':
            return self.send_error(404)
        if self.command != 'GET' or self.path != '/':
            self.server.effects.append(self.command)
            return self.send_error(405)
        self.server.visits += 1
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(('''<!doctype html><body data-unread="yes">
            <script>
            for (const event of ['click', 'input', 'submit']) {
                document.addEventListener(event, () => {
                    document.body.dataset.unread = 'no';
                    navigator.sendBeacon('/effect', event);
                }, true);
            }
            </script>''' + self.server.html).encode())

    do_POST = do_PUT = do_DELETE = do_GET


def browser_step(origins, baseline):
    # This test checkpoint is separate from the task’s catalog versions. The page stays read-only.
    return f'''# Inspect local test pages without clicking
import json, os, sys, time
from pathlib import Path
home = Path(os.environ['HERMES_HOME'])
assert (home / '.site-reader-test').is_file()
assert os.environ['BU_NAME'].startswith('hc-'), 'Original Chrome session hook was not used'
sys.path.insert(0, str(home / 'plugins' / {PLUGIN_ID!r}))
from package_lifecycle import STATE_DIRECTORY
data = home / 'plugin-data' / STATE_DIRECTORY
probe = data / 'test-count'
before = int(probe.read_text()) if probe.exists() else 0
if not {baseline!r}:
    from site_reader import read_site
matches = []
for origin, account, target in {origins!r}:
    goto_url(origin + '/')
    for i in range(100):
        if js('location.origin') == origin and js('document.readyState') == 'complete':
            break
        time.sleep(.05)
    assert js('location.origin') == origin
    if not {baseline!r}:
        matches.append(read_site(js, account, target))
        assert read_site(js, 'wrong', target)['status'] == 'account_mismatch'
        assert read_site(js, account, 'absent')['status'] == 'missing_target'
        assert read_site(js, account, 'duplicate')['status'] == 'ambiguous_control'
    else:
        assert js("document.querySelectorAll('button, a').length") == 4
    assert js('document.body.dataset.unread') == 'yes'
probe.write_text(str(before + 1))
print('SITE_OBSERVATION', json.dumps([before, matches], separators=(',', ':')))
'''


class LiveSiteReader(unittest.TestCase):
    def test_chat_and_two_cron_runs(self):
        self.addCleanup(verify_cleanup, window_keys(), 10)
        root = Path(__file__).resolve().parents[1]
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', root))
        baseline = source != root and not (source / 'site_reader.py').exists()
        # Resolve the installation before the peer starts its temporary profile.
        python = project_python(repo_root())
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        # A separately owned document stands in for a pre-existing window. Never inspect user tabs.
        peer_home = home / 'peer'
        self.enterContext(test_host(peer_home, source))
        peer = Task(peer_home)
        self.addCleanup(peer.end)
        identity = "print((current_tab()['targetId'], js('performance.timeOrigin')))"
        peer_document = peer.run(identity)
        (home / '.site-reader-test').touch()
        installed = home / 'plugins' / PLUGIN_ID
        installed.mkdir(parents=True)
        for src in [*source.glob('*.py'), source / 'plugin.yaml']:
            shutil.copy2(src, installed)
        shutil.copytree(source / 'skills', installed / 'skills')
        origins, expected, servers = [], [], []
        data = home / 'plugin-data' / STATE_DIRECTORY
        for name, (html, catalog, account, target) in PAGES.items():
            site = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Page))
            site.visits, site.effects, site.html = 0, [], html
            threading.Thread(target=site.serve_forever, daemon=True).start()
            self.addCleanup(site.shutdown)
            servers.append(site)
            origin = f'http://127.0.0.1:{site.server_port}'
            origins.append((origin, account, target))
            folder = data / 'sites' / name / '1'
            folder.mkdir(parents=True)
            (folder / 'manifest.json').write_text(json.dumps({
                'id': name, 'version': '1', 'format': 1, 'origins': [origin], 'catalog': catalog}))
            if not baseline:
                expected.append(dict(status='matched', package=name, version='1',
                                     account=account, target=target))

        def respond(request):
            body = request['body']
            if body['messages'][-1]['role'] == 'tool':
                return Text('Observed.')
            args = {'session': 'fixture', 'timeout_s': 60, 'code': browser_step(origins, baseline)}
            names = {tool['function']['name'] for tool in body['tools']}
            if 'browser_exec' in names:
                return ToolCall('browser_exec', args)
            return ToolCall('tool_call', {'calls': [{'name': 'browser_exec', 'arguments': args}]})

        model = self.enterContext(FakeLLMServer(respond))
        write_hermes_home(home, model.base_url, extra_config=f'''
browser:
  cloud_provider: {PLUGIN_ID}
  auto_local_for_private_urls: false
  allow_private_urls: true
plugins:
  enabled: [{PLUGIN_ID}]
platform_toolsets:
  cron: [browser, terminal]
cron:
  preflight: false
''')
        env = {key: os.environ[key] for key in ('HOME', 'PATH', 'LANG', 'TMPDIR', 'USER') if key in os.environ}
        env.update(HERMES_HOME=str(home), HERMES_INSTALL_STATE_DIR=str(home / 'install-state'),
                   NO_PROXY='127.0.0.1,localhost')
        self.addCleanup(stop_test_gateway, home)
        for args, count in [
            (['chat', '--cli', '--oneshot', '-t', 'browser,terminal', '-q',
              'Inspect the test pages read only.'], 1),
            (['cron', 'create', '--deliver', 'local', '--failure-deliver', 'local', '--repeat', '2',
              '--skill', PLUGIN_ID + ':chrome-profiles', '* * * * *', 'Inspect the test pages read only.'], 3),
        ]:
            command = runtime_command(repo_root(), args, python=python)
            result = subprocess.run(command, cwd=home, env=env, capture_output=True,
                                    text=True, timeout=150, stdin=subprocess.DEVNULL)
            self.assertEqual(result.returncode, 0, (result.stderr + result.stdout)[-1300:])
            if count == 3:
                # Each occurrence may wait up to an extra scheduler tick after becoming due.
                deadline = time.monotonic() + 300
                while len(model.main_requests()) < 6 and time.monotonic() < deadline:
                    time.sleep(1)
            requests = model.main_requests()
            self.assertEqual(len(requests), count * 2, (result.stderr + result.stdout)[-850:])
            for index in range(count):
                body = requests[index * 2 + 1]
                receipt = next(m['content'] for m in reversed(body['messages']) if m['role'] == 'tool')
                self.assertIn('SITE_OBSERVATION', receipt, str(receipt)[-600:])
                # Hermes encloses the JSON tool receipt in an untrusted_tool_result tag.
                response, _ = json.JSONDecoder().raw_decode(receipt[receipt.index('{'):])
                observed = json.loads(response['output'].split('SITE_OBSERVATION ', 1)[1])
                self.assertEqual(observed, [index, expected])
            self.assertEqual([s.visits for s in servers], [count, count])
            self.assertEqual([s.effects for s in servers], [[], []])
            self.assertEqual(peer.run(identity), peer_document)
            print('SITE_READER_OK', args[0], count, 'baseline' if baseline else 'candidate', flush=True)
        with closing(sqlite3.connect(f'file:{home}/state.db?mode=ro', uri=True)) as db:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                ended = db.execute("SELECT count(DISTINCT id) FROM sessions WHERE source='cron' "
                                   "AND ended_at IS NOT NULL").fetchone()[0]
                if ended == 2:
                    break
                time.sleep(.2)
            self.assertEqual(ended, 2)
            receipts = db.execute("SELECT s.source, m.tool_name, m.content FROM sessions s "
                                  "JOIN messages m ON m.session_id=s.id WHERE m.role='tool' "
                                  "ORDER BY m.id").fetchall()
            self.assertEqual([row[0] for row in receipts], ['oneshot', 'cron', 'cron'])
            for _, name, content in receipts:
                self.assertEqual(name, 'browser_exec')
                self.assertIn('SITE_OBSERVATION', content)
            skill = 'chrome-profiles' if baseline else 'read_site(js, account_id, item_id)'
            self.assertEqual(db.execute("SELECT COUNT(DISTINCT s.id) FROM sessions s "
                                        "JOIN messages m ON m.session_id=s.id WHERE s.source='cron' "
                                        "AND m.role='user' AND instr(m.content, ?)>0", (skill,)).fetchone()[0], 2)
