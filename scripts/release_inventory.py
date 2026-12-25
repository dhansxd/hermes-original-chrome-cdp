"""Read-only counts for release comparisons. Never export account, path or task data."""
import argparse
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from package_lifecycle import STATE_DIRECTORY

_PUBLIC = {'threads', 'instagram', 'facebook', 'youtube', 'tiktok'}
_SCRIPT = re.compile(r'site-(automation|monitor)-[0-9a-f]{32}\.py')


def _file(root, relative):
    path = root / relative
    if path.resolve() != path:
        raise ValueError('Unexpected symbolic link in state')
    return path


def _read(path):
    if not path.exists():
        return {}
    if not path.is_file():
        raise ValueError('Invalid inventory entry')
    return json.loads(path.read_text(encoding='utf-8'))


def _ledger(path):
    if not path.exists():
        return {'status': 'absent'}
    def state():
        if any(Path(str(path) + ext).exists() for ext in ('-wal', '-journal')):
            return None
        info = path.stat()
        return info.st_ino, info.st_size, info.st_mtime_ns
    before = state()
    if before is None:
        return {'status': 'busy'}
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        db.execute('pragma trusted_schema=off')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='effects'").fetchone():
            return {'status': 'no_effects'}
        total, held = db.execute('SELECT count(*),count(case when verified=0 then 1 end) FROM effects').fetchone()
    if state() != before:
        return {'status': 'changed'}
    return {'status': 'observed', 'total': total, 'held': held}


def _count(sites, directory):
    if not sites.is_dir():
        return 0
    count = 0
    for item in sites.iterdir():
        if item.is_symlink() or not item.is_dir():
            continue
        folder = _file(item, directory)
        count += sum(not f.is_symlink() and f.is_file() for f in folder.glob('*.json'))
    return count


def inventory(home):
    home = Path(home).resolve(strict=True)
    state = _file(home, 'plugin-data/' + STATE_DIRECTORY)
    sites = _file(state, 'sites')
    index = _read(_file(sites, 'index.json'))
    versions = index.get('versions', {})
    active = {tuple(pair) for pairs in index.get('origins', {}).values() for pair in pairs}
    jobs = [entry for group in index.get('jobs', {}).values() for entry in group.values()]
    scripts = {f.name for f in _file(home, 'scripts').glob('site-*.py')
               if _SCRIPT.fullmatch(f.name) and f.is_file() and not f.is_symlink()}
    cron = _read(_file(home, 'cron/jobs.json')).get('jobs', [])
    if not isinstance(cron, list):
        raise ValueError('Unknown scheduler storage')
    scheduled = [Path(str(job.get('script') or '')).name for job in cron]
    scheduled = [name for name in scheduled if _SCRIPT.fullmatch(name)]
    report = {
        'packages': len(versions), 'versions': sum(len(group) for group in versions.values()),
        'active_versions': len(active),
        'known_active': sorted(name + '@' + version for name, version in active
                               if name in _PUBLIC and re.fullmatch(r'[0-9]+(?:[.][0-9]+){0,3}', version)),
        'origin_count': len(index.get('origins', {})), 'job_bindings': len(jobs),
        'paused_bindings': sum(bool(job.get('paused')) for job in jobs),
        'job_files': _count(sites, '.jobs'),
        'monitor_files': _count(sites, 'monitors'),
        'launchers': len(scripts), 'schedule_references': len(scheduled),
        'missing_launchers': len(set(scheduled) - scripts),
        'effects': _ledger(_file(state, 'automations.sqlite3')),
    }
    if _read(_file(sites, 'index.json')) != index or _read(_file(home, 'cron/jobs.json')).get('jobs', []) != cron:
        raise ValueError('Inventory changed during scan')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('home', type=Path, help='Explicit Hermes profile directory (never inferred)')
    args = parser.parse_args()
    try:
        print(json.dumps(inventory(args.home), sort_keys=True))
    except (OSError, ValueError, TypeError, AttributeError, sqlite3.Error):
        parser.exit(2, 'Could not confirm a consistent inventory; no data changed.\n')
