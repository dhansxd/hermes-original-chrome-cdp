"""Read one explicitly bound format-1 list from an isolated Hermes no_agent script."""
import fcntl
import json
import os
import sqlite3
import tempfile
import uuid
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from package_lifecycle import PLUGIN_ID
from site_observer import _HISTORY_SQL, _collect, _commit, _key
from site_packages import _change, _identifier, _origin, _publish, _sites, packages
from site_reader import resolve_site


def _catalog(origin, route, package):
    matches = [(name, spec) for name, _, _, paths, spec in packages(origin) if not paths or route in paths]
    if len(matches) == 1 and matches[0][0] == package:
        return matches[0][1]


def _binding_file(package, monitor_id):
    return _sites() / _identifier(package) / 'monitors' / (_identifier(monitor_id) + '.json')


def bind_monitor(package, job, *, url, account, device, profile):
    """Create a launcher for Hermes scripts. Only Hermes schedules or pauses it."""
    if not all(isinstance(v, str) and v.strip() for v in (job, account, device, profile)):
        raise ValueError('Expected a named job, site account, Chrome device and profile')
    parsed = urlsplit(url)
    origin = _origin(f'{parsed.scheme}://{parsed.netloc}')
    route = parsed.path or '/'
    home = Path(os.environ['HERMES_HOME']).resolve()
    monitor_id = uuid.uuid4().hex
    file = _binding_file(package, monitor_id)
    with _change():
        spec = _catalog(origin, route, package)
        if not spec:
            raise ValueError('Expected one active observation catalog for the requested list')
        file.parent.mkdir(mode=0o700, exist_ok=True)
        _publish(file, dict(home=_key(str(home)), package=package, job=job, url=url, origin=origin,
                            route=route, account=account, device=device, profile=profile, kind=spec['kind']))
    launcher = home / 'scripts' / f'site-monitor-{monitor_id}.py'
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
from site_runner import run_monitor
print(json.dumps(run_monitor({package!r}, {monitor_id!r}, open_task)))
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
    if binding['home'] != _key(str(Path(os.environ['HERMES_HOME']).resolve())) or binding['package'] != package:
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
        _commit(db, stream, rows, binding['account'], result, True, binding['kind'])
        db.execute('INSERT INTO scans VALUES (?,?,?)', (attempt, stream, json.dumps(result)))
    return result


_SCAN = """
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(os.environ['HERMES_HOME']) / 'plugins' / {plugin!r}))
from site_runner import scan_monitor

def visit(url):
    goto_url(url)
    for _ in range(100):
        if js('location.href') == url and js('document.readyState') == 'complete':
            return
        time.sleep(.05)
    raise RuntimeError('Scheduled list did not load at the requested URL')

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


def run_monitor(package, monitor_id, open_task):
    """One read-only job per task. The standalone launcher supplies the Hermes host."""
    binding = _active(package, monitor_id)
    if not binding:
        return {'status': 'inactive'}
    attempt = uuid.uuid4().hex
    with open_task(attempt) as (call, provider, cleanup):
        selected = call('chrome_profiles', action='select', chrome_device=binding['device'], profile=binding['profile'])
        if selected['selected_profile'] != binding['profile']:
            raise RuntimeError('Unexpected Chrome profile')
        opened = call('browser_exec', code="js('document.readyState')", timeout_s=60)
        name = opened['session']
        if provider.owners[name][:2] != (attempt, attempt):
            raise RuntimeError('Unexpected browser session owner')
        (_, window), = provider._browser_sessions(name)
        cleanup.enter_context(_monitor_window(window))
        code = _SCAN.format(plugin=PLUGIN_ID, package=package, monitor_id=monitor_id, attempt=attempt)
        output = call('browser_exec', code=code, timeout_s=60)['output']
        return json.loads(output.split('MONITOR ', 1)[1])
