"""Stage 3. Exercise Hermes's scheduler and original Chrome in a disposable profile."""
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time
import unittest
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
from statistics import median

from agent.model_metadata import estimate_request_tokens_rough
from tests.fakes.fake_llm_provider import FakeLLMServer, Text, ToolCall, write_hermes_home
from pm.environments import project_python
from pm.paths import repo_root
from live_site_reader import Page, stop_test_gateway
from native_windows import verify_cleanup, window_keys
from package_lifecycle import PLUGIN_ID, STATE_DIRECTORY


class Feed(Page):
    def do_GET(self):
        if self.path not in ('/list', '/list?p=2'):
            return super().do_GET()
        site = self.server
        if self.path == '/list':
            site.samples.append((time.time(), window_keys()))
        # The second page overlaps the first by one row. Old history stays at the end.
        def row(number, own=False):
            author = 'shop' if own else 'private-author'
            return (f'<{site.tag} data-parent="p" data-id="e{number}" data-author="{author}">'
                    f'private-body-canary<button>Control</button></{site.tag}>')

        newest = site.cycle // 2
        if self.path == '/list':
            rows = row('own', True) + row(newest)
            footer = '<a rel="next" href="/list?p=2">Older</a>'
        else:
            rows = ''.join(row(i) for i in range(newest, -1, -1))
            footer = '<footer>End</footer>'
        site.html = '<header data-user="shop">Test</header>' + rows + footer
        self.path = '/'
        super().do_GET()


DRIVER_SETUP = """
import os, sys, time, json
from pathlib import Path
assert (Path(os.environ['HERMES_HOME']) / '.observation-test').exists()
from cron.jobs import create_job, list_jobs, trigger_job, get_job
from cron.executions import list_executions
from cron.scheduler import tick
from hermes_cli.plugins import get_plugin_manager
from tools.registry import discover_builtin_tools
discover_builtin_tools()
get_plugin_manager().discover_and_load()
"""

DRIVER = DRIVER_SETUP + """start, stop = map(int, sys.argv[1:])
if start == 0:
    job = create_job('Observe the two local test lists read only.', '0 0 * * *',
                     name='local observation', deliver='local', failure_deliver='local',
                     skill='original-chrome-default:chrome-profiles', timezone='Asia/Jakarta',
                     enabled_toolsets=['browser', 'terminal'])
else:
    job, = list_jobs()
for i in range(start, stop):
    fire = trigger_job(job['id'])
    before = time.time()
    assert tick(verbose=False, sync=True) == 1
    after = time.time()
    info = get_job(job['id'])
    assert info['last_status'] == 'ok', str(info.get('last_error'))[:350]
    from datetime import datetime
    due = datetime.fromisoformat(fire['next_run_at']).timestamp()
    print('CYCLE', i, due, before, after, flush=True)
import hashlib, sqlite3
def identity(key):
    return hashlib.sha256(json.dumps([key]).encode()).hexdigest()
db = sqlite3.connect(next((Path(os.environ['HERMES_HOME']) / 'plugin-data').glob('*/observations.sqlite3')))
actual = set(db.execute('SELECT job, occurrence, scheduled FROM runs'))
expected = {(identity(row['job_id']), identity(row['id']), row['scheduled_instant'])
            for row in list_executions(job_id=job['id'])}
assert actual == expected, (len(actual), len(expected), len(actual & expected))
db.close()
"""


def step(origins, start):
    return f"""
import json, os, sys, time
from pathlib import Path
home = Path(os.environ['HERMES_HOME'])
assert (home / '.observation-test').is_file() and os.environ['BU_NAME'].startswith('hc-')
sys.path.insert(0, str(home / 'plugins' / {PLUGIN_ID!r}))
from site_packages import install_site
from site_observer import observe_site

def visit(url):
    goto_url(url)
    for _ in range(100):
        if js('location.href') == url and js('document.readyState') == 'complete':
            assert js('document.body.dataset.unread') == 'yes'
            return
        time.sleep(.05)
    raise AssertionError('fixture not ready')

results = []
origins = {origins!r}
if {start!r}:
    for package in origins:
        install_site(js, home / (package + '.json'))
for package, origin in origins.items():
    visit(origin + '/list')
    results.append(observe_site(js, visit, package, 'shop', start={start!r}))
    assert js('document.body.dataset.unread') == 'yes'
print('OBSERVED', json.dumps(results))
"""


class LiveSiteObserver(unittest.TestCase):
    def test_scheduled_lists(self):
        before = window_keys()
        self.addCleanup(verify_cleanup, before, 10)
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        (home / '.observation-test').touch()
        root = Path(__file__).resolve().parents[1]
        installed = home / 'plugins' / PLUGIN_ID
        installed.mkdir(parents=True)
        for source in [*root.glob('*.py'), root / 'plugin.yaml']:
            shutil.copy2(source, installed)
        shutil.copytree(root / 'skills', installed / 'skills')
        servers, origins = [], {}
        for name, kind, tag in [('inbox', 'dm', 'article'), ('comments', 'comment', 'section')]:
            site = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Feed))
            site.tag, site.visits, site.effects, site.samples = tag, 0, [], []
            threading.Thread(target=site.serve_forever, daemon=True).start()
            self.addCleanup(site.shutdown)
            servers.append(site)
            origins[name] = f'http://127.0.0.1:{site.server_port}'
            (home / (name + '.json')).write_text(json.dumps({
                'format': 1, 'id': name, 'version': '1', 'origins': [origins[name]], 'paths': ['/list'],
                'catalog': {'account': {'selector': 'header', 'attribute': 'data-user'},
                            'item': {'selector': tag, 'attribute': 'data-id'}, 'control': 'button'},
                'observation': {'kind': kind, 'parent': 'data-parent', 'author': 'data-author',
                                'next': 'a[rel=next]', 'end': 'footer'}}))
        receipts = []

        def respond(request):
            body = request['body']
            if body['messages'][-1]['role'] == 'tool':
                receipt = body['messages'][-1]['content']
                receipts.append(receipt)
                return Text('Observed.')
            for server in servers:
                server.cycle = len(receipts)
            args = dict(session='site-observe', timeout_s=60, code=step(origins, not receipts))
            if 'browser_exec' in {t['function']['name'] for t in body['tools']}:
                return ToolCall('browser_exec', args)
            return ToolCall('tool_call', {'calls': [{'name': 'browser_exec', 'arguments': args}]})

        def estimate(body):
            return estimate_request_tokens_rough(body['messages'], tools=body.get('tools'))

        model = self.enterContext(FakeLLMServer(respond, prompt_tokens_fn=estimate))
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
                   NO_PROXY='127.0.0.1,localhost', PYTHONPATH=str(repo_root()))
        self.addCleanup(stop_test_gateway, home)
        metrics = []
        for start, stop in [(0, 1), (1, 11), (11, 21)]:
            result = subprocess.run([str(project_python(repo_root())), '-c', DRIVER, str(start), str(stop)],
                                    cwd=home, env=env, text=True, stdin=subprocess.DEVNULL,
                                    capture_output=True, timeout=330)
            self.assertEqual(result.returncode, 0, (result.stdout + result.stderr)[-950:])
            self.assertEqual(len(receipts), stop, result.stderr[-380:])
            self.assertEqual(len(model.main_requests()), stop * 2)
            for line in result.stdout.splitlines():
                if line.startswith('CYCLE '):
                    _, index, due, dispatch, finish = line.split()
                    metrics.append((int(index), float(due), float(dispatch), float(finish)))
            for i in range(start, stop):
                receipt = receipts[i]
                self.assertIn('OBSERVED', receipt, receipt[-400:])
                response, _ = json.JSONDecoder().raw_decode(receipt[receipt.index('{'):])
                observed = json.loads(response['output'].split('OBSERVED ', 1)[1])
                self.assertEqual(len(observed), 2)
                for name, item in zip(origins, observed):
                    self.assertEqual(item['status'], 'baseline' if not i else 'ok', item)
                    self.assertEqual((item['package'], item['new'], item['duplicates'], item['pages']),
                                     (name, int(i > 0 and i % 2 == 0), 1, 2))
            verify_cleanup(before, 10)
            print('CYCLES_OK', start, stop, flush=True)
        self.assertEqual(len(metrics), 21)
        for site in servers:
            self.assertEqual((site.visits, site.effects), (42, []))
            self.assertEqual(len(site.samples), 21)
        for i, due, dispatch, finish in metrics:
            first, windows = servers[0].samples[i]
            self.assertEqual(len(windows - before), 1)
            self.assertEqual(windows, servers[1].samples[i][1])
            self.assertTrue(before.issubset(windows))
        with closing(sqlite3.connect(home / 'plugin-data' / STATE_DIRECTORY / 'observations.sqlite3')) as db:
            self.assertEqual(db.execute('SELECT count(DISTINCT job), count(DISTINCT occurrence) FROM runs').fetchone(), (1, 21))
            self.assertEqual(db.execute('SELECT count(*) FROM reports').fetchone()[0], 42)
            self.assertEqual(dict(db.execute('SELECT state, count(*) FROM events GROUP BY state')), {'baseline': 4, 'new': 20})
        with closing(sqlite3.connect(home / 'state.db')) as db:
            tokens = db.execute("SELECT input_tokens,output_tokens FROM sessions WHERE source='cron' ORDER BY started_at").fetchall()
            self.assertEqual(len(tokens), 21)
            self.assertEqual(db.execute("SELECT count(*) FROM messages WHERE role='tool' AND tool_name='browser_exec'").fetchone()[0], 21)
            for marker in ['private-author', 'private-body-canary']:
                self.assertFalse(db.execute('SELECT 1 FROM messages WHERE instr(content, ?)>0', (marker,)).fetchone())
                self.assertNotIn(marker, json.dumps(model.main_requests()))
        for label, group in [('empty', metrics[1::2]), ('populated', metrics[2::2])]:
            self.assertEqual(len(group), 10)
            duration = [end - dispatch for i, due, dispatch, end in group]
            delay = [servers[0].samples[i][0] - due for i, due, dispatch, end in group]
            print(label, 'seconds median/p95', round(median(duration), 3), round(max(duration), 3),
                  'due to first page', round(median(delay), 3), round(max(delay), 3),
                  'input estimate median/p95', median(tokens[i][0] for i, *_ in group),
                  max(tokens[i][0] for i, *_ in group),
                  'fake model output', sorted({tokens[i][1] for i, *_ in group}), flush=True)
