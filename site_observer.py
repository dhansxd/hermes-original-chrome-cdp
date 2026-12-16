"""Read-only scheduled observations. Page content and account IDs stay out of the ledger."""
import hashlib
import json
import os
import sqlite3
import time
from collections import Counter
from contextlib import closing
from urllib.parse import urlsplit


def _key(*parts):
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def _streams(origin, route, package, account, kind):
    # A list has its own cursor. Its effects survive changing the catalog or view.
    effects = 'v2:' + _key(origin, account, kind)
    return effects + ':' + _key(package, route), effects


def _legacy_scope(db, package, account, kind):
    """Old records omit the origin. Require a report and an unambiguous version history."""
    from site_packages import _sites, _index, _installed, _origin
    reports = {v for v, in db.execute("""
        SELECT DISTINCT version FROM reports JOIN runs USING(occurrence)
        JOIN bindings USING(job, environment, package) WHERE stream=?""", (_key(package, account, kind),))}
    if not reports:
        return
    root = _sites()
    index = _index(root)
    versions = index['versions'].get(package, {})
    if not reports.issubset(versions):
        return
    scopes = set()
    for version in versions:
        try:
            catalog = _installed(root, index, package, version)
        except (ValueError, OSError):
            return
        if catalog.get('observation', {}).get('kind') != kind or len(catalog.get('paths', [])) != 1:
            return
        for origin in catalog['origins']:
            scopes.add((_origin(origin), catalog['paths'][0]))
    if len(scopes) == 1:
        origin, route = scopes.pop()
        return _streams(origin, route, package, account, kind)


def _migrate_history(db, account, kind):
    # Include disabled catalogs so a renamed package cannot repeat a prior action.
    old = db.execute("SELECT DISTINCT package,stream FROM bindings WHERE stream NOT GLOB 'v2:*'").fetchall()
    for package, previous in old:
        if previous != _key(package, account, kind):
            continue
        streams = _legacy_scope(db, package, account, kind)
        if not streams:
            continue
        scope, effects = streams
        try:
            with db:
                db.execute('BEGIN IMMEDIATE')
                for table in ('bindings', 'checkpoints', 'events'):
                    db.execute(f'UPDATE {table} SET stream=? WHERE stream=?', (scope, previous))
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='effects'").fetchone():
                    db.execute('UPDATE effects SET stream=? WHERE stream=?', (effects, previous))
        except sqlite3.IntegrityError:
            # Conflicting histories stay intact. Do not overwrite a pending or proven effect.
            continue


_HISTORY_SQL = """
    CREATE TABLE IF NOT EXISTS checkpoints (stream TEXT PRIMARY KEY, boundary TEXT);
    CREATE TABLE IF NOT EXISTS events (
        stream TEXT, identity TEXT, author TEXT, state TEXT, PRIMARY KEY(stream, identity));
"""


def record_run(data, execution, session, device, profile):
    """Called by the host for the observation session of an actual Hermes cron run."""
    data.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(data / 'observations.sqlite3')) as db, db:
        db.executescript(_HISTORY_SQL + """
            CREATE TABLE IF NOT EXISTS runs (
                session TEXT PRIMARY KEY, job TEXT, occurrence TEXT, environment TEXT, scheduled TEXT);
            CREATE TABLE IF NOT EXISTS bindings (
                job TEXT, package TEXT, environment TEXT, stream TEXT, PRIMARY KEY(job, package));
            CREATE TABLE IF NOT EXISTS reports (
                observed REAL, occurrence TEXT, package TEXT, version TEXT, summary TEXT);
        """)
        db.execute('INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?)', (
            _key(session), _key(execution.job_id), _key(execution.execution_id),
            _key(execution.profile, device, profile), execution.scheduled_instant))


_PAGE = """(origin, path, url, account, [accountSelector, accountKey, items, itemKey], spec) => {
    if (location.origin !== origin || location.pathname !== path || (url && location.href !== url))
        return {reason: 'route_changed'};
    const visible = selector => Array.from(document.querySelectorAll(selector))
        .filter(el => el.getClientRects().length && getComputedStyle(el).visibility === 'visible');
    try {
        const accounts = visible(accountSelector);
        if (accounts.length !== 1 || accounts[0].getAttribute(accountKey) !== account)
            return {reason: 'account_mismatch'};
        const next = visible(spec.next), end = visible(spec.end);
        if (next.length + end.length !== 1)
            return {reason: next.length + end.length ? 'ambiguous_page' : 'incomplete_page'};
        if (next.length && (!next[0].getAttribute('href') || typeof next[0].href !== 'string'))
            return {reason: 'invalid_next'};
        const rows = visible(items).map(item => [item.getAttribute(spec.parent),
            item.getAttribute(itemKey), item.getAttribute(spec.author)]);
        return {rows, next: next.length ? next[0].href : null};
    } catch { return {reason: 'invalid_selector'}; }
}"""


def _collect(js, advance, site, account, result):
    from site_reader import resolve_site
    origin, path, _, _, fields, spec = site
    rows, visited, reasons = {}, set(), Counter()
    url = None
    while True:
        args = json.dumps([origin, path, url, account, fields[:4], spec])
        page = js(f'({_PAGE})(...{args})')
        result['pages'] += 1
        if 'reason' in page:
            reasons[page['reason']] += 1
            break
        for parent, item, author in page['rows']:
            if spec.get('standalone', False):
                parent = ''
            if not item or not item.strip() or (not spec.get('standalone', False) and not (parent or '').strip()):
                reasons['missing_id'] += 1
                continue
            key = _key(parent, item)
            if not author or not author.strip():
                reasons['missing_author'] += 1
                rows[key] = None
                continue
            if key in rows:
                if rows[key] != _key(author):
                    reasons['conflicting_author'] += 1
                    rows[key] = None
                else:
                    result['duplicates'] += 1
            else:
                rows[key] = _key(author)
        url = page['next']
        if url is None:
            current = resolve_site(js, check_path=True)
            if current != site:
                reasons[current if isinstance(current, str) else 'route_changed'] += 1
            break
        try:
            parsed = urlsplit(url)
            valid = (f'{parsed.scheme}://{parsed.netloc}' == origin and parsed.path == path
                     and not parsed.fragment and not any(c.isspace() or c == '\\' for c in url))
        except ValueError:
            valid = False
        if not valid or advance is None:
            reasons['invalid_next'] += 1
            break
        if url in visited:
            reasons['page_loop'] += 1
            break
        visited.add(url)
        advance(url)
        current = resolve_site(js, check_path=True)
        if current != site:
            reasons[current if isinstance(current, str) else 'route_changed'] += 1
            break
    result['reasons'] = dict(reasons)
    return rows


def _commit(db, stream, rows, account, result, start, standalone):
    previous = db.execute('SELECT boundary FROM checkpoints WHERE stream=?', (stream,)).fetchone()
    if not previous and not start:
        result['status'] = 'missing_state'
        return
    known = dict(db.execute('SELECT identity, author FROM events WHERE stream=?', (stream,)))
    own = _key(account)
    incoming = [key for key, author in rows.items() if author and author != own]
    if previous:
        boundary = json.loads(previous[0])
        if not known.keys() >= set(boundary):
            result['status'] = 'missing_state'
            return
        if standalone and boundary and boundary[0] not in rows:
            # A verified standalone item can leave the list. Keep the next unexplained boundary.
            accepted = {key for key, in db.execute(
                "SELECT identity FROM events WHERE stream=? AND state='verified'", (stream,))}
            boundary = [key for key in boundary if key in rows or key not in accepted]
        if boundary and boundary[0] not in incoming:
            result['reasons']['missing_boundary'] = 1
        elif boundary:
            # Only the prefix ahead of the previous inbox head can be new.
            tail = incoming[incoming.index(boundary[0]):]
            if tail != [key for key in boundary if key in rows]:
                result['reasons']['reordered'] = 1
        for key, author in rows.items():
            if author and key in known and author != known[key]:
                result['reasons']['conflicting_author'] = result['reasons'].get('conflicting_author', 0) + 1
    row_errors = {'missing_id', 'missing_author', 'conflicting_author'}
    if result['reasons'] and (not previous or result['reasons'].keys() - row_errors):
        result['status'] = 'partial'
        return
    for key, author in rows.items():
        if not author or key in known:
            continue
        state = 'baseline' if not previous else 'own' if author == own else 'new'
        db.execute('INSERT INTO events VALUES (?,?,?,?)', (stream, key, author, state))
        if state != 'baseline':
            result[state] += 1
    if result['reasons']:
        # Keep complete, unambiguous identities, but retry from the last clean boundary.
        result['status'] = 'partial'
        return
    db.execute('INSERT OR REPLACE INTO checkpoints VALUES (?,?)', (stream, json.dumps(incoming)))
    result['status'] = 'ok' if previous else 'baseline'


def observe_site(js, advance, package, account, *, start=False):
    """Read the complete current list. Pass a native navigation helper that waits for each page."""
    from site_packages import _sites
    from site_reader import resolve_site
    if not isinstance(account, str) or not account.strip():
        raise ValueError('An account ID is required')
    result = dict(new=0, own=0, duplicates=0, pages=0, reasons={})
    path = _sites().parent / 'observations.sqlite3'
    if not path.is_file():
        return dict(result, status='missing_state')
    with closing(sqlite3.connect(path)) as db:
        run = db.execute('SELECT job, occurrence, environment FROM runs WHERE session=?',
                         (_key(os.environ.get('BU_NAME', '')),)).fetchone()
        if not run:
            return dict(result, status='no_run')
        job, occurrence, environment = run
        site = resolve_site(js, check_path=True)
        if isinstance(site, str):
            return dict(result, status=site)
        origin, route, name, version, _, spec = site
        if name != package or not spec:
            return dict(result, status='wrong_package')
        stream, _ = _streams(origin, route, package, account, spec['kind'])
        _migrate_history(db, account, spec['kind'])
        result.update(package=package, version=version)
        binding = db.execute('SELECT environment, stream FROM bindings WHERE job=? AND package=?',
                             (job, package)).fetchone()
        if binding and binding != (environment, stream):
            return dict(result, status='binding_changed')
        if not binding and not start:
            return dict(result, status='missing_state')
        rows = _collect(js, advance, site, account, result)
        with db:
            db.execute('BEGIN IMMEDIATE')
            if binding or not result['reasons']:
                db.execute('INSERT OR IGNORE INTO bindings VALUES (?,?,?,?)',
                           (job, package, environment, stream))
                if not db.execute('SELECT 1 FROM bindings WHERE job=? AND package=? AND environment=? AND stream=?',
                                  (job, package, environment, stream)).fetchone():
                    return dict(result, status='binding_changed')
                _commit(db, stream, rows, account, result, start, spec.get('standalone', False))
            else:
                result['status'] = 'partial'
            db.execute('INSERT INTO reports VALUES (?,?,?,?,?)',
                       (time.time(), occurrence, package, version, json.dumps(result)))
        return result
