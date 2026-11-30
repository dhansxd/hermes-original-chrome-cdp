"""Local, per-site UI locators for the experimental original Chrome relay."""
import json
import logging
import re
import secrets
import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit


CONTROLS = Path(__file__).with_name('button_controls.js').read_text()
LOG = logging.getLogger(__name__)


class ButtonCatalog:
    def __init__(self, path):
        self.path = path

    def remember(self, click):
        origin, label = click['origin'], click['label']
        if urlsplit(origin).scheme not in {'http', 'https'}:
            return
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=.5)) as db, db:
            db.execute('''CREATE TABLE IF NOT EXISTS native_buttons (
                origin TEXT, name TEXT, role TEXT, scope TEXT, selectors TEXT NOT NULL,
                PRIMARY KEY (origin, name, role, scope))''')
            db.execute('INSERT OR REPLACE INTO native_buttons VALUES (?, ?, ?, ?, ?)',
                       (origin, label.casefold(), click['role'], click['scope'], json.dumps(click['selectors'])))

    def entries(self, origin, target):
        if not self.path.is_file():
            return []
        with closing(sqlite3.connect(self.path, timeout=.5)) as db:
            return [dict(role=role, scope=scope, selectors=json.loads(selectors))
                    for role, scope, selectors in db.execute(
                        'SELECT role, scope, selectors FROM native_buttons WHERE origin=? AND name=?',
                        (origin, target.casefold()))]


class ButtonLearning:
    def __init__(self, path):
        self.catalog = ButtonCatalog(path)
        self.world = 'OriginalChromeButtons_' + secrets.token_hex(12)
        self.lock = threading.Lock()
        self.pending = {}

    def attach(self, wire, sid):
        # Chrome drops this isolated world's listener and binding with the attachment.
        try:
            wire.call('Runtime.addBinding', {'name': self.world, 'executionContextName': self.world}, sid, timeout=1)
            script = f'{CONTROLS}("observe", {json.dumps(self.world)})'
            wire.call('Page.addScriptToEvaluateOnNewDocument', {
                'worldName': self.world, 'source': script, 'runImmediately': True}, sid, timeout=1)
        except (OSError, RuntimeError, TimeoutError):
            LOG.debug('Button observation unavailable on this attachment.')

    def event(self, sid, params):
        if params.get('name') != self.world:
            return False
        with self.lock:
            pending = self.pending.get(sid)
            if pending is not None:
                try:
                    click = json.loads(params['payload'])
                    # The listener runs in a private world. Correlate physical input
                    # with the exact agent release. JS click() events are untrusted.
                    if pending['point'] is None:
                        matches = click['trusted'] is False
                    else:
                        x, y = pending['point']
                        matches = (click['trusted'] is True and abs(x-click['x']) < 1 and abs(y-click['y']) < 1)
                    if matches:
                        pending['clicks'].append(click)
                        pending['observed'].set()
                except (KeyError, TypeError, ValueError):
                    pass
        return True

    def dispatch(self, wire, method, params, sid):
        pointer = (method == 'Input.dispatchMouseEvent' and params.get('type') == 'mouseReleased'
                   and params.get('button') == 'left')
        expression = params.get('expression')
        scripted = method == 'Runtime.evaluate' and isinstance(expression, str) and re.search(r'\.\s*click\s*\(', expression)
        if not (pointer or scripted):
            return wire.call(method, params, sid, timeout=None)
        active = {'point': (params.get('x'), params.get('y')) if pointer else None,
                  'clicks': [], 'observed': threading.Event()}
        with self.lock:
            self.pending[sid] = active
        try:
            result = wire.call(method, params, sid, timeout=None)
            # Chrome can acknowledge input before delivering its DOM click event.
            # This brief grace period only affects observation; never repeat input.
            active['observed'].wait(.15)
        finally:
            with self.lock:
                self.pending.pop(sid, None)
        for click in active['clicks']:
            try:
                self.catalog.remember(click)
            except (KeyError, OSError, ValueError, sqlite3.Error):
                LOG.debug('Could not save the observed button.')
        return result

    def click(self, wire, target, sid, within=None):
        if not isinstance(target, str) or not target.strip():
            raise ValueError('A visible button or link name is required.')
        target = ' '.join(target.split())
        if within is not None and (not isinstance(within, str) or not within.strip()):
            raise ValueError('Use the visible group title for within.')
        frame = wire.call('Page.getFrameTree', {}, sid)['frameTree']['frame']['id']
        ctx = wire.call('Page.createIsolatedWorld', {'frameId': frame, 'worldName': self.world}, sid)

        def evaluate(expression):
            result = wire.call('Runtime.evaluate', {'expression': expression, 'returnByValue': True,
                               'contextId': ctx['executionContextId']}, sid)
            if 'exceptionDetails' in result:
                raise RuntimeError('Could not locate the named button in the current document.')
            return result['result'].get('value')

        origin = evaluate('location.origin')
        try:
            entries = self.catalog.entries(origin, target)
        except (OSError, ValueError, sqlite3.Error):
            entries = []
        args = {'origin': origin, 'target': target, 'within': ' '.join((within or '').split()), 'entries': entries}
        point = evaluate(f'{CONTROLS}("locate", {json.dumps(args)})')
        if point['status'] != 'located':
            return {'dispatched': False, 'reason': point['status']}
        mouse = {'x': point['x'], 'y': point['y'], 'button': 'left', 'clickCount': 1}
        wire.call('Input.dispatchMouseEvent', {**mouse, 'type': 'mousePressed'}, sid)
        self.dispatch(wire, 'Input.dispatchMouseEvent', {**mouse, 'type': 'mouseReleased'}, sid)
        return {'dispatched': True, 'source': point['source']}
