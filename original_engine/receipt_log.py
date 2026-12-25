"""Keep historical proofs separate from later, owner-directed changes to a label."""

import secrets
import sqlite3
from contextlib import closing


def prepare(db):
    db.execute(
        'CREATE TABLE IF NOT EXISTS private_receipts (id TEXT PRIMARY KEY, binding TEXT NOT NULL, storage TEXT NOT NULL)'
    )
    db.execute(
        'CREATE TABLE IF NOT EXISTS private_receipt_changes (id TEXT PRIMARY KEY, state TEXT NOT NULL)'
    )


def evidence(db, receipt, *, delivered, available):
    """No Keychain lookup on reconciliation, not even to check for existence."""
    row = db.execute('SELECT state FROM private_receipt_changes WHERE id=?', (receipt,)).fetchone()
    if row:
        return 'binding_changed' if row[0] == 'changed' else 'change_uncertain'
    if not available:
        return 'unavailable'
    return 'verified_at_delivery' if delivered else 'not_rechecked'


def change_item(workspace, binding, mutate):
    """Invalidate earlier evidence *before* editing. No DB lock across the system call.

    A kill leaves a pending marker. A definite refusal can undo only this caller's
    intent. Overlapping edits never clear each other's invalidations.
    """
    path = workspace / 'automations.sqlite3'
    if path.is_symlink():
        return 'unconfirmed'
    if not path.exists():
        return mutate()
    with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=8)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        if not db.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='private_receipts'"
        ).fetchone():
            return mutate()
        prepare(db)
        intent = secrets.token_hex(16)
        with db:
            db.execute(
                """INSERT INTO private_receipt_changes(id,state)
                   SELECT id, ? FROM private_receipts
                   WHERE binding=? AND storage IN ('verified','unconfirmed','saved_unverified')
                   ON CONFLICT(id) DO UPDATE SET state='uncertain' WHERE state!='changed'""",
                (intent, binding),
            )
        result = mutate()
        with db:
            if result in ('cancelled', 'locked'):
                db.execute('DELETE FROM private_receipt_changes WHERE state=?', (intent,))
            else:
                state = 'changed' if result in ('updated', 'deleted', 'not_found') else 'uncertain'
                db.execute('UPDATE private_receipt_changes SET state=? WHERE state=?', (state, intent))
        return result
