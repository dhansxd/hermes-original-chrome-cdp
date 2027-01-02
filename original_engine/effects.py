"""Shared crash-safe effect barrier. The key and table match original site_runner jobs."""

import hashlib
import json
import sqlite3
from contextlib import closing

NOT_DISPATCHED = object()


def key(*parts):
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def effect(workspace, origin, account, kind, target, event, *, active, inspect, act):
    if not all(isinstance(v, str) and v.strip() for v in (kind, target, event)):
        raise ValueError('Expected an effect, target and event id')
    scope = key(origin, account, kind, target)
    identity = key(scope, event)
    if not active():
        return {'status': 'inactive'}
    state = inspect()
    if not active():
        return {'status': 'inactive'}
    if state not in ('ready', 'verified'):
        return {'status': state}
    path = workspace / 'automations.sqlite3'
    if path.is_symlink():
        raise ValueError('Unexpected ledger link')
    with closing(sqlite3.connect(path, timeout=8)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('CREATE TABLE IF NOT EXISTS effects (id TEXT PRIMARY KEY, scope TEXT, verified INTEGER)')
        with db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM effects WHERE id=? AND verified=1', (identity,)).fetchone():
                return {'status': 'verified'}
            # A receipt for an unresolved object may belong to the earlier
            # event. Only that event can reconcile the original reservation.
            pending = db.execute('SELECT id FROM effects WHERE scope=? AND verified=0', (scope,)).fetchone()
            if pending and (pending[0] != identity or state != 'verified'):
                return {'status': 'held'}
            if state == 'verified':
                db.execute('INSERT OR REPLACE INTO effects VALUES (?,?,1)', (identity, scope))
                return {'status': 'verified'}
            db.execute('INSERT INTO effects VALUES (?,?,0)', (identity, scope))
        allowed = active()
        if not allowed or act() is NOT_DISPATCHED:
            # Only this call's new reservation, and only with proof the helper never ran.
            with db:
                db.execute('DELETE FROM effects WHERE id=? AND scope=? AND verified=0', (identity, scope))
            return {'status': 'not_dispatched' if allowed else 'inactive'}
        if inspect() != 'verified':
            return {'status': 'held'}
        with db:
            db.execute('UPDATE effects SET verified=1 WHERE id=?', (identity,))
        return {'status': 'verified'}


def confirm_existing(workspace, origin, account, kind, target, event):
    """Record fresh evidence for an already committed intent. No insert, callback or new event."""
    scope = key(origin, account, kind, target)
    path = workspace / 'automations.sqlite3'
    if path.is_symlink() or not path.is_file():
        return False
    with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=8)) as db, db:
        db.execute('PRAGMA trusted_schema=OFF')
        return (
            db.execute(
                'UPDATE effects SET verified=1 WHERE id=? AND scope=?',
                (key(scope, event), scope),
            ).rowcount
            == 1
        )
