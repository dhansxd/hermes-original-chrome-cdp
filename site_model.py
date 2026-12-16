"""One-use references for optional model text in a scheduled native session."""
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing

if __package__:
    from .site_observer import _key
    from .site_packages import _step_active
else:
    from site_observer import _key
    from site_packages import _step_active


_TICKET_SECONDS = 120


def _ticket(data, session, payload, *, response=False):
    folder = data / 'site-drafts' / session
    if not response:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        cutoff = time.time() - _TICKET_SECONDS
        for old in folder.parent.glob('*/*.draft'):
            try:
                if not old.parent.is_symlink() and old.lstat().st_mtime < cutoff:
                    old.unlink()
            except FileNotFoundError:
                pass  # Another process consumed this ticket.
    nonce = secrets.token_hex(16)
    path = folder / (nonce + '.draft')
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as file:
        json.dump(payload, file)
    return session + nonce


def _take(data, ticket, session):
    if not isinstance(ticket, str) or not re.fullmatch('[0-9a-f]{96}', ticket) or ticket[:64] != session:
        return None
    path = data / 'site-drafts' / session / (ticket[64:] + '.draft')
    try:
        with path.open() as file:
            path.unlink()  # Only the caller that removed the name can consume the ticket.
            if time.time() - os.fstat(file.fileno()).st_mtime <= _TICKET_SECONDS:
                return json.load(file)
    except (FileNotFoundError, ValueError):
        return None


def complete_ticket(ctx, ticket):
    """Host-only text step. The controller receives a reference and no page text."""
    execution = ctx.current_cron_execution()
    if not execution or not isinstance(ticket, str) or not re.fullmatch('[0-9a-f]{96}', ticket):
        return {'status': 'invalid_ticket'}
    data, session = ctx.state.data_dir, ticket[:64]
    try:
        with closing(sqlite3.connect((data / 'observations.sqlite3').as_uri() + '?mode=ro', uri=True)) as db:
            if not db.execute('SELECT 1 FROM runs WHERE session=? AND job=? AND occurrence=?',
                              (session, _key(execution.job_id), _key(execution.execution_id))).fetchone():
                return {'status': 'invalid_ticket'}
    except sqlite3.Error:
        return {'status': 'invalid_ticket'}
    request = _take(data, ticket, session)
    if not request or 'instructions' not in request or request['run'] != _key(execution.execution_id):
        return {'status': 'invalid_ticket'}
    if not _step_active(data / 'sites', request['identity']):
        return {'status': 'inactive'}
    try:
        response = ctx.llm.complete(messages=[
            {'role': 'system', 'content': request.pop('instructions')},
            {'role': 'user', 'content': json.dumps(request.pop('data'))}],
            task='original_chrome_automation')
        parsed = json.loads(response.text)
    except Exception:
        return {'status': 'model_unavailable'}
    if (not isinstance(parsed, dict) or parsed.keys() != {'text'}
            or not isinstance(parsed['text'], str) or not parsed['text'].strip()):
        return {'status': 'skipped'}
    if not _step_active(data / 'sites', request['identity']):
        return {'status': 'inactive'}
    try:
        ticket = _ticket(data, session, dict(request, text=parsed['text']), response=True)
    except FileNotFoundError:
        return {'status': 'interrupted'}
    return {'status': 'completed', 'ticket': ticket}
