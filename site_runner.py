"""Run trusted site jobs in Hermes scripts or a native browser session."""
import fcntl
import json
import os
import sqlite3
import tempfile
import textwrap
import uuid
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

if __package__:
    from .package_lifecycle import PLUGIN_ID
    from .site_observer import _HISTORY_SQL, _collect, _commit, _key
    from .site_packages import (_scope_view, _change, _digest, _identifier, _index, _job_files, _step_active,
                                _origin, _publish, _sites, packages, site_manifests)
    from .site_reader import resolve_site
else:
    from package_lifecycle import PLUGIN_ID
    from site_observer import _HISTORY_SQL, _collect, _commit, _key
    from site_packages import (_scope_view, _change, _digest, _identifier, _index, _job_files, _step_active,
                               _origin, _publish, _sites, packages, site_manifests)
    from site_reader import resolve_site


def _home():
    view = _scope_view.get()
    return view.binding_home if view is not None else Path(os.environ['HERMES_HOME']).resolve()


def _catalog(origin, route, package):
    matches = [(name, spec) for name, _, _, paths, spec in packages(origin) if not paths or route in paths]
    if len(matches) == 1 and matches[0][0] == package:
        return matches[0][1]


def _binding_file(package, monitor_id):
    return _sites() / _identifier(package) / 'monitors' / (_identifier(monitor_id) + '.json')


def _binding(package, job, url, account, device, profile):
    if not all(isinstance(v, str) and v.strip() for v in (job, device, profile)):
        raise ValueError('Expected a named job, Chrome device and profile')
    if account is not None and (not isinstance(account, str) or not account.strip()):
        raise ValueError('Invalid site account')
    parsed = urlsplit(url)
    origin = _origin(f'{parsed.scheme}://{parsed.netloc}')
    home = _home()
    return dict(home=_key(str(home)), package=_identifier(package), job=job, url=url, origin=origin,
                route=parsed.path or '/', account=account, device=device, profile=profile)


def bind_monitor(package, job, *, url, account, device, profile):
    """Create a launcher for Hermes scripts. Only Hermes schedules or pauses it."""
    binding = _binding(package, job, url, account, device, profile)
    if account is None:
        raise ValueError('Expected a site account')
    monitor_id = uuid.uuid4().hex
    file = _binding_file(package, monitor_id)
    with _change():
        spec = _catalog(binding['origin'], binding['route'], package)
        if not spec:
            raise ValueError('Expected one active observation catalog for the requested list')
        file.parent.mkdir(mode=0o700, exist_ok=True)
        _publish(file, dict(binding, kind=spec['kind']))
    return _launcher('monitor', package, file)


def _launcher(kind, package, file):
    home = _home()
    launcher = home / 'scripts' / f'site-{kind}-{file.stem}.py'
    launcher.parent.mkdir(parents=True, exist_ok=True)
    try:
        with launcher.open('x', encoding='utf-8') as script:
            script.write(f"""import json, os, sys
from pathlib import Path
home = Path(__file__).resolve().parents[1]
if Path(os.environ['HERMES_HOME']).resolve() != home:
    raise RuntimeError('Wrong Hermes profile')
plugin = home / 'plugins' / {PLUGIN_ID!r}
sys.path[:0] = [str(plugin), str(plugin / 'scripts')]
from site_monitor_host import open_task
from site_runner import run_{kind}
print(json.dumps(run_{kind}({package!r}, {file.stem!r}, open_task)))
""")
    except OSError:
        file.unlink(missing_ok=True)
        raise
    return launcher.name


def _active(package, monitor_id):
    try:
        binding = json.loads(_binding_file(package, monitor_id).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    if binding['home'] != _key(str(_home())) or binding['package'] != package:
        return None
    spec = _catalog(binding['origin'], binding['route'], package)
    if spec and spec['kind'] == binding['kind']:
        return binding


def scan_monitor(js, visit, package, monitor_id, attempt):
    """Inside native browser_exec. Keep local progress entirely outside the cron action ledger."""
    binding = _active(package, monitor_id)
    if not binding:
        return {'status': 'inactive'}
    visit(binding['url'])
    site = resolve_site(js, check_path=True)
    if isinstance(site, str) or site[:3] != (binding['origin'], binding['route'], package):
        return {'status': 'binding_changed'}
    result = dict(new=0, own=0, duplicates=0, pages=0, reasons={})
    rows = _collect(js, visit, site, binding['account'], result)
    if _active(package, monitor_id) != binding:
        return {'status': 'inactive'}
    stream = _key(monitor_id, binding)
    with closing(sqlite3.connect(_sites().parent / 'monitors.sqlite3')) as db, db:
        db.executescript(_HISTORY_SQL + """
            CREATE TABLE IF NOT EXISTS scans (attempt TEXT PRIMARY KEY, stream TEXT, summary TEXT);
        """)
        db.execute('BEGIN IMMEDIATE')
        _commit(db, stream, rows, binding['account'], result, True, site[-1].get('standalone', False))
        db.execute('INSERT INTO scans VALUES (?,?,?)', (attempt, stream, json.dumps(result)))
    return result


_PRELUDE = """
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(os.environ['HERMES_HOME']) / 'plugins' / {plugin!r}))

def visit(url):
    goto_url(url)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if js('[location.href, document.readyState]') == [url, 'complete']:
            return
        time.sleep(.1)
    raise RuntimeError('Scheduled page did not load at the requested URL')
"""

_SCAN = _PRELUDE + """
from site_runner import scan_monitor
result = scan_monitor(js, visit, {package!r}, {monitor_id!r}, {attempt!r})
print('MONITOR', json.dumps(result))
"""


@contextmanager
def _monitor_window(session):
    """A cron tree kill skips finally. Only reclaim an abandoned target on this Chrome connection."""
    from relay import close_task_targets, consent_guard, task_targets

    pages = [t['targetId'] for t in session._inventory() if t['type'] == 'page']
    if not session.ready or len(pages) != 1:
        raise RuntimeError('No owned Chrome page for this monitor')
    folder = _sites().parent / 'monitor-windows' / _key(session.identity, session.context, session.profile)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    marker = folder / _key(pages[0])
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as lease:
        fcntl.flock(lease, fcntl.LOCK_EX)
        os.replace(lease.name, marker)
        try:
            targets = session.wire.call('Target.getTargets')['targetInfos']
            for target in targets:
                key = target['targetId']
                if (target['type'] != 'page' or key in session.owned
                        or target.get('browserContextId') != session.context):
                    continue
                prior = folder / _key(key)
                try:
                    with prior.open('rb') as old:
                        fcntl.flock(old, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        owned = {key}

                        def inventory():
                            pages = session.wire.call('Target.getTargets')['targetInfos']
                            return task_targets(pages, owned, None, session.context)

                        with consent_guard(session.data):
                            if not close_task_targets(session.wire, inventory):
                                prior.unlink(missing_ok=True)
                except (FileNotFoundError, BlockingIOError):
                    continue  # Not a monitor, already closed, or still running.
            yield
        finally:
            if session.cleanup_complete:
                marker.unlink(missing_ok=True)


@contextmanager
def _browser_task(binding, open_task):
    attempt = uuid.uuid4().hex
    with open_task(attempt) as (call, provider, cleanup, complete):
        selected = call('chrome_profiles', action='select', chrome_device=binding['device'], profile=binding['profile'])
        if selected['selected_profile'] != binding['profile']:
            raise RuntimeError('Unexpected Chrome profile')
        opened = call('browser_exec', code="js('document.readyState')", timeout_s=60)
        name = opened['session']
        if provider.owners[name][:2] != (attempt, attempt):
            raise RuntimeError('Unexpected browser session owner')
        (_, window), = provider._browser_sessions(name)
        cleanup.enter_context(_monitor_window(window))
        yield call, attempt, complete


def run_monitor(package, monitor_id, open_task):
    """One read-only job per task. The standalone launcher supplies the Hermes host."""
    binding = _active(package, monitor_id)
    if not binding:
        return {'status': 'inactive'}
    handler = getattr(open_task,'__dict__',{}).get('dispatch_job')
    if handler:
        report = handler('monitor', package, monitor_id, binding)
        if report is not None:
            return report
    with _browser_task(binding, open_task) as (call, attempt, _):
        code = _SCAN.format(plugin=PLUGIN_ID, package=package, monitor_id=monitor_id, attempt=attempt)
        output = call('browser_exec', code=code, timeout_s=60)['output']
        return json.loads(output.split('MONITOR ', 1)[1])


def _job_file(root, package, key):
    return root / _identifier(package) / '.jobs' / (_identifier(key) + '.json')


@contextmanager
def _edit_jobs(sample):
    """Check the shared page and function once. Publish all choices in one index change."""
    with ExitStack() as rollback:
        with _change() as (root, index):
            if sample is not None and not _job_files(root, index, sample):
                raise ValueError('No active automation for this page')
            yield root, index, rollback
        rollback.pop_all()


def _create_automation(root, index, binding, rollback):
    package = binding['package']
    key = uuid.uuid4().hex
    file = _job_file(root, package, key)
    file.parent.mkdir(mode=0o700, exist_ok=True)
    _publish(file, binding)
    rollback.callback(file.unlink, missing_ok=True)
    index.setdefault('jobs', {}).setdefault(package, {})[key] = dict(job=binding['job'], digest=_digest(binding))
    script = _launcher('automation', package, file)
    rollback.callback((_home() / 'scripts' / script).unlink, missing_ok=True)
    return script


def bind_automation(package, job, *, url, device, profile, account=None, inputs=None):
    """Bind a declared job without importing it, opening Chrome or scheduling anything."""
    binding = _binding(package, job, url, account, device, profile)
    binding['inputs'] = {} if inputs is None else inputs
    with _edit_jobs(binding) as (root, index, rollback):
        return _create_automation(root, index, binding, rollback)


def _read_binding(root, package, key, expected):
    binding = json.loads(_job_file(root, package, key).read_text(encoding='utf-8'))
    if (_digest(binding) == expected['digest'] and binding['package'] == package and binding['job'] == expected['job']
            and binding['home'] == _key(str(_home()))):
        return binding


def _profile_jobs(root, index, package, job, url, device, inputs):
    parameters = _digest({} if inputs is None else inputs)
    for key, entry in index.get('jobs', {}).get(package, {}).items():
        if entry['job'] != job:
            continue
        binding = _read_binding(root, package, key, entry)
        if (binding and binding['url'] == url and binding['device'] == device
                and _digest(binding['inputs']) == parameters):
            yield entry, binding, f'site-automation-{key}.py'


def list_automation_profiles(package, job, *, url, device, inputs=None):
    """Return local profile choices. Hermes owns the separate cron state."""
    root = _sites()
    return [dict(profile=b['profile'], account=b['account'], script=script, enabled=not entry.get('paused'))
            for entry, b, script in _profile_jobs(root, _index(root), package, job, url, device, inputs)]


def retires_automation(workspace, plan):
    """Read the proposed change, without importing site code or editing the index."""
    if __package__:
        from .site_packages import _installed, _validate
    else:
        from site_packages import _installed, _validate

    root = Path(workspace) / 'sites'
    index = _index(root)
    jobs = index.get('jobs', {})
    if not jobs:
        return False
    operation = plan['operation']
    if operation == 'set_automation_profiles':
        name = plan['package']
        profiles, accounts = plan['profiles'], plan.get('accounts') or {}
        for key, entry in jobs.get(name, {}).items():
            if entry.get('paused') or entry['job'] != plan['job']:
                continue
            binding = _read_binding(root, name, key, entry)
            if not binding or (plan.get('url') and binding['url'] != plan['url']):
                continue
            if binding['inputs'] != (plan.get('inputs') or {}):
                continue
            profile = binding['profile']
            if ((profiles != 'all' and profile not in profiles)
                    or binding['account'] != accounts.get(profile)):
                return True
        return False
    if operation == 'install_site':
        path = Path(plan['path'])
        manifest = path / 'manifest.json' if path.is_dir() else path
        if path.is_symlink() or manifest.is_symlink() or not manifest.is_file():
            raise ValueError('Invalid package source')
        package = json.loads(manifest.read_text(encoding='utf-8'))
        _validate(package)
    else:
        package = _installed(root, index, plan['package'], plan['version'])
    return any(binding['job'] not in package.get('automations', ())
               for binding in jobs.get(package['id'], {}).values())


def set_automation_profiles(package, job, *, url, inventory, profiles, accounts=None, inputs=None):
    """Replace one operation's selection using a current chrome_profiles list result."""
    if not inventory.get('success') or not inventory.get('device'):
        raise ValueError('Expected a Chrome profile list from the selected device')
    device = inventory['device']
    available = [item['id'] for item in inventory['profiles']]
    if profiles == 'all':
        if not available:
            raise ValueError('No Chrome profiles available')
        profiles = available
    if not isinstance(profiles, list) or not set(profiles).issubset(available):
        raise ValueError('Expected Chrome directory IDs from the selected device')
    wanted = {}
    for profile in profiles:
        account = None if accounts is None else accounts.get(profile)
        if accounts is not None and account is None:
            raise ValueError('Missing site account for selected Chrome profile')
        binding = _binding(package, job, url, account, device, profile)
        binding['inputs'] = {} if inputs is None else inputs
        wanted[profile] = binding

    active, paused = {}, []
    with _edit_jobs(next(iter(wanted.values()), None)) as (root, index, rollback):
        for entry, binding, script in _profile_jobs(root, index, package, job, url, device, inputs):
            if profiles and accounts is None and binding['account'] is not None:
                raise ValueError('Missing site accounts for this automation')
            profile = binding['profile']
            if profile in wanted and binding['account'] == wanted[profile]['account']:
                entry.pop('paused', None)
                active[profile] = script
                del wanted[profile]
            else:
                entry['paused'] = True
                paused.append(script)
        for profile, binding in wanted.items():
            active[profile] = _create_automation(root, index, binding, rollback)
    return dict(active=active, paused=paused)


def _automation(package, key, version=None):
    root = _sites()
    index = _index(root)
    expected = index.get('jobs', {}).get(package, {}).get(key)
    if not expected or expected.get('paused'):
        return
    try:
        binding = _read_binding(root, package, key, expected)
        if not binding:
            return
        files = _job_files(root, index, binding)
    except FileNotFoundError:
        return  # Removed while reading the installed files.
    if files and (version is None or version == files[0]):
        return binding, *files


def _event_key(key, event):
    if not isinstance(event, str) or not event.strip():
        raise ValueError('Missing event id')
    return _key(key, event)


@contextmanager
def _progress():
    with closing(sqlite3.connect(_sites().parent / 'automations.sqlite3')) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS seen (event TEXT PRIMARY KEY)')
        yield db


def _record_new(key, ids):
    """Count stable event IDs once per binding, including across concurrent runs."""
    with _progress() as db:
        for event in ids:
            db.execute('INSERT OR IGNORE INTO seen VALUES (?)', (_event_key(key, event),))
        return db.total_changes


def _effect(package, key, version, kind, target, event, inspect, act):
    """Inside browser_exec. Persist intent before one action. Only site evidence releases it."""
    active = _automation(package, key, version)
    if not active:
        return {'status': 'inactive'}
    from original_engine.effects import effect
    binding = active[0]
    return effect(_sites().parent, binding['origin'], binding['account'], kind, target, event,
                  active=lambda: bool(_automation(package, key, version)), inspect=inspect, act=act)


def _page_binding(js, visit, package, key, version):
    active = _automation(package, key, version)
    if not active:
        return
    binding = active[0]
    if visit:
        visit(binding['url'])
    if js('[location.origin, location.pathname]') != [binding['origin'], binding['route']]:
        return
    # Pin the same control version in the native task's own workspace.
    if any(m['id'] == package and m['version'] == version for m in site_manifests(binding['origin'])):
        if _automation(package, key, version):
            return binding


_JOB = _PRELUDE + """
from functools import partial
from site_reader import list_controls, resolve_control
from site_runner import _effect, _page_binding
package, key, version = {identity!r}
binding = _page_binding(js, {visit}, package, key, version)
if binding is None:
    result = dict(status='inactive')
else:
    account, inputs = binding['account'], binding['inputs']
    effect = partial(_effect, package, key, version)
{code}
print('AUTOMATION', json.dumps(result))
"""


class _Inactive(Exception):
    pass


class _Context:
    def __init__(self, call, package, key, version, complete=None):
        self.call = call
        self.identity = package, key, version
        self.first = True
        self._complete = complete

    def check(self):
        if not _automation(*self.identity):
            raise _Inactive()

    def browser(self, code):
        """Run trusted package code in this task's native browser and return its JSON result."""
        self.check()
        script = _JOB.format(plugin=PLUGIN_ID, identity=self.identity, visit='visit' if self.first else 'None',
                             code=textwrap.indent(code, '    '))
        output = self.call('browser_exec', code=script, timeout_s=60)['output']
        self.first = False
        self.check()
        result = json.loads(output.rstrip().splitlines()[-1].removeprefix('AUTOMATION '))
        if result == {'status': 'inactive'}:
            raise _Inactive()
        return result

    def record_new(self, ids):
        self.check()
        return _record_new(self.identity[1], ids)

    def process_new(self, ids, process):
        """Process unseen IDs once per binding. A missing result leaves the batch pending."""
        self.check()
        package, key, _ = self.identity
        try:
            lock = _job_file(_sites(), package, key).open('rb')
        except FileNotFoundError:
            raise _Inactive() from None
        with lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.check()
            fresh = []
            with _progress() as db:
                for event in dict.fromkeys(ids):
                    if not db.execute('SELECT 1 FROM seen WHERE event=?', (_event_key(key, event),)).fetchone():
                        fresh.append(event)
            if not fresh:
                return None
            # Other bindings can write to SQLite while the model is running.
            result = process(fresh)
            if result is not None:
                self.record_new(fresh)
            return result

    def complete(self, instructions, data):
        """Request text from the profile's Hermes route, without tools or chat history."""
        self.check()
        messages = [{'role': 'system', 'content': instructions},
                    {'role': 'user', 'content': json.dumps(data)}]
        try:
            text = self._complete(messages)
        except Exception:
            # Provider exceptions can include request data. Keep them out of cron output.
            raise RuntimeError('model_unavailable') from None
        self.check()
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError('model_unavailable')
        return text


def _invoke(source, package, version, job, context, inputs):
    namespace = {'__name__': 'site_automation'}
    exec(compile(source, f'{package}/{version}/automation.py', 'exec'), namespace)
    return namespace[job](context, inputs)


def run_site_step(js, package, job, inputs):
    """Explicitly invoke a declared step in the current native browser_exec session."""
    root = _sites()
    identity = dict(package=package, job=job, origin=js('location.origin'), route=js('location.pathname'))
    index = _index(root)
    files = _job_files(root, index, identity)
    if not files:
        return {'status': 'inactive'}
    version, source = files
    if not any(m['id'] == package and m['version'] == version for m in site_manifests(identity['origin'])):
        return {'status': 'inactive'}
    identity.update(version=version, installation=index['installations'][package])
    context = SimpleNamespace(js=js, session=_key(os.environ.get('BU_NAME', '')), identity=identity,
                              active=lambda: _step_active(root, identity))
    return _invoke(source, package, version, job, context, inputs)


def run_automation(package, key, open_task):
    """Load the verified bytes only in the job process, after selecting its owned Chrome task."""
    active = _automation(package, key)
    if not active:
        return {'status': 'inactive'}
    binding, version, source = active
    handler = getattr(open_task,'__dict__',{}).get('dispatch_job')
    if handler:
        report = handler('automation', package, key, binding)
        if report is not None:
            return report
    try:
        with _browser_task(binding, open_task) as (call, _, complete):
            context = _Context(call, package, key, version, complete)
            context.check()
            result = _invoke(source, package, version, binding['job'], context, binding['inputs'])
            context.check()
            return result
    except _Inactive:
        return {'status': 'inactive'}
