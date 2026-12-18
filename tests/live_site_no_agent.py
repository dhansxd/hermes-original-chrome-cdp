"""F2 and F5–F7. Real cron and browser_exec against disposable loopback pages."""
import json
import sqlite3
import shutil
import time
import uuid
from contextlib import closing
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from pm.paths import repo_root
from tests.fakes.fake_llm_provider import Error, FakeLLMServer, Text, ToolCall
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

            def do_POST(self):
                if self.path != '/mark':
                    return self.send_error(404)
                fixture.effects.append('mark')
                self.send_response(204)
                self.end_headers()

            def do_GET(self):
                if self.path == '/wait':
                    (fixture.home / 'waiting').touch()
                    for _ in range(300):
                        if not (fixture.home / 'hold').exists():
                            break
                        time.sleep(.05)
                    self.send_response(204)
                    self.end_headers()
                    return
                if self.path not in ('/dm', '/riset', '/formulir'):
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
                if self.path == '/riset':
                    rows = ''.join(f'<article data-id="{item}"><h2>Title {item[-1]} /mark</h2>'
                                   'private-body-canary</article>' for item in fixture.rows)
                    rows = f"""<button data-view="latest" onclick="document.querySelector('main').dataset.current='latest'">
                        Latest</button><main>{rows}</main>"""
                if self.path == '/formulir':
                    state = 'verified' if fixture.effects and fixture.confirm else 'ready'
                    rows = f"""<article data-id="A17"><button data-event="e1" data-state="{state}"
                        onclick="fetch('/mark', {{method:'POST'}})">Mark</button></article>"""
                page = f'<header data-id="{fixture.owner}">Shop</header>{rows}<footer>End</footer>{hold}'
                self.wfile.write(page.encode())

        self.handler = ListPage
        super().setUp()
        host = Path(__file__).resolve().parents[1] / 'scripts' / 'site_monitor_host.py'
        if host.exists():
            scripts = self.home / 'plugins' / PLUGIN_ID / 'scripts'
            scripts.mkdir()
            shutil.copy2(host, scripts)

    def prepare_extension(self, name):
        source = self.home / name
        shutil.copytree(Path(__file__).parent / 'fixtures/sites' / name, source)
        manifest = source / 'manifest.json'
        manifest.write_text(json.dumps(dict(json.loads(manifest.read_text()),
                                            origins=[(self.home / 'origin').read_text()])))

    def extension(self, name):
        self.prepare_extension(name)
        return self.model(lambda _: Text('Unexpected model call.'))

    def test_remove_social_restart_two_other_packages_then_empty_profile(self):
        self.confirm = True
        model = self.extension('riset')
        self.prepare_extension('formulir')
        self.driver(SETUP + RECEIPT + RESEARCH + """
from site_packages import disable_site, remove_site
origin = (home / 'origin').read_text()
for name in ('formulir', 'sosial'):
    install_site(lambda _: True, home / name)
def schedule(name, job, route, inputs):
    script = bind_automation(name, job, url=origin + route, account='shop',
                             device='local', profile='Default', inputs=inputs)
    return create(script)
social = schedule('sosial', 'reply', '/dm', dict(package='dm', account='shop', target='one'))
research = create(bind('hitung_baru'))
form = schedule('formulir', 'tandai', '/formulir', dict(row='A17', event='e1'))
(home / 'job-ids').write_text(json.dumps([job['id'] for job in (social, research, form)]))
check(social, dict(status='no_run'))
disable_site('sosial')
check(social, dict(status='inactive'))
remove_site('sosial')
""")
        self.assertEqual((self.visits, self.effects), (0, []))
        shutil.rmtree(self.home / 'sosial')
        restart = SETUP + RECEIPT + """
from site_packages import list_sites, remove_site
from tools.registry import registry
from agent.browser_registry import get_provider
assert get_provider(plugin.name)
assert registry.get_entry('site_draft') is None
assert registry.get_entry('browser_exec') and registry.get_entry('chrome_profiles')
social, research, form = map(get_job, json.loads((home / 'job-ids').read_text()))
check(social, dict(status='inactive'))
"""
        self.driver(restart + """
assert {p['package'] for p in list_sites()} == {'riset', 'formulir'}
check(research, dict(status='ok', new=1))
check(form, dict(status='held'))
check(form, dict(status='verified'))
remove_site('formulir')
remove_site('riset')
""")
        self.assertEqual((self.visits, self.effects), (3, ['mark']))
        self.driver(restart + """
assert list_sites() == []
for job in (research, form):
    check(job, dict(status='inactive'))
from native_host import Task
task = Task(home)
try:
    task.select('Default')
    task.run('''import os, sys
from pathlib import Path
home = Path(os.environ['HERMES_HOME'])
sys.path.insert(0, str(home / 'plugins' / 'original-chrome-default'))
from site_reader import list_controls
from site_runner import run_site_step
for route in ('/riset', '/formulir'):
    goto_url((home / 'origin').read_text() + route)
    assert wait_for_element('button')
    assert list_controls(js) == []
    assert run_site_step(js, 'sosial', 'reply', {}) == {'status': 'inactive'}
    assert js('location.pathname') == route
''')
finally:
    task.end()
""")
        self.assertEqual((self.visits, self.effects), (5, ['mark']))
        self.assertFalse(model.requests)

    def test_automation_counts_once_after_restart_and_without_model(self):
        model = self.extension('riset')
        self.rows = []
        self.driver(SETUP + RESEARCH + """
assert not list_jobs()
assert not list(scripts.glob('site-*.py'))
job = create(bind('hitung_baru'))
assert not get_job(job['id']).get('last_status')
""")
        self.assertEqual(self.visits, 0)
        check = SETUP + RECEIPT + "job, = list_jobs()\n"
        self.driver(check + "check(job, dict(status='ok', new=0))")
        self.rows = ['A17']
        self.driver(check + "check(job, dict(status='ok', new=1))")
        self.rows.append('A17')
        model.stop()
        self.driver(check + "check(job, dict(status='ok', new=0))")
        self.assertEqual(self.visits, 3)
        self.assertFalse(model.main_requests() or model.aux_requests())

    def test_summary_default_model_independent_progress_pause_and_direct_control(self):
        model = self.extension('riset')
        self.rows = []
        self.driver(SETUP + RESEARCH + RECEIPT + """
check(create(bind('ringkas_baru')), dict(status='ok', new=0))
""")
        self.assertFalse(model.requests)
        self.rows = ['A17', 'A17']
        self.driver(SETUP + RESEARCH + RECEIPT + """
summary, = list_jobs()
(home / 'summary-id').write_text(summary['id'])
check(create(bind('hitung_baru')), dict(status='ok', new=1))
check(summary, dict(status='ok', new=1, summary='Observed.'))
check(summary, dict(status='ok', new=0))
""")
        self.assertFalse(model.main_requests())
        request, = model.aux_requests()
        system, user = request['messages']
        self.assertEqual(system['role'], 'system')
        self.assertNotIn('/mark', system['content'])
        self.assertEqual(user['role'], 'user')
        self.assertEqual(json.loads(user['content']), ['Title 7 /mark'])
        self.assertNotIn('private-body-canary', json.dumps(request))
        self.rows = ['A18', 'A17']
        self.driver(SETUP + RECEIPT + """
from cron.jobs import pause_job
from native_host import Task
summary = get_job((home / 'summary-id').read_text())
count, = [job for job in list_jobs() if job['id'] != summary['id']]
trigger_job(summary['id'])
pause_job(summary['id'])
assert tick(verbose=False, sync=True) == 0
check(count, dict(status='ok', new=1))
task = Task(home)
try:
    task.select('Default')
    task.run('''import os, sys, time
from pathlib import Path
home = Path(os.environ['HERMES_HOME'])
sys.path.insert(0, str(home / 'plugins' / 'original-chrome-default'))
from site_reader import resolve_control
from site_runner import run_site_step
goto_url((home / 'origin').read_text() + '/riset')
for _ in range(100):
    if js("!!document.querySelector('[data-view]')"):
        break
    time.sleep(.05)
js("document.querySelector('main').dataset.current='local'")
assert run_site_step(js, 'riset', 'tampilan', {}) == {'status': 'ok', 'view': 'local'}
hit = resolve_control(js, 'riset', 'terbaru')
assert hit['status'] == 'matched'
click_at_xy(*hit['point'])
assert run_site_step(js, 'riset', 'tampilan', {}) == {'status': 'ok', 'view': 'latest'}
''')
finally:
    task.end()
""")
        self.assertEqual(len(model.requests), 1)
        self.assertFalse(self.effects)
        for path in [*self.home.rglob('automations.sqlite3'), *self.home.glob('cron/output/**/*.md')]:
            self.assertNotIn(b'Title 7', path.read_bytes())
            self.assertNotIn(b'private-body-canary', path.read_bytes())

    def test_summary_hermes_route_switch_and_failed_service_retry(self):
        default = self.extension('riset')
        local = self.enterContext(FakeLLMServer(aux=[Text('local result')]))
        key = uuid.uuid4().hex
        api = self.enterContext(FakeLLMServer(api_key=key, aux=[
            Error(status=422, message='private-error-canary'), Text('recovered')]))
        config = self.home / 'config.yaml'
        original = config.read_text()
        def choose(server, name):
            config.write_text(original + f'''
auxiliary:
  original_chrome_automation:
    provider: custom
    model: {name}
    base_url: {server.base_url}
    key_env: FIXTURE_MODEL_KEY
''')
        choose(local, 'local-model')
        self.rows = ['A17']
        self.driver(SETUP + RESEARCH + RECEIPT + """
check(create(bind('ringkas_baru')), dict(status='ok', new=1, summary='local result'))
""")
        self.assertEqual([r['model'] for r in local.aux_requests()], ['local-model'])
        with (self.home / '.env').open('a') as env:
            env.write('FIXTURE_MODEL_KEY=' + key + '\n')
        choose(api, 'api-model')
        self.rows = ['A17', 'A18']
        self.driver(SETUP + MODEL_FAILURE)
        self.assertEqual(len(api.requests), 1)
        self.assertEqual(api.requests[0].get('response'), 'Error')
        self.driver(SETUP + RECEIPT + """
job, = list_jobs()
check(job, dict(status='ok', new=1, summary='recovered'))
check(job, dict(status='ok', new=0))
""")
        self.assertFalse(default.requests or api.main_requests() or local.main_requests())
        self.assertEqual(len(local.requests), 1)
        self.assertEqual(len(api.requests), 2)
        for request in api.aux_requests():
            self.assertEqual(request['model'], 'api-model')
            self.assertEqual(json.loads(request['messages'][-1]['content']), ['Title 8 /mark'])
        for path in [*self.home.glob('scripts/*.py'), *self.home.glob('plugin-data/**/*'),
                     *self.home.glob('cron/output/**/*.md')]:
            if path.is_file():
                contents = path.read_bytes()
                self.assertFalse(key.encode() in contents)
                self.assertFalse(b'private-error-canary' in contents)

    def test_summary_outage_uses_hermes_fallback_once_for_new_titles(self):
        import hermes_yaml as yaml
        fallback = self.extension('riset')
        preferred = self.enterContext(FakeLLMServer(aux=[Error(status=503)]))
        config = self.home / 'config.yaml'
        settings = yaml.safe_load(config.read_text())
        settings['auxiliary'] = dict(transient_retries=0, original_chrome_automation=dict(
            provider='custom', model='preferred', base_url=preferred.base_url))
        config.write_text(yaml.safe_dump(settings))
        self.rows = ['A17']
        self.driver(SETUP + RESEARCH + RECEIPT + """
job = create(bind('ringkas_baru'))
check(job, dict(status='ok', new=1, summary='Observed.'))
check(job, dict(status='ok', new=0))
""")
        for server in (preferred, fallback):
            self.assertEqual(len(server.requests), 1)
            request, = server.aux_requests()
            self.assertEqual(json.loads(request['messages'][-1]['content']), ['Title 7 /mark'])

    def test_summary_single_attempt_during_outage_and_count_still_runs(self):
        # Pin both routes to the same test server. Hermes otherwise tries the main model on 503.
        import hermes_yaml as yaml
        self.extension('riset')
        server = self.enterContext(FakeLLMServer(aux=[Error(status=503), Text('restored')]))
        config = self.home / 'config.yaml'
        settings = yaml.safe_load(config.read_text())
        settings['model'].update(base_url=server.base_url, default='single-model')
        settings['auxiliary'] = dict(transient_retries=0, original_chrome_automation=dict(
            provider='custom', model='single-model', base_url=server.base_url))
        config.write_text(yaml.safe_dump(settings))
        self.rows = ['A17']
        self.driver(SETUP + RESEARCH + "create(bind('ringkas_baru'))\n" + MODEL_FAILURE)
        self.assertEqual(len(server.requests), 1)
        self.driver(SETUP + RESEARCH + RECEIPT + """
summary, = list_jobs()
check(create(bind('hitung_baru')), dict(status='ok', new=1))
check(summary, dict(status='ok', new=1, summary='restored'))
""")
        self.assertFalse(server.main_requests())
        self.assertEqual(len(server.aux_requests()), 2)

    def test_automation_profile_selection_pause_and_resume(self):
        model = self.extension('riset')
        self.driver(SETUP + RESEARCH + RECEIPT + """
from native_host import Task
from site_runner import set_automation_profiles
task = Task(home)
try:
    inventory = task.call('chrome_profiles', action='list')
finally:
    task.end()
a, b = [row['id'] for row in inventory['profiles'][:2]]
def choose(profiles):
    return set_automation_profiles('riset', 'hitung_baru', inventory=inventory, profiles=profiles,
                                   url=(home / 'origin').read_text() + '/riset')['active']
scripts = choose([a, b])
jobs = {profile: create(script) for profile, script in scripts.items()}
check(jobs[a], dict(status='ok', new=1))
check(jobs[b], dict(status='ok', new=1))
assert choose([b]) == {b: scripts[b]}
manifest = home / 'riset' / 'manifest.json'
manifest.write_text(json.dumps(dict(json.loads(manifest.read_text()), version='3')))
install_site(lambda _: True, manifest.parent)
check(jobs[a], dict(status='inactive'))
check(jobs[b], dict(status='ok', new=0))
assert choose([a, b]) == scripts
check(jobs[a], dict(status='ok', new=0))
assert choose([]) == {}
check(jobs[b], dict(status='inactive'))
everyone = choose('all')
assert set(everyone) == {row['id'] for row in inventory['profiles']}
assert everyone[a] == scripts[a] and everyone[b] == scripts[b]
assert len(list_jobs()) == 2
assert choose([]) == {}
""")
        self.assertEqual(self.visits, 4)
        self.assertFalse(self.effects or model.main_requests() or model.aux_requests())

    def test_automation_package_update_adds_and_retires_a_job(self):
        model = self.extension('riset')
        self.rows = ['A17', 'A17']
        self.driver(SETUP + RESEARCH + RECEIPT + """
primary = create(bind('hitung_baru'))
check(primary, dict(status='ok', new=1))
manifest = home / 'riset' / 'manifest.json'
module = manifest.with_name('automation.py')
source = module.read_text()
def update(version, names, code):
    manifest.write_text(json.dumps(dict(json.loads(manifest.read_text()), version=version, automations=names)))
    module.write_text(code)
    install_site(lambda _: True, manifest.parent)
update('3', ['hitung_baru','ringkas_baru','lain'], source + '\\ndef lain(context, inputs): return hitung_baru(context, inputs)\\n')
secondary = create(bind('lain'))
check(secondary, dict(status='ok', new=1))
update('4', ['hitung_baru','ringkas_baru'], source)
check(secondary, dict(status='inactive'))
check(primary, dict(status='ok', new=0))
""")
        self.assertEqual(self.visits, 3)
        self.assertFalse(model.main_requests() or model.aux_requests())

    def test_automation_concurrent_scripts_share_progress(self):
        model = self.extension('riset')
        self.rows = ['A17']
        self.driver(SETUP + RESEARCH + """
from concurrent.futures import ThreadPoolExecutor
from cron.scheduler_script import _run_job_script
script = bind('hitung_baru')
def run():
    ok, output = _run_job_script(script, interpreter=sys.executable)
    assert ok, output[-350:]
    return json.loads(output.strip().splitlines()[-1])['new']
with ThreadPoolExecutor() as pool:
    futures = [pool.submit(run) for _ in range(2)]
    assert sorted(f.result() for f in futures) == [0, 1]
""")
        self.assertEqual(self.visits, 2)
        self.assertFalse(model.main_requests() or model.aux_requests())

    def test_automation_interrupted_while_waiting_preserves_peer(self):
        model = self.extension('riset')
        self.driver(SETUP + RESEARCH + """
script = bind('hitung_baru')
url = (home / 'origin').read_text() + '/riset'
""" + INTERRUPT)
        self.assertFalse(model.main_requests() or model.aux_requests())
        self.assertFalse(list(self.home.glob('plugin-data/*/monitor-windows/*/*')))

    def test_automation_leftover_schedule_cannot_run_without_plugin(self):
        model = self.extension('riset')
        self.driver(SETUP + RESEARCH + RECEIPT + """
import hermes_yaml as yaml
from site_packages import disable_site, restore_site
job = create(bind('hitung_baru'))
disable_site('riset')
check(job, dict(status='inactive'))
restore_site(lambda _: True, 'riset', '2')
config = home / 'config.yaml'
settings = yaml.safe_load(config.read_text())
settings['plugins'].update(enabled=[], disabled=[plugin.name])
config.write_text(yaml.safe_dump(settings))
for installed in (True, False):
    if not installed:
        plugin.rename(home / 'detached')
    trigger_job(job['id'])
    assert tick(verbose=False, sync=True) == 1
    assert get_job(job['id'])['last_status'] == 'error'
""")
        self.assertEqual(self.visits, 0)
        self.assertFalse(model.main_requests() or model.aux_requests())

    def test_automation_lost_confirmation_rechecks_without_repeat(self):
        model = self.extension('formulir')
        self.confirm = False
        self.owner = 'peer'
        self.driver(SETUP + RECEIPT + """
from site_packages import install_site
from site_runner import bind_automation
install_site(lambda _: True, home / 'formulir')
script = bind_automation('formulir', 'tandai', url=(home / 'origin').read_text() + '/formulir',
                         device='local', profile='Default', account='shop', inputs={'row':'A17','event':'e1'})
check(create(script), dict(status='account_mismatch'))
""")
        self.assertFalse(self.effects)
        self.owner = 'shop'
        check = SETUP + RECEIPT + "job, = list_jobs()\n"
        self.driver(check + "check(job, dict(status='held'))\ncheck(job, dict(status='held'))")
        self.assertEqual(self.effects, ['mark'])
        self.confirm = True
        self.driver(check + "check(job, dict(status='verified'))")
        self.driver(SETUP + RECEIPT + """
from site_runner import bind_automation
script = bind_automation('formulir', 'tandai', url=(home / 'origin').read_text() + '/formulir',
                         device='local', profile='Default', account='shop', inputs={'row':'A17','event':'e2'})
check(create(script), dict(status='event_changed'))
""")
        self.assertEqual(self.effects, ['mark'])
        self.assertFalse(model.main_requests() or model.aux_requests())

    def test_automation_removed_while_page_is_loading(self):
        model = self.extension('riset')
        self.driver(SETUP + RESEARCH + RECEIPT + PEER + """
from concurrent.futures import ThreadPoolExecutor
from site_packages import remove_site
hold = home / 'hold'
hold.touch()
job = create(bind('hitung_baru'))
with preserved_peer(), ThreadPoolExecutor() as pool:
    future = pool.submit(check, job, dict(status='inactive'))
    try:
        for _ in range(400):
            if (home / 'waiting').exists():
                break
            time.sleep(.05)
        assert (home / 'waiting').exists(), 'Did not reach the page'
        remove_site('riset')
    finally:
        hold.unlink()
    future.result()
assert not list(home.rglob('automations.sqlite3'))
""")
        self.assertEqual(self.visits, 1)
        self.assertFalse(model.main_requests() or model.aux_requests())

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
from cron.jobs import pause_job, resume_job
from site_packages import disable_site, remove_site
job = create(script)
trigger_job(job['id'])
pause_job(job['id'])
assert tick(verbose=False, sync=True) == 0
disable_site('dm')
resume_job(job['id'])
fire(job)
remove_site('dm')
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

    def test_retire_schedules_and_reinstall_without_reviving_launchers(self):
        self.confirm = True
        model = self.extension('riset')
        self.prepare_extension('formulir')
        probe = SETUP + RECEIPT + """
from cron.jobs import pause_job, remove_job
from cron.scheduler_script import _run_job_script
from site_packages import disable_site, install_site, remove_site, restore_site

def inactive(script):
    ok, output = _run_job_script(script, interpreter=sys.executable)
    assert ok, output[-350:]
    assert json.loads(output.strip().splitlines()[-1]) == {'status': 'inactive'}

def scheduled():
    return {job['id'] for job in list_jobs()}
"""
        self.driver(probe + RESEARCH + """
install_site(lambda _: True, home / 'formulir')
assert not list_jobs(include_disabled=True)
form = create(bind_automation('formulir', 'tandai', url=(home / 'origin').read_text() + '/formulir',
                              device='local', profile='Default', account='shop',
                              inputs=dict(row='A17', event='e1')))
count = create(bind('hitung_baru'))
summary = bind('ringkas_baru')
first = create(summary)
second = create_job(None, '0 1 1 1 *', name='another schedule', script=summary, no_agent=True,
                    interpreter=sys.executable, deliver='local', failure_deliver='local')
keep = {form['id'], count['id']}
retire = {first['id'], second['id']}
assert scheduled() == keep | retire
assert {job['id'] for job in list_jobs() if job['script'] == summary} == retire and len(retire) == 2
check(count, dict(status='ok', new=1))

# Both schedules use the same launcher, even though their names differ.
for job_id in retire:
    pause_job(job_id)
assert scheduled() == keep
manifest = home / 'riset' / 'manifest.json'
original = manifest.read_text()
manifest.write_text(json.dumps(dict(json.loads(original), version='3', automations=['hitung_baru'])))
install_site(lambda _: True, manifest.parent)
manifest.write_text(original)
inactive(summary)
for job_id in retire:
    assert remove_job(job_id)
restore_site(lambda _: True, 'riset', '2')
inactive(summary)
assert scheduled() == keep
check(count, dict(status='ok', new=0))

# Pausing the schedule and revoking the binding are independent operations.
pause_job(count['id'])
disable_site('riset')
inactive(count['script'])
remove_site('riset')
inactive(count['script'])
assert remove_job(count['id'])
assert scheduled() == {form['id']}
(home / 'old-launchers').write_text(json.dumps([count['script'], summary]))
check(form, dict(status='held'))
""")
        self.driver(probe + """
form, = list_jobs(include_disabled=True)
assert scheduled() == {form['id']}
old = json.loads((home / 'old-launchers').read_text())
for script in old:
    inactive(script)
assert install_site(lambda _: True, home / 'riset')['version'] == '2'
for script in old:
    inactive(script)
assert scheduled() == {form['id']}
check(form, dict(status='verified'))
assert remove_job(form['id'])
assert not list_jobs(include_disabled=True)
""")
        self.assertEqual((self.visits, self.effects), (4, ['mark']))
        self.assertFalse(model.requests)

    def test_bad_update_and_damaged_package_leave_shared_origin_usable(self):
        model = self.extension('riset')
        self.prepare_extension('formulir')
        self.driver(SETUP + """
from native_host import Task
task = Task(home)
try:
    task.select('Default')
    task.run('''
import json, os, sys
from pathlib import Path
home = Path(os.environ['HERMES_HOME'])
sys.path.insert(0, str(home / 'plugins' / 'original-chrome-default'))
from package_lifecycle import STATE_DIRECTORY
from site_packages import install_site, list_sites, remove_site
from site_reader import list_controls, resolve_control
origin = (home / 'origin').read_text()

def visit(route):
    goto_url(origin + route)
    assert wait_for_element('button')

def form(expected):
    hit = resolve_control(js, 'formulir', 'tandai', account='shop', target='A17')
    assert hit['status'] == expected, hit

def research():
    visit('/riset')
    hit = resolve_control(js, 'riset', 'terbaru')
    assert hit['status'] == 'matched' and hit['version'] == '2'
    click_at_xy(*hit['point'])
    assert js("document.querySelector('main').dataset.current") == 'latest'

visit('/formulir')
for name in ('formulir', 'riset'):
    install_site(js, home / name)
before = list_sites()
path = home / 'formulir' / 'manifest.json'
original = path.read_text()
for invalid in ('format', 'selector', 'function'):
    data = json.loads(original)
    data['version'] = '2'
    if invalid == 'format':
        del data['origins']
    elif invalid == 'selector':
        data['controls']['tandai']['selectors'] = ['[']
    else:
        data['automations'].append('missing')
    path.write_text(json.dumps(data))
    try:
        install_site(js, path.parent)
    except ValueError:
        pass
    else:
        raise AssertionError(invalid)
    assert list_sites() == before
    form('matched')
    research()
    visit('/formulir')
js("(()=>{const a=document.querySelector('article');a.after(a.cloneNode(true))})()")
form('ambiguous_target')
js("document.querySelectorAll('article')[1].remove()")
js("document.querySelector('button').remove()")
form('no_control')
research()
installed = home / 'plugin-data' / STATE_DIRECTORY / 'sites' / 'formulir' / '1' / 'automation.py'
installed.write_text('raise AssertionError()')
visit('/formulir')
form('no_package')
assert list_controls(js) == []
research()
remove_site('formulir')
remove_site('riset')
assert list_controls(js) == []
js("document.querySelector('main').dataset.current='reset'")
js("document.querySelector('button').click()")
assert js("document.querySelector('main').dataset.current") == 'latest'
''')
finally:
    task.end()
""")
        self.assertFalse(self.effects or model.requests)

    def test_failed_extension_job_preserves_peer_and_recovers_after_restart(self):
        model = self.extension('riset')
        self.prepare_extension('formulir')
        self.confirm = True
        probe = SETUP + RECEIPT + """
from cron.jobs import remove_job
from site_packages import restore_site
"""
        self.driver(probe + RESEARCH + PEER + """
install_site(lambda _: True, home / 'formulir')
form = create(bind_automation('formulir', 'tandai', url=(home / 'origin').read_text() + '/formulir',
                              device='local', profile='Default', account='shop',
                              inputs=dict(row='A17', event='e1')))
research = create(bind('hitung_baru'))
(home / 'job-ids').write_text(json.dumps([form['id'], research['id']]))
manifest = home / 'riset' / 'manifest.json'
with preserved_peer() as verify_peer:
    for version, failure, reason in (
        ('3', "raise RuntimeError('failed research')", 'failed research'),
        ('4', "context.record_new([''])", 'Missing event id'),
    ):
        manifest.write_text(json.dumps(dict(json.loads(manifest.read_text()), version=version,
                                             automations=['hitung_baru'])))
        manifest.with_name('automation.py').write_text(
            "def hitung_baru(context, inputs):\\n"
            "    context.browser('result = 1')\\n    " + failure)
        install_site(lambda _: True, manifest.parent)
        trigger_job(research['id'])
        assert tick(verbose=False, sync=True) == 1
        info = get_job(research['id'])
        assert info['last_status'] == 'error' and reason in info['last_error'], info['last_error'][-350:]
        verify_peer()
        check(form, dict(status='held' if version == '3' else 'verified'))
""")
        self.driver(probe + """
form, research = map(get_job, json.loads((home / 'job-ids').read_text()))
check(form, dict(status='verified'))
restore_site(lambda _: True, 'riset', '2')
check(research, dict(status='ok', new=1))
for job in (research, form):
    assert remove_job(job['id'])
assert not list_jobs(include_disabled=True)
""")
        self.assertEqual(self.effects, ['mark'])
        self.assertFalse(model.requests)


PEER = """
from contextlib import contextmanager
from native_host import Task
from native_windows import window_keys, verify_cleanup

@contextmanager
def preserved_peer():
    peer = Task(home)
    try:
        peer.select('Default')
        tab = peer.run("js('window.sentinel=42');print(current_tab()['targetId'])")
        before = window_keys()
        def verify_peer():
            verify_cleanup(before, 8)
            assert peer.run("assert js('window.sentinel') == 42;print(current_tab()['targetId'])") == tab
        yield verify_peer
        verify_peer()
    finally:
        peer.end()
"""

MODEL_FAILURE = """
job, = list_jobs()
trigger_job(job['id'])
assert tick(verbose=False, sync=True) == 1
info = get_job(job['id'])
assert info['last_status'] == 'error'
assert 'model_unavailable' in info['last_error']
assert 'private-error-canary' not in info['last_error']
"""

RECEIPT = """
from cron.jobs import get_cron_output_dir
def check(job, expected):
    fire(job)
    output = sorted((get_cron_output_dir() / job['id']).glob('*.md'))[-1].read_text()
    assert 'no_agent (script)' in output
    assert json.loads(output.strip().splitlines()[-1]) == expected, output[-250:]
"""

RESEARCH = """
from site_packages import install_site
from site_runner import bind_automation
install_site(lambda _: True, home / 'riset')
def bind(job):
    return bind_automation('riset', job, url=(home / 'origin').read_text() + '/riset',
                           device='local', profile='Default')
"""

BIND = """
from site_packages import install_site
from site_runner import bind_monitor
install_site(lambda selector: True, home / 'dm.json')
url = (home / 'origin').read_text() + '/dm'
script = bind_monitor('dm', 'count', url=url, account='shop', device='local', profile='Default')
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
def progress():
    return any(list(home.rglob(name)) for name in ('monitors.sqlite3', 'automations.sqlite3'))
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
        assert not progress(), 'progress after terminate'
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
        assert not progress(), 'progress after cancel'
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
