"""F2. Real cron and browser_exec, two disposable jobs, one synthetic list."""
import json
import sqlite3
import shutil
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from pm.paths import repo_root
from tests.fakes.fake_llm_provider import Text, ToolCall
from live_site_actions import ActionFixture, PLUGIN_ID
from live_site_observer import DRIVER_SETUP


SETUP = """from hermes_agent.compat import install
install()
""" + DRIVER_SETUP + """
home = Path(os.environ['HERMES_HOME'])
scripts = home / 'scripts'
scripts.mkdir(exist_ok=True)
plugin = home / 'plugins' / 'original-chrome-default'
sys.path.insert(0, str(plugin))
def create(script):
    return create_job(None, '0 0 1 1 *', name=script, script=script, no_agent=True,
                      interpreter=sys.executable, deliver='local', failure_deliver='local')
def fire(job):
    trigger_job(job['id'])
    assert tick(verbose=False, sync=True) == 1
    info = get_job(job['id'])
    assert info['last_status'] == 'ok', str(info.get('last_error'))[-650:]
"""

PROBE = """
import json, os, sys, time
from pathlib import Path
home = Path(os.environ['HERMES_HOME'])
assert (home / '.observation-test').is_file()
sys.path.insert(0, str(home / 'plugins' / 'original-chrome-default'))
from site_packages import install_site
from site_observer import observe_site
from site_reader import read_site
url = (home / 'origin').read_text() + '/dm'
goto_url(url)
for _ in range(100):
    if js('location.href') == url and js('document.readyState') == 'complete':
        break
    time.sleep(.05)
install_site(js, home / 'dm.json')
lookup = read_site(js, 'shop', 'one')
scan = observe_site(js, None, 'dm', 'shop', start=True)
print('PROBE', lookup['status'], scan['status'])
"""


class LiveNoAgent(ActionFixture):
    def setUp(self):
        self.rows = ['one']
        self.owner = 'shop'
        self.visits = 0
        self.redirect = False
        fixture = self

        class ListPage(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path == '/wait':
                    for _ in range(300):
                        if not (fixture.home / 'hold').exists():
                            break
                        time.sleep(.05)
                    self.send_response(204)
                    self.end_headers()
                    return
                if self.path != '/dm':
                    return self.send_error(404)
                fixture.visits += 1
                if fixture.redirect:
                    self.send_response(302)
                    self.send_header('Location', '/changed')
                    self.end_headers()
                    return
                rows = ''.join(f'<article data-parent="p" data-id="{item}" data-author="peer">'
                               'private-body-canary<button>Control</button></article>' for item in fixture.rows)
                self.send_response(200)
                self.send_header('Content-Type', 'text/html')
                self.end_headers()
                hold = '<img src="/wait">' if (fixture.home / 'hold').exists() else ''
                page = f'<header data-id="{fixture.owner}">Shop</header>{rows}<footer>End</footer>{hold}'
                self.wfile.write(page.encode())

        self.handler = ListPage
        super().setUp()
        host = Path(__file__).resolve().parents[1] / 'scripts' / 'site_monitor_host.py'
        if host.exists():
            scripts = self.home / 'plugins' / PLUGIN_ID / 'scripts'
            scripts.mkdir()
            shutil.copy2(host, scripts)

    def test_host_and_bare_script(self):
        receipts = []

        def respond(request):
            body = request['body']
            if body['messages'][-1]['role'] == 'tool':
                receipts.append(body['messages'][-1]['content'])
                return Text('Observed.')
            args = dict(code=PROBE, session='site-observe', timeout_s=60)
            if any(t['function']['name'] == 'browser_exec' for t in body['tools']):
                return ToolCall('browser_exec', args)
            return ToolCall('tool_call', {'calls': [{'name': 'browser_exec', 'arguments': args}]})

        model = self.model(respond)
        scripts = self.home / 'scripts'
        scripts.mkdir(exist_ok=True)
        probe = f"""import sys
sys.path[:0] = {[str(repo_root()), str(Path(__file__).resolve().parent)]!r}
""" + SETUP + f"""
from cron.execution_identity import current_cron_execution
from native_host import Task
assert current_cron_execution() is None
task = Task(home)
try:
    receipt = task.call('browser_exec', session='site-observe', code={PROBE!r}, timeout_s=60)
    (home / 'probe').write_text(receipt['output'])
finally:
    task.end()
"""
        (scripts / 'probe.py').write_text(probe)
        self.driver(SETUP + "fire(create('probe.py'))")
        self.assertIn('PROBE matched missing_state', (self.home / 'probe').read_text())
        self.assertFalse(model.main_requests() or model.aux_requests())
        self.driver(SETUP + """
fire(create_job('Observe the local test list.', '0 0 1 1 *', deliver='local', failure_deliver='local',
                skill='original-chrome-default:chrome-profiles', enabled_toolsets=['browser', 'terminal']))
""")
        self.assertEqual(len(receipts), 1)
        self.assertIn('PROBE matched baseline', receipts[0], str(receipts[0])[-400:])

    def test_monitor_survives_restart_and_counts_once(self):
        model = self.model(lambda request: Text('Unexpected model call.'))
        self.driver(SETUP + BIND + "fire(create(script))")
        self.rows.insert(0, 'two')
        self.owner = 'peer'
        self.driver(SETUP + "job, = list_jobs()\nfire(job)")
        self.owner = 'shop'
        self.driver(SETUP + "job, = list_jobs()\nfire(job)\nfire(job)")
        self.assertEqual(self.visits, 4)
        self.assertFalse(model.main_requests() or model.aux_requests())
        self.assertFalse(list(self.home.rglob('observations.sqlite3')))
        ledger = next(self.home.rglob('monitors.sqlite3'))
        with closing(sqlite3.connect(ledger)) as db:
            stats = [json.loads(row[0]) for row in db.execute('SELECT summary FROM scans ORDER BY rowid')]
        self.assertEqual([(s['status'], s['new']) for s in stats],
                         [('baseline', 0), ('partial', 0), ('ok', 1), ('ok', 0)])
        self.assertEqual(stats[1]['reasons']['account_mismatch'], 1)
        self.assertNotIn(b'private-body-canary', ledger.read_bytes())

    def test_paused_disabled_and_removed(self):
        model = self.model(lambda request: Text('Unexpected model call.'))
        self.driver(SETUP + BIND + """
import shutil
from cron.jobs import pause_job, resume_job
from site_packages import disable_site, _change
job = create(script)
trigger_job(job['id'])
pause_job(job['id'])
assert tick(verbose=False, sync=True) == 0
disable_site('dm')
resume_job(job['id'])
fire(job)
# F3 will supply the public removal API. Here remove the package in this disposable home.
with _change() as (root, index):
    del index['versions']['dm']
    shutil.rmtree(root / 'dm')
install_site(lambda selector: True, home / 'dm.json')
fire(job)
""")
        self.assertEqual(self.visits, 0)
        self.assertFalse(model.main_requests() or model.aux_requests())
        self.assertFalse(list(self.home.rglob('monitors.sqlite3')))

    def test_script_failure_closes_the_window(self):
        self.redirect = True
        model = self.model(lambda request: Text('Unexpected model call.'))
        self.driver(SETUP + BIND + """
job = create(script)
trigger_job(job['id'])
assert tick(verbose=False, sync=True) == 1
assert get_job(job['id'])['last_status'] == 'error'
""")
        self.assertEqual(self.visits, 1)
        self.assertFalse(model.main_requests() or model.aux_requests())
        self.assertFalse(list(self.home.rglob('monitors.sqlite3')))

    def test_interrupted_monitor_preserves_peer(self):
        model = self.model(lambda request: Text('Unexpected model call.'))
        self.driver(SETUP + BIND + INTERRUPT)
        self.assertFalse(model.main_requests() or model.aux_requests())
        self.assertFalse(list(self.home.glob('plugin-data/*/monitor-windows/*/*')))

    def test_late_and_repeated_fires_have_no_script_occurrence(self):
        model = self.model(lambda request: Text('Unexpected model call.'))
        self.driver(SETUP + """
from datetime import datetime, timedelta, timezone
probe = scripts / 'clock.py'
probe.write_text('''import os, sys
from pathlib import Path
from hermes_agent.compat import install
install()
from cron.execution_identity import current_cron_execution
assert current_cron_execution() is None
assert not sys.argv[1:]
assert not any('SCHEDULED_INSTANT' in key for key in os.environ)
with (Path(__file__).parent / 'runs').open('a') as f:
    print('no occurrence', file=f)
''')
once = datetime.now(timezone.utc) + timedelta(seconds=3)
job = create_job(None, once.isoformat(), script=probe.name, no_agent=True, interpreter=sys.executable,
                 deliver='local', failure_deliver='local')
due = datetime.fromisoformat(job['next_run_at']).timestamp()
time.sleep(max(0, due-time.time()+2))
assert tick(verbose=False, sync=True) == 1
record, = list_executions(job_id=job['id'])
assert get_job(job['id'])['last_status'] == 'ok', str(get_job(job['id']).get('last_error'))[-300:]
assert datetime.fromisoformat(record['scheduled_instant']).timestamp() == due
assert tick(verbose=False, sync=True) == 0
repeat = create(probe.name)
fire(repeat)
fire(repeat)
assert (scripts / 'runs').read_text().splitlines() == ['no occurrence'] * 3
""")
        self.assertFalse(model.main_requests() or model.aux_requests())


BIND = """
from site_packages import install_site
from site_runner import bind_monitor
install_site(lambda selector: True, home / 'dm.json')
script = bind_monitor('dm', 'count', url=(home / 'origin').read_text()+'/dm',
                      account='shop', device='local', profile='Default')
"""


INTERRUPT = """
import subprocess, threading
from concurrent.futures import ThreadPoolExecutor
from agent.browser_registry import get_provider
from cron.scheduler_script import _run_job_script
from native_host import Task
from native_windows import window_keys, verify_cleanup
peer = Task(home)
hold = home / 'hold'
url = (home / 'origin').read_text() + '/dm'
try:
    peer.select('Default')
    peer.run("js('window.sentinel=42')")
    provider = get_provider('original-chrome-default')
    wire = next(iter(provider.sessions.values())).wire
    def pages():
        return {t['targetId']: t['url'] for t in wire.call('Target.getTargets')['targetInfos']
                if t['type']=='page'}
    original = set(pages())
    before = window_keys()
    def owned():
        return {key for key, value in pages().items() if key not in original and value == url}
    def wait_page():
        for _ in range(300):
            if len(owned()) == 1:
                return
            time.sleep(.05)
        raise AssertionError('Monitoring page did not open')
    try:
        hold.touch()
        with subprocess.Popen([sys.executable, str(scripts / script)]) as child:
            try:
                wait_page()
            finally:
                child.terminate()
            assert child.wait(timeout=30) != 0
            hold.unlink(missing_ok=True)
        verify_cleanup(before, 8)
        assert not owned()
        assert not list(home.rglob('monitors.sqlite3')), 'progress after terminate'
        hold.touch()
        cancel = threading.Event()
        with ThreadPoolExecutor() as pool:
            future = pool.submit(_run_job_script, script, cancel_event=cancel, interpreter=sys.executable)
            try:
                wait_page()
            finally:
                cancel.set()
            ok, reason = future.result(timeout=30)
            assert not ok and 'cancel' in reason.lower(), reason[-120:]
        hold.unlink()
        assert not list(home.rglob('monitors.sqlite3'))
        fire(create(script))
        verify_cleanup(before, 8)
        assert not owned()
        assert original <= pages().keys()
        peer.run("assert js('window.sentinel') == 42")
    finally:
        hold.unlink(missing_ok=True)
        # On a failed regression, remove only this test's unique loopback page.
        for target in owned():
            wire.call('Target.closeTarget', {'targetId': target})
finally:
    peer.end()
"""
