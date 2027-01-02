"""Local Chrome window identity, exclusive writer and per-window deadlines.

Persist process/window/target identities and active return routes, not page contents, URLs or messages.
Window IDs are unique only within one Chrome process lifetime.
"""
import hashlib
import json
import logging
import math
import os
from contextlib import contextmanager
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import uuid

if __name__ != '__main__':
    from . import window_wire


def process(identity):
    return [identity['pid'], identity['started']]


def window_id(wire, target):
    return wire.call('Browser.getWindowForTarget', {'targetId': target})['windowId']


def _profile_picker(ax, window):
    """Chrome's standalone profile chooser is a standard window, but has no tabs."""
    doc = ax.attr(window, 'AXDocument')
    if doc is None or not ax.cf.CFEqual(doc, ax.string('')):
        return False
    # Check only the native shell. Never descend into a web document or read a title.
    pending = list(ax.children(window))
    page = None
    for _ in range(32):
        if not pending:
            break
        node = pending.pop()
        role = ax.text(node, 'AXRole')
        if role in ('AXGroup', 'AXScrollArea'):
            pending.extend(ax.children(node))
        elif role == 'AXWebArea' and page is None:
            page = node
        elif role not in ('AXStaticText', 'AXMenuButton'):
            return False
    if pending or page is None:
        return False
    url = ax.attr(page, 'AXURL')
    cf, c = ax.cf, ax.c
    cf.CFGetTypeID.argtypes = [c.c_void_p]
    cf.CFGetTypeID.restype = cf.CFURLGetTypeID.restype = c.c_ulong
    cf.CFURLGetString.argtypes = [c.c_void_p]
    cf.CFURLGetString.restype = c.c_void_p
    if not url or cf.CFGetTypeID(url) != cf.CFURLGetTypeID():
        return False
    value = cf.CFURLGetString(url)
    return bool(value and cf.CFEqual(value, ax.string('chrome://profile-picker/')))


def _windowless(pid):
    """Only a readable Chrome AX window list can establish that no browser window exists."""
    if __package__ and '.' in __package__:
        from ..consent import AX, ConsentError
    else:
        from consent import AX, ConsentError
    ax = AX()
    try:
        if not ax.trusted():
            return False
        app = ax.ax.AXUIElementCreateApplication(pid)
        ax.refs.append(app)
        windows = ax.attr(app, 'AXWindows')
        if not windows:
            return False
        # Chrome can retain a dialog even after its last browser window closes.
        # Minimized windows are still standard windows. Unknown roles are not empty.
        for i in range(ax.cf.CFArrayGetCount(windows)):
            window = ax.cf.CFArrayGetValueAtIndex(windows, i)
            role = ax.text(window, 'AXSubrole')
            if role != 'AXDialog' and not (role == 'AXStandardWindow' and _profile_picker(ax, window)):
                return False
        return True
    except ConsentError:
        return False
    finally:
        ax.clear()


@contextmanager
def _chrome_ax(identity):
    if __package__ and '.' in __package__:
        from .. import startup
        from ..consent import AX
    else:
        import startup
        from consent import AX
    ax = AX()
    try:
        if not ax.trusted() or not startup.process_alive(identity):
            raise RuntimeError('Chrome window identity is not confirmed.')
        windows = [w for w in startup._chrome_windows(ax, identity['pid'])
                   if ax.text(w, 'AXSubrole') == 'AXStandardWindow']
        yield ax, windows
    finally:
        ax.clear()


def _ax_key(ax, window):
    # Scope the AX window and its chrome to this process lifetime. No titles or page data.
    button = ax.attr(window, 'AXMinimizeButton')
    if button:
        return fingerprint(ax.cf.CFHash(window), ax.cf.CFHash(button))


def _bind_window(identity, bounds):
    if sys.platform != 'darwin' or 'endpoint' not in identity:
        return None
    try:
        frame = tuple(bounds[k] for k in ('left', 'top', 'width', 'height'))
        with _chrome_ax(identity) as (ax, windows):
            matches = [w for w in windows if ax.geometry(w) == frame]
            if len(matches) == 1:
                return _ax_key(ax, matches[0])
    except (KeyError, RuntimeError, OSError):
        return None


def _minimized_windows(identity, *, restore=None):
    """Chrome cannot host its CDP consent sheet when every window is minimized."""
    if sys.platform != 'darwin':
        return set()
    import ctypes as c
    try:
        with _chrome_ax(identity) as (ax, windows):
            yes = c.c_void_p.in_dll(ax.cf, 'kCFBooleanTrue')
            no = c.c_void_p.in_dll(ax.cf, 'kCFBooleanFalse')

            def minimized(w):
                flag = ax.attr(w, 'AXMinimized')
                return flag and ax.cf.CFEqual(flag, yes)

            if not windows or not all(map(minimized, windows)):
                return set()
            keys = [_ax_key(ax, w) for w in windows]
            if None in keys or len(set(keys)) != len(keys):
                return set()
            if restore in keys:
                window = windows[keys.index(restore)]
                if _ax_key(ax, window) != restore or not minimized(window):
                    return set()
                write = ax.ax.AXUIElementSetAttributeValue
                write.argtypes = [c.c_void_p, c.c_void_p, c.c_void_p]
                write.restype = c.c_int
                if write(window, ax.string('AXMinimized'), no):
                    return set()
                until = time.monotonic() + 2
                while minimized(window) and time.monotonic() < until:
                    time.sleep(.05)
            return set(keys)
    except (RuntimeError, OSError, ValueError):
        return set()


@contextmanager
def _connection(data, identity, channel=None, *, picker=None):
    if picker and picker.manual_wire:
        prior, wire = picker.manual_wire
        if prior == identity and not wire.closed:
            yield wire
            return
        picker.manual_wire = None
        wire.close()
    if __package__ and '.' in __package__:
        from ..relay import Connection, connect, connect_with_consent
    else:
        from relay import Connection, connect, connect_with_consent
    logger = logging.Logger('original-chrome-inventory', logging.CRITICAL + 1)
    ws = window_wire.join(channel) if channel else connect_with_consent(
        identity['endpoint'], data, lambda *a, **kw: connect(
            *a, **kw, logger=logger, max_size=64 * 1024 * 1024))
    wire = Connection(ws, lambda event: None)
    # A shared channel is owned by a different window. Only transfer a
    # dedicated Chrome socket, never another task's client or writer.
    if picker and not channel:
        picker.manual_wire = (identity, wire)
    try:
        yield wire
    finally:
        if not picker or channel:
            wire.close()


def visibility(relay, target, state):
    relay.check_device()
    if target not in relay.owned_pages or relay.closed or relay.disconnected:
        raise RuntimeError('The requested tab is no longer available.')
    wire = relay.wire
    info = wire.call('Browser.getWindowForTarget', {'targetId': target})
    window = info['windowId']
    if window != relay.main_window:
        raise RuntimeError('This tab is outside its original window.')
    old = info['bounds']['windowState']
    if state == 'normal' and old != 'minimized':
        return old
    if old != state:
        relay.check_device()
        wire.call('Browser.setWindowBounds', {'windowId': window, 'bounds': {'windowState': state}})
    deadline = time.monotonic() + 3
    while True:
        info = wire.call('Browser.getWindowForTarget', {'targetId': target})
        if info['windowId'] != window or relay.closed:
            raise RuntimeError('Chrome window changed during the request.')
        if info['bounds']['windowState'] == state:
            return state
        if time.monotonic() >= deadline:
            raise RuntimeError('The requested Chrome window state is not confirmed.')
        time.sleep(.05)


def fingerprint(*parts):
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def _active(record):
    if not record.get('writer'):
        return False
    import psutil
    pid, start = record['host']
    try:
        return psutil.Process(pid).create_time() == start
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        return True


class Windows:
    def __init__(self, root):
        self.root = Path(root)

    @staticmethod
    def _interrupted(row, conversation):
        return (not row['manual'] and row['conversation'] == conversation
                and row.get('operation') in ('public', 'pending')
                and (row['writer'] or row.get('interrupted')) and not _active(row)
                and (row['deadline'] is None or row['deadline'] > time.time()))

    def interrupted(self, session, route):
        """Read-only hint to an existing Hermes turn, never a new turn or a browser command."""
        path = self.root / 'windows.db'
        if not session or not route or not path.is_file():
            return []
        from contextlib import closing

        conversation = fingerprint(session, route)
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1)) as db:
            return [(name, row.get('progress'), row['operation'] == 'pending')
                    for name, payload in db.execute('SELECT id,data FROM windows')
                    if self._interrupted(row := json.loads(payload), conversation)]

    def request_recovery(self, schedule):
        """One accepted wake-up per interrupted conversation, never a replay of a site command."""
        if not (self.root / 'windows.db').is_file():
            return False
        waiting = False
        with self.transaction() as rows:
            groups = {}
            for row in rows.values():
                address = row.get('return_route')
                if address and self._interrupted(row, fingerprint(*address)):
                    groups.setdefault(tuple(address), []).append(row)
            for address, group in groups.items():
                if schedule(*address) is False:
                    waiting = True  # The host has not accepted a turn.
                    continue
                for row in group:
                    row.pop('return_route', None)
        return waiting

    def mark(self, relay, operation):
        name, writer = relay.window_key
        with self.transaction() as rows:
            row = rows.get(name)
            if not row or row['writer'] != writer:
                raise RuntimeError('Chrome window lease changed.')
            row['operation'] = operation

    def live_tabs(self, relay):
        """Do not claim, renew, wake up or clean up a window to observe it."""
        from contextlib import closing

        if not relay.window_key or relay.manual_window or relay.closed or relay.disconnected:
            return ()
        name, writer = relay.window_key
        path = self.root / 'windows.db'
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1)) as db:
            result = db.execute('SELECT data FROM windows WHERE id=?', (name,)).fetchone()
        row = json.loads(result[0]) if result else None
        if (not row or row['manual'] or not writer or row['writer'] != writer
                or row['window'] != relay.main_window or row['context'] != relay.context):
            return ()
        with relay.lock:
            tabs = relay.owned_pages.difference(relay.borrowed_pages, row.get('borrowed', ()))
        return tuple(t for t in row['tabs'] if t in tabs)

    def retained(self, relay, *, public_checkpoint=False):
        # The timer holds the same transaction through physical closure. CDP
        # destruction events can still be queued on the owner's connection.
        name, writer = relay.window_key
        with self.transaction() as rows:
            row = rows.get(name)
            if row is None:
                return False
            if row['writer'] != writer:
                raise RuntimeError('Chrome window lease changed.')
            if public_checkpoint:
                return (row['kept'] and row['operation'] == 'public' and not row['manual']
                        and row['target'] == relay.kept_target and row['target'] in row['tabs'])
            return True

    def return_displaced(self, relay, targets, focus, active):
        """Only a live peer's window triggers a move. Personal windows stay personal."""
        from .tab_window import return_tab

        name, writer = relay.window_key
        with self.transaction() as rows:
            row = rows.get(name)
            if not row or row['writer'] != writer or row['manual'] or row['operation'] == 'private':
                return
            peers = {r['window']: r for other, r in rows.items()
                     if other != name and r['chrome'] == row['chrome'] and r['context'] == row['context']
                     and r['profile_id'] == row['profile_id'] and _active(r)}
            if not peers:
                return
            owned = targets.intersection(row['tabs'], relay.owned_pages)
            positions = {t: window_id(relay.wire, t) for t in owned}
            for target, window in positions.items():
                peer = peers.get(window)
                if not peer:
                    continue
                anchor = next((t for t, w in positions.items() if w == row['window']), None)
                if not anchor or peer['operation'] == 'private':
                    raise RuntimeError('The original Chrome window is not available for tab return.')

                def still_active(peer=peer):
                    return (active() and relay.window_key == (name, writer) and _active(peer)
                            and all(r['deadline'] is None or r['deadline'] > time.time() for r in (row, peer)))

                with focus():
                    return_tab(relay, target, window, anchor, still_active)

    def lookup(self, name=None, *, owner=None, alias=None):
        conversation = fingerprint(*owner[1:]) if owner else None
        with self.transaction() as rows:
            candidates = [(key, row) for key, row in rows.items()
                          if (self._parked(row) or (name and owner and self._interrupted(row, conversation)))
                          and (key == name if name else
                               not row['manual'] and row['conversation'] == conversation
                               and row['alias'] == fingerprint(alias))]
        if len(candidates) > 1:
            raise ValueError('Several idle windows match. Use a session ID from list_windows.')
        return candidates[0] if candidates else (None, None)

    @staticmethod
    def _parked(row):
        # A resumed window still has its keep flag while its writer works.
        # Losing that writer is an interruption, not a release to another agent.
        return (row['kept'] and not row['writer'] and not row.get('interrupted')
                and row.get('operation') != 'private')

    @staticmethod
    def can_select_tab(row):
        # A parked public window can outlive its selected tab. A pending
        # operation or a borrowed personal tab must stay bound to its target.
        return (row.get('kept') and not row.get('manual') and not row.get('writer')
                and not row.get('interrupted') and row.get('operation') == 'public')

    def prepare_reconnect(self, identity, record):
        if (not record.get('ax_key') or record['chrome'] != process(identity) or record['manual']
                or record.get('operation') == 'private' or _active(record)):
            return
        with self.transaction() as rows:
            if record in rows.values() and (record['deadline'] is None or record['deadline'] > time.time()):
                _minimized_windows(identity, restore=record['ax_key'])

    def inventory(self, data, *, manual=False, current=None, picker=None):
        if '.' in __package__:
            from ..relay import consent_guard, startup
        else:
            from relay import consent_guard, startup
        from contextlib import nullcontext, suppress

        with self.transaction() as rows:
            if not rows and not manual:
                return []
        with consent_guard(data):
            identity = startup.endpoint_identity(data)
            chrome = process(identity)
            known = current and current.identity == identity and not current.disconnected and not current.closed
            channel = next((r['channel'] for r in rows.values() if r['chrome'] == chrome
                            and window_wire.available(r.get('channel'))), None)
            if not manual and not known and not channel and rows and all(
                    r.get('disconnected') for r in rows.values() if r['chrome'] == chrome):
                return [dict(session=name, target=r['target'], profile=r['profile'], state='disconnected',
                             progress=r['progress'], deadline=r['deadline'], window=r['window'])
                        for name, r in rows.items() if r['chrome'] == chrome and not r['manual']]
            # Without a window Chrome cannot present a debugging consent sheet.
            # Never infer closure from a failed handshake or start Chrome to list windows.
            if (not known and not channel and sys.platform == 'darwin' and startup.process_alive(identity)
                    and _windowless(identity['pid'])):
                with self.transaction() as rows:
                    if startup.endpoint_identity(data) != identity:
                        raise RuntimeError('Chrome changed during window inspection.')
                    if _windowless(identity['pid']):
                        for name, row in list(rows.items()):
                            if row['chrome'] == chrome and self.can_select_tab(row):
                                del rows[name]
                        return []
            if not known and not channel and not manual and (keys := _minimized_windows(identity)):
                # Listing does not restore or claim a window. Reconnect still verifies
                # the actual tab, profile, context and CDP window before any page work.
                with self.transaction() as rows:
                    if startup.endpoint_identity(data) != identity:
                        raise RuntimeError('Chrome changed during window inspection.')
                    matched = [(name, row) for name, row in rows.items() if row['chrome'] == chrome
                               and not row['manual'] and row.get('ax_key') in keys]
                    if matched:
                        return [dict(session=name, target=row['target'], profile=row['profile'],
                                     state='active' if _active(row) else 'parked' if self._parked(row) else 'interrupted',
                                     progress=row['progress'], deadline=row['deadline'], window=row['window'],
                                     display='minimized')
                                for name, row in matched]
            if known:
                connection = nullcontext(current.wire)
            elif manual and picker:
                connection = _connection(data, identity, channel, picker=picker)
            else:
                connection = _connection(data, identity, channel) if channel else _connection(data, identity)
            with connection as wire:
                with self.transaction() as rows:
                    pages = {p['targetId']: p for p in wire.call('Target.getTargets')['targetInfos']
                             if p.get('type') == 'page'}
                    result, claimed, owned = [], set(), set()
                    current_window = None
                    live_windows = None
                    for name, row in list(rows.items()):
                        if row['chrome'] != chrome:
                            continue
                        # A kept window can be closed between turns. Never retire
                        # interrupted work or a timer on a window with manual tabs.
                        if (self._parked(row) and not row['manual']
                                and pages.keys().isdisjoint(row['tabs'])):
                            if live_windows is None:
                                live_windows = {window_id(wire, page) for page in pages}
                            if row['window'] not in live_windows:
                                del rows[name]
                                continue
                        target = row['target']
                        claimed.add(row['window'])
                        owned.update(row['tabs'])
                        if row.get('borrowed') and _active(row):
                            owned.update(row['borrowed'])
                        if (manual and known and row['writer'] and current.window_key == (name, row['writer'])
                                and not row['manual'] and row['operation'] == 'public'):
                            current_window = row['window']
                            with current.lock:
                                owned.update(current.owned_pages)
                        if manual or row['manual']:
                            continue
                        item = dict(session=name, target=target, profile=row['profile'],
                                    state='active' if _active(row) else 'parked' if self._parked(row) else 'interrupted',
                                    progress=row['progress'], deadline=row['deadline'], window=row['window'])
                        if target not in pages:
                            if not self.can_select_tab(row):
                                continue
                            locations = row.get('child_windows', {})
                            remaining = [t for t in row['tabs'] if t in pages
                                         and pages[t].get('browserContextId') == row['context']
                                         and window_id(wire, t) in (row['window'], locations.get(t, row['window']))]
                            if not remaining:
                                continue
                            item.update(target=None, targets=remaining)
                        elif pages[target].get('browserContextId') != row['context']:
                            continue
                        if row.get('disconnected'):
                            item['state'] = 'disconnected'
                        elif target in pages:
                            # The window can change after keep, even with no agent attached.
                            # A moved tab or popup doesn't describe the main window.
                            with suppress(RuntimeError, OSError):
                                info = wire.call('Browser.getWindowForTarget', {'targetId': target})
                                if info.get('windowId') == row['window']:
                                    item['display'] = info.get('bounds', {}).get('windowState')
                        if (target in pages and row.get('operation') == 'public'
                                and pages[target].get('title')
                                and ('title_hash' not in row or
                                     row['title_hash'] == fingerprint(target, pages[target]['title']))):
                            item['title'] = pages[target].get('title', '')
                        result.append(item)
                    if manual:
                        # A writer may still be working on its own tab after
                        # Dani dragged it to a personal window. Do not offer
                        # that window to a second writer via a different tab.
                        for row in rows.values():
                            if row['chrome'] == chrome and _active(row):
                                claimed.update(window_id(wire, t) for t in row['tabs'] + row.get('borrowed', [])
                                               if t in pages)
                        for target, page in pages.items():
                            if target in owned:
                                continue
                            window = window_id(wire, target)
                            if window not in claimed or (window == current_window
                                    and page.get('browserContextId') == current.context):
                                result.append(dict(window=window, target=target, context=page.get('browserContextId'),
                                                   chrome=chrome, tabs=[target]))
                    return result

    def borrow_tab(self, relay, target):
        """An explicit user-selected tab in this writer's window, not a cleanup target."""
        if not relay.window_key or not isinstance(target, str) or not target:
            raise ValueError('Specify the requested tab in this task window.')
        name, writer = relay.window_key
        relay.check_device()
        with self.transaction() as rows:
            row = rows.get(name)
            if (not row or row['writer'] != writer or row['chrome'] != process(relay.identity)
                    or row['manual'] or row['operation'] != 'public' or row['window'] != relay.main_window
                    or row['context'] != relay.context or row['profile_id'] != list(relay.profile_identity)
                    or (row['deadline'] is not None and row['deadline'] <= time.time())):
                raise RuntimeError('Chrome window ownership changed.')
            if any(other['chrome'] == row['chrome'] and (
                    target in other['tabs'] or (target in other.get('borrowed', ()) and _active(other)))
                    for other in rows.values()):
                raise RuntimeError('The requested tab already belongs to a task.')
            pages = relay.wire.call('Target.getTargets')['targetInfos']
            if (not any(p.get('type') == 'page' and p['targetId'] == target
                        and p.get('browserContextId') == relay.context for p in pages)
                    or window_id(relay.wire, target) != row['window']):
                raise ValueError('Specify the requested tab in this task window.')
            relay.check_device()
            with relay.lock:
                if (relay.closed or relay.disconnected or relay.private_phase or relay.private_residue
                        or relay.window_key != (name, writer) or target in relay.owned):
                    raise RuntimeError('This task cannot attach the requested tab.')
                row.setdefault('borrowed', []).append(target)
        # Publish to the relay only after SQLite committed the reservation.
        with relay.lock:
            if relay.closed or relay.disconnected or relay.window_key != (name, writer):
                raise RuntimeError('Chrome window ownership changed.')
            relay.borrowed_pages.add(target)
            relay.owned.add(target)
            relay.owned_pages.add(target)

    @contextmanager
    def transaction(self):
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        db = sqlite3.connect(self.root / 'windows.db', timeout=15)
        try:
            with db:
                db.execute('BEGIN IMMEDIATE')
                db.execute('CREATE TABLE IF NOT EXISTS windows (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
                rows = {key: json.loads(data) for key, data in db.execute('SELECT id, data FROM windows')}
                before = {key: json.dumps(row) for key, row in rows.items()}
                # A borrowed window has no idle agent owner. Release a stale
                # reservation after a crash or a detach by an earlier build.
                for key, row in list(rows.items()):
                    if row['manual'] and row['deadline'] is None and not _active(row):
                        del rows[key]
                yield rows
                for key in before.keys() - rows.keys():
                    db.execute('DELETE FROM windows WHERE id=?', (key,))
                for key, row in rows.items():
                    data = json.dumps(row)
                    if before.get(key) != data:
                        db.execute('INSERT OR REPLACE INTO windows VALUES (?, ?)', (key, data))
        finally:
            db.close()

    def claim(self, relay, name, owner, alias, recover=False, *, expected=None, manual=False):
        import psutil
        target = relay.kept_target or relay.initial_target
        key = process(relay.identity)
        writer = uuid.uuid4().hex
        with self.transaction() as rows:
            window = window_id(relay.wire, target)
            old = rows.get(name)
            if old != expected or old and _active(old):
                raise RuntimeError('Chrome window ownership changed.')
            if old and old['deadline'] is not None and old['deadline'] <= time.time():
                raise RuntimeError('The countdown for this window has already expired.')
            if old and (old['chrome'] != key or old['context'] != relay.context
                        or old['profile_id'] != list(relay.profile_identity) or target not in old['tabs']):
                raise RuntimeError('Chrome window no longer matches its saved identity.')
            if old and window != old['window'] and old.get('child_windows', {}).get(target) != window:
                # A task tab can move. Its destination does not inherit ownership
                # or the timer. Never borrow a second agent's window this way.
                if (manual or target not in relay.owned_pages or not self.can_select_tab(old)
                        or not any(window_id(relay.wire, t) == old['window']
                                   for t in relay.owned_pages if t != target)):
                    raise RuntimeError('Chrome window no longer matches its saved identity.')
            for other, row in rows.items():
                if other != name and row['chrome'] == key and (
                        row['window'] == window or target in row['tabs']
                        or (target in row.get('borrowed', ()) and _active(row))):
                    raise RuntimeError('The selected Chrome window or tab belongs to another task.')
            if manual:
                # Recheck under the claim lock: a drag may follow inventory.
                busy = {t for row in rows.values() if row['chrome'] == key and _active(row)
                        for t in row['tabs'] + row.get('borrowed', [])}
                if busy and any(p['targetId'] in busy and window_id(relay.wire, p['targetId']) == window
                                for p in relay.wire.call('Target.getTargets')['targetInfos']):
                    raise RuntimeError('The selected Chrome window contains a tab in use by another task.')
            if old:
                window = old['window']
            rows[name] = dict(
                chrome=key, window=window, context=relay.context, profile=relay.profile,
                profile_id=list(relay.profile_identity), writer=writer, host=[os.getpid(), psutil.Process().create_time()],
                task=fingerprint(*owner), conversation=fingerprint(*owner[1:]), alias=fingerprint(alias),
                origin=old['origin'] if old else fingerprint(*owner), manual=manual,
                tabs=sorted(relay.owned_pages), target=target,
                deadline=old.get('deadline') if old else None, kept=bool(old and old['kept']),
                operation=old.get('operation') if old else 'pending',
                progress=old['progress'] if old else 'open',
                navigation=old.get('navigation', {}) if old else {},
            )
            if getattr(relay, 'channel', None) and not manual:
                rows[name]['channel'] = relay.channel
            if getattr(relay, 'scheduled', False) is True:
                rows[name]['scheduled'] = True
            if old and 'title_hash' in old:
                rows[name]['title_hash'] = old['title_hash']
            if old and old.get('alias'):
                rows[name]['alias'] = old['alias']
            if old and old.get('children'):
                rows[name]['children'] = old['children']
                rows[name]['child_windows'] = old.get('child_windows', {})
            if recover and not manual:
                rows[name]['return_route'] = list(owner[1:])
            if old and old.get('ax_key'):
                rows[name]['ax_key'] = old['ax_key']
        relay.main_window = window
        relay.window_key = (name, writer)

    @contextmanager
    def reattach(self, relay, record):
        """Reserve before any page probe; a failed check is not a handover."""
        previous = record if 'profile_id' in record else None
        self.claim(relay, *relay.window_request, expected=previous, manual=record['manual'])
        name, writer = relay.window_key
        try:
            if relay.main_window != record['window']:
                raise RuntimeError('The selected tab changed windows.')
            if record['manual'] and previous is None:
                relay.verify_manual_profile(record)
            yield
        except BaseException:
            with self.transaction() as rows:
                row = rows.get(name)
                if row and row['writer'] == writer:
                    if previous is None:
                        del rows[name]
                    else:
                        rows[name] = dict(previous, deadline=row['deadline'])
            relay.window_key = None
            raise

    def checkpoint(self, relay, *, target=None, progress=None, keep=False, release=False, interrupted=False,
                   navigation=None):
        name, writer = relay.window_key
        display = None
        children = {}
        if not relay.closed and not relay.disconnected and isinstance(getattr(relay, 'children', None), dict):
            with relay.lock:
                children = dict(relay.children)
            for child in list(children):
                try:
                    children[child] = window_id(relay.wire, child)
                except RuntimeError:
                    if child in relay.owned_pages:
                        raise
                    del children[child]
        if target and not relay.closed and not relay.disconnected:
            info = relay.wire.call('Browser.getWindowForTarget', {'targetId': target})
            if info['windowId'] == relay.main_window:
                display = info['bounds']['windowState']
        with self.transaction() as rows:
            row = rows.get(name)
            if row is None and release and relay.closed and relay.kept_target:
                # A completed countdown already removed this window. Never
                # recreate it during teardown or release another writer.
                return
            if not row or row['writer'] != writer:
                raise RuntimeError('Chrome window lease changed.')
            # An active recovery may have replaced the window worker. Keep
            # its channel across release, never revive an explicit disconnect.
            channel = getattr(relay, 'channel', None)
            if channel and not row['manual'] and not row.get('disconnected'):
                row['channel'] = channel
            with relay.lock:
                row['tabs'] = sorted(relay.owned_pages.difference(row.get('borrowed', ())))
                if isinstance(getattr(relay, 'children', None), dict):
                    row['children'] = {t: p for t, p in relay.children.items() if t in row['tabs']}
                    child_windows = row.setdefault('child_windows', {})
                    for child, placed in children.items():
                        child_windows.setdefault(child, placed)
            if target in row['tabs']:
                row['target'] = target
            if display:
                row['display'] = display
                if not row['manual'] and not row.get('ax_key'):
                    binding = _bind_window(relay.identity, info['bounds'])
                    if binding:
                        row['ax_key'] = binding
            if navigation is not None and not row['manual']:
                # Bind a public navigation to this exact target. Never store
                # an address or restore a destination from a model guess.
                row['navigation'] = {t: fingerprint(t, navigation[t]) for t in row['tabs']
                                     if t in navigation and '?' not in navigation[t] and '#' not in navigation[t]}
            if progress:
                if progress == 'unconfirmed':
                    row['operation'] = 'pending'
                else:
                    row['progress'] = progress
                    row['operation'] = 'public'
            title = getattr(relay, 'public_title', None)
            if isinstance(title, tuple):
                row['title_hash'] = fingerprint(*title) if title[1] else ''
            if keep:
                row['kept'] = True
            if release:
                if row['manual'] and row['deadline'] is None:
                    # Keeping Dani's window open is a detach, not a transfer.
                    del rows[name]
                    return
                row.pop('borrowed', None)
                if not interrupted:
                    row.pop('return_route', None)
                row['writer'] = None
                row['interrupted'] = interrupted

    def discard(self, relay):
        name, writer = relay.window_key
        with self.transaction() as rows:
            if rows.get(name, {}).get('writer') == writer:
                del rows[name]

    def disconnect(self, name, writer=None):
        with self.transaction() as rows:
            row = rows.get(name)
            if not row or row['manual'] or row['writer'] != writer or (not writer and not self._parked(row)):
                raise RuntimeError('Select an owned Chrome window or an idle retained window.')
            row['kept'] = row['disconnected'] = True
            return row.pop('channel', None)

    def rotate(self, old, new, route):
        before = fingerprint(old, route)
        after = fingerprint(new, new if route == old else route)
        with self.transaction() as rows:
            if any(r['conversation'] == after for r in rows.values()):
                return
            for row in rows.values():
                if row['conversation'] == before and self.can_select_tab(row):
                    row['conversation'] = after

    def change_deadline(self, name, writer, operation, seconds, data):
        if operation not in ('extend', 'set', 'cancel'):
            raise ValueError('Use set, extend or cancel.')
        if operation != 'cancel' and (type(seconds) not in (int, float)
                                      or not math.isfinite(seconds) or seconds <= 0):
            raise ValueError('Specify a positive duration in seconds.')
        with self.transaction() as rows:
            row = rows.get(name)
            if not row or row['writer'] != writer or not row['kept']:
                raise RuntimeError('Select a kept window without another active writer.')
            old = row['deadline']
            now = time.time()
            if old is not None and old <= now:
                raise RuntimeError('The previous deadline has already been reached.')
            if operation == 'extend' and old is None:
                raise ValueError('There is no countdown to extend.')
            deadline = None if operation == 'cancel' else (old if operation == 'extend' else now) + seconds
            row['deadline'] = deadline
            if deadline is not None and old is None:
                # A timed window can outlive a CLI turn or a gateway restart.
                # The child rechecks the current deadline under the same lock.
                subprocess.Popen(
                    window_wire.worker_args(__file__, '--watch', str(self.root), str(data), name,
                                            str(row['window']), json.dumps(row['chrome'])),
                    start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, close_fds=True,
                )
        return deadline

    def remaining(self, name, window, chrome, close):
        with self.transaction() as rows:
            row = rows.get(name)
            if (not row or row['window'] != window or row['chrome'] != chrome
                    or row['deadline'] is None):
                return None
            remaining = row['deadline'] - time.time()
            if remaining > 0:
                return remaining
            close(row)
            del rows[name]
            return None

    def watch_deadline(self, command, name, window, chrome):
        """Restart a lost timer, not a close whose outcome is unknown."""
        for attempt in range(3):
            if attempt:
                time.sleep(1)
            try:
                child = subprocess.run(command, stdout=subprocess.PIPE)
            except OSError:
                continue
            if child.returncode == 0:
                return
            if child.stdout:  # The child signalled before sending a close or leave decision.
                break
        # No worker remains, even if the last launch failed before the deadline.
        # Leave the window available for an explicit new timer; never replay a close.
        with self.transaction() as rows:
            row = rows.get(name)
            if (row and row['chrome'] == chrome and row['window'] == window
                    and row['deadline'] is not None):
                row.update(deadline=None, progress='countdown_unconfirmed')


def close_physical(wire, window, *, only=None, children=None, countdown=False, before_close=None):
    # Recheck the containing window immediately before closing each tab. No
    # Browser.close, no front-window selection, no following a moved target.
    def targets():
        return [p['targetId'] for p in wire.call('Target.getTargets')['targetInfos']
                if p['type'] == 'page' and (only is None or p['targetId'] in only)]

    def belongs(target):
        try:
            return window_id(wire, target) == (children or {}).get(target, window)
        except RuntimeError:
            # Chrome may destroy a listed page before the window lookup.
            # Confirm disappearance by ID; never repeat the close command.
            if target in targets():
                raise
            return False

    selected = [target for target in targets() if belongs(target)]
    confirmations = set()
    observers = {}

    def mark_close():
        nonlocal before_close
        if before_close:
            before_close()
            before_close = None

    def timer_call(method, params, sid=None):
        # A page waiting for a leave decision may not acknowledge a command
        # until the decision arrives. Never resend it. Only the browser's
        # beforeunload event authorizes acceptance, and absence proves closure.
        try:
            wire.call(method, params, sid, timeout=.5)
        except TimeoutError:
            pass

    if countdown:
        # Dedicated timer connection only. The page may request confirmation
        # while closing. Never answer a prompt, alert or unrelated window.
        def event(message):
            if (message.get('method') == 'Page.javascriptDialogOpening'
                    and message['params'].get('type') == 'beforeunload'):
                confirmations.add(message.get('sessionId'))
            elif message.get('method') == 'Page.javascriptDialogClosed':
                confirmations.discard(message.get('sessionId'))
        wire.on_event = event
        for target in selected:
            if belongs(target):
                sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
                observers[sid] = target
                timer_call('Page.enable', {}, sid)
    for target in selected:
        if belongs(target):
            if not countdown:
                wire.call('Target.closeTarget', {'targetId': target})
            elif not any(observers.get(sid) == target for sid in confirmations.copy()):
                mark_close()
                timer_call('Target.closeTarget', {'targetId': target})
    end = time.monotonic() + 5
    while any(belongs(target) for target in targets()):
        for sid in confirmations.copy():
            confirmations.discard(sid)
            if sid in observers and belongs(observers[sid]):
                mark_close()
                wire.call('Page.handleJavaScriptDialog', dict(accept=True), sid)
        if time.monotonic() >= end:
            raise RuntimeError('Window closure is not confirmed.')
        time.sleep(.05)


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from original_engine import window_wire
    from relay import consent_guard, startup

    if sys.argv[1] == '--watch':
        root, data, name, window, chrome = sys.argv[2:]
        Windows(root).watch_deadline(window_wire.worker_args(__file__, *sys.argv[2:]),
                                     name, int(window), json.loads(chrome))
        sys.exit(0)

    def expire(row):
        identity = startup.endpoint_identity(Path(sys.argv[2]))
        if process(identity) == row['chrome']:
            channel = row.get('channel') if window_wire.available(row.get('channel')) else None
            if not channel and not row['manual'] and row.get('ax_key'):
                _minimized_windows(identity, restore=row['ax_key'])
            with _connection(Path(sys.argv[2]), identity, channel) as wire:
                close_physical(wire, row['window'], countdown=True,
                               before_close=lambda: print('closing', flush=True))

    ledger = Windows(sys.argv[1])
    while True:
        with consent_guard(Path(sys.argv[2])):
            delay = ledger.remaining(sys.argv[3], int(sys.argv[4]), json.loads(sys.argv[5]), expire)
        if delay is None:
            break
        time.sleep(min(delay, 2))
