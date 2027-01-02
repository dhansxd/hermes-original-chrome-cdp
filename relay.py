"""A session's CDP endpoint. Hermes keeps its native browser driver and helpers.

Only target discovery, target creation and browser-wide commands need mediation.
Page CDP (DOM, Runtime, Input, screenshots, frames, etc.) passes through unchanged,
except window activation and mirrored native keyboard codes on shared macOS Chrome.
This separates cooperative browser sessions; it is not a Python or web security sandbox.
"""
import concurrent.futures
import errno
import json
import logging
import os
import re
import secrets
import threading
import time
import tempfile
from contextlib import closing, contextmanager, suppress
from pathlib import Path

from websockets.sync.client import connect
from websockets.sync.server import serve
from websockets.exceptions import ConnectionClosed

if __package__:
    from .original_engine import window_wire
    from .consent import connect_with_consent, consent_guard
    from . import startup
    from .profiles import get_profile
else:
    from original_engine import window_wire
    from consent import connect_with_consent, consent_guard
    import startup
    from profiles import get_profile


DISCONNECTED = 'Chrome CDP disconnected. The previous browser command was not replayed.'


def task_targets(infos, owned, seed_url, context):
    owned.update(t['targetId'] for t in infos if t.get('type') == 'page'
                 and seed_url and t.get('url') == seed_url)
    # Popups in the same Chrome profile inherit ownership from their opener.
    for _ in range(len(infos)):
        added = {t['targetId'] for t in infos if t.get('type') == 'page'
                 and t.get('browserContextId') == context and t.get('openerId') in owned}
        if added <= owned:
            break
        owned.update(added)
    return [t for t in infos if t['targetId'] in owned]


def _live_children(children, pages):
    # TargetDestroyed may have arrived while detached. Follow only saved
    # opener links, never adopt another page from its openerId.
    links = children.copy()
    for closed in links.keys() - pages:
        parent = links.pop(closed)
        for child, opener in links.items():
            if opener == closed:
                links[child] = parent
    return links


def close_task_targets(wire, inventory):
    # Attached workers can outlive every tab. Only task pages own windows.
    def pages():
        return [t['targetId'] for t in inventory() if t.get('type') == 'page']

    deadline = time.monotonic() + 3
    sent = set()
    remaining = pages()
    while remaining:
        if targets := [target for target in remaining if target not in sent]:
            for target in targets:
                wire.call('Target.closeTarget', {'targetId': target})
            sent.update(targets)
        else:
            time.sleep(.05)
        remaining = pages()
        if time.monotonic() >= deadline:
            break
    return set(remaining)


class RetainedTargetLost(RuntimeError):
    """No page for the selected retained target was attached."""


class CDPError(RuntimeError):
    def __init__(self, error):
        self.error = error
        super().__init__(error.get('message', 'CDP command failed'))


class Connection:
    """One reader, independent outstanding requests; dialogs never block the reader."""
    def __init__(self, ws, on_event):
        self.ws, self.on_event = ws, on_event
        self.lock = threading.Lock()
        self.pending = {}
        self.counter = 0
        self.closed = False
        self.reader = threading.Thread(target=self._read, daemon=True, name='chrome-cdp-reader')
        self.reader.start()

    def _read(self):
        try:
            while True:
                raw = self.ws.recv()
                message = json.loads(raw)
                if 'id' in message:
                    with self.lock:
                        future = self.pending.pop(message['id'], None)
                    if future is not None:
                        future.set_result(message)
                else:
                    self.on_event(message)
        except (ConnectionClosed, OSError):
            pass
        finally:
            with self.lock:
                self.closed = True
                pending, self.pending = self.pending, {}
            for future in pending.values():
                future.set_exception(ConnectionError(DISCONNECTED))

    def call(self, method, params=None, session=None, timeout=30):
        future = concurrent.futures.Future()
        with self.lock:
            if self.closed:
                raise ConnectionError(DISCONNECTED)
            self.counter += 1
            identifier = self.counter
            self.pending[identifier] = future
            message = {'id': identifier, 'method': method, 'params': params or {}}
            if session:
                message['sessionId'] = session
            try:
                self.ws.send(json.dumps(message))
            except (ConnectionClosed, OSError) as exc:
                self.pending.pop(identifier, None)
                raise ConnectionError(DISCONNECTED) from exc
        try:
            result = future.result(timeout)
        finally:
            with self.lock:
                self.pending.pop(identifier, None)
        if 'error' in result:
            raise CDPError(result['error'])
        return result.get('result', {})

    def close(self):
        self.ws.close()
        if threading.current_thread() is not self.reader:
            self.reader.join(2)


@contextmanager
def temporary_focus(current_tab, *, endpoint=None):
    """Temporarily render the current hidden page through its task relay."""
    target = current_tab()['targetId']
    url = endpoint if endpoint is not None else os.environ.get('BU_CDP_WS', '')
    if not re.fullmatch(r'ws://127\.0\.0\.1:\d+/devtools/browser/[\w-]{43}', url):
        raise RuntimeError('Temporary focus requires the original Chrome task relay.')

    # The harness daemon survives a CLI timeout. Give this operation its own
    # client so ChromeSession._client detaches it even if finally cannot run.
    ws = connect(url, proxy=None, close_timeout=1,
                 logger=logging.Logger('original-chrome-focus', logging.CRITICAL + 1))
    with closing(Connection(ws, lambda event: None)) as client:
        sid = client.call('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
        result = client.call('Runtime.evaluate', {'expression': 'document.visibilityState'}, sid)
        hidden = result['result'].get('value') == 'hidden'
        if hidden:
            client.call('Emulation.setFocusEmulationEnabled', {'enabled': True}, sid)
        try:
            if current_tab()['targetId'] != target:
                raise RuntimeError('The browser switched tabs while preparing temporary focus.')
            yield
        finally:
            if hidden:
                # Reset synchronously while the tab is alive. Closing this client
                # also detaches its session if the tab or connection disappeared.
                with suppress(CDPError, ConnectionError, TimeoutError):
                    client.call('Emulation.setFocusEmulationEnabled', {'enabled': False}, sid, timeout=2)


class ChromeSession:
    independent = False

    def __init__(self, data, profile, *, profile_identity=None, desktop=None, check_device=lambda: None):
        self.desktop = desktop
        self.check_device = check_device
        self.data = desktop.guard_key if desktop else Path(data).resolve()
        self.profile = profile
        self.profile_identity = profile_identity
        self.lock = threading.RLock()
        self.dialog_changed = threading.Condition(self.lock)
        self.dialog_sessions = set()
        self.start_lock = threading.Lock()
        self.wire = None
        self.ready = False
        self.error = None
        self.closed = False
        self.owned = set()
        # The relay also owns attached workers. Only pages can anchor a kept window.
        self.owned_pages = set()
        self.cli_closed = set()
        self.borrowed_pages = set()
        self.context = None
        self.initial_target = None
        self.kept_target = None
        self.main_window = self.window_key = self.ledger = None
        self.detach_only = self.manual_window = False
        self.release_on_close = False
        self.interrupted_on_close = False
        self.window_request = None
        self.channel = None
        self.dispatching = {}
        self.children = {}
        self.opening = {}
        self.seed_dir = None
        self.seed_url = None
        self.seed_title = None
        self.identity = None
        self.cleanup_complete = False
        self.cleanup_file = None
        self.clients = {}
        self.live_casts = {}
        self.accepted_client = False
        self.private_phase = False
        self.private_residue = False
        self.path = '/devtools/browser/' + secrets.token_urlsafe(32)
        # No page data in websocket debug logs.
        self.logger = logging.Logger('original-chrome-cdp', logging.CRITICAL + 1)
        self.server = serve(self._client, '127.0.0.1', 0, origins=[None],
                            logger=self.logger, max_size=64 * 1024 * 1024, close_timeout=1)
        # The websockets 15/16 sync server leaves its POSIX wakeup pipe open.
        self.wakeup_pipe = {}
        for name in ('shutdown_watcher', 'shutdown_notifier'):
            fd = getattr(self.server, name, None)
            if isinstance(fd, int):
                self.wakeup_pipe[fd] = os.fstat(fd)
        self.thread = threading.Thread(target=self._serve_endpoint, daemon=True,
                                       name='chrome-session-endpoint')
        try:
            self.thread.start()
        except RuntimeError:
            self._stop_endpoint()
            raise
        self.url = f'ws://127.0.0.1:{self.server.socket.getsockname()[1]}{self.path}'

    @property
    def disconnected(self):
        return self.ready and self.wire.closed

    def temporary_focus(self, current_tab):
        return temporary_focus(current_tab, endpoint=self.url)

    def _resume_page(self, targets):
        pages = [t for t in targets if t['type'] == 'page']
        if not pages:
            return None
        ids = {p['targetId'] for p in pages}
        return (next((p for p in pages if p['targetId'] == self.kept_target), None)
                or next((p for p in pages if p.get('openerId') not in ids), pages[0]))

    def owned_window(self):
        """Choose an owned page for resuming the whole task."""
        with self.start_lock:
            if self.closed or not self.ready or self.disconnected:
                raise RuntimeError('Open the Chrome page before keeping its window.')
            page = self._resume_page(self._inventory())
            if page is None:
                raise RuntimeError('This Chrome window has already closed.')
            return page['targetId'], page.get('title', '')

    def kept_window_exists(self):
        with self.lock:
            if self.closed or not self.ready or self.disconnected or not self.kept_target or not self.owned:
                return False
            if self.kept_target in self.owned:
                return True
        return self._retarget_kept_page(self._inventory())

    def _retarget_kept_page(self, targets):
        with self.lock:
            page = self._resume_page([t for t in targets if t['targetId'] in self.owned])
            if page is None or self.closed:
                return False
            self.kept_target = page['targetId']
            return True

    def _profile(self):
        return self.desktop.profile(self.profile, refresh=True) if self.desktop else get_profile(self.profile, self.data)

    def _identity(self):
        return self.desktop.identity() if self.desktop else startup.endpoint_identity(self.data)

    def _open_seed(self):
        if self.desktop:
            self.seed_url = self.desktop.seed()
            self.identity = self.desktop.launch(self.profile, self.seed_url, self.profile_identity, prepare_attach=True)
            return self.desktop.connect(self.identity, logger=self.logger, max_size=64 * 1024 * 1024)
        self.seed_dir = tempfile.TemporaryDirectory(prefix='hermes-chrome-window-')
        seed_file = Path(self.seed_dir.name) / 'start.html'
        self.seed_title = 'Hermes browser session ' + secrets.token_hex(12)
        seed_file.write_text('<!doctype html><title>' + self.seed_title + '</title>')
        self.seed_url = seed_file.as_uri()
        try:
            endpoint = startup.launch(self.data, self.profile, self.seed_url)
        except startup.ChromeLaunchNotDispatched:
            self.seed_url = None
            self.seed_title = None
            raise
        self.identity = self._identity()
        if self.identity['endpoint'] != endpoint:
            raise RuntimeError('Chrome changed during startup.')
        return self._connect_mac(endpoint)

    def _connect_mac(self, endpoint):
        if self.ledger and self.window_request and not self.closed and not self.manual_window:
            client = window_wire.join_existing(self.channel)
            if client is not None:
                return client
            self.channel, client = window_wire.start(self.ledger.root, self.data, self.identity)
            return client
        return connect_with_consent(endpoint, self.data,
            lambda *a, **kw: connect(*a, **kw, logger=self.logger, max_size=64 * 1024 * 1024))

    def reconnect(self, record, *, selected=None, closing=False, picker=None):
        """Rebind an existing target; never run the seed launcher on this path."""
        with self.start_lock, consent_guard(self.data):
            self.check_device()
            self.detach_only = True
            self.identity = self._identity()
            if [self.identity['pid'], self.identity['started']] != record['chrome']:
                raise RuntimeError('The original Chrome process has ended.')
            self.channel = record.get('channel')
            self.manual_window = record['manual']
            pending = picker.manual_wire if self.manual_window and picker else None
            if pending and pending[0] == self.identity and not pending[1].closed:
                self.wire = pending[1]
                picker.manual_wire = None
                self.wire.on_event = self._event
            else:
                client = window_wire.join_existing(self.channel)
                if client is None:
                    self.channel = None
                    if self.ledger and record.get('ax_key'):
                        self.ledger.prepare_reconnect(self.identity, record)
                    client = self._connect_mac(self.identity['endpoint'])
                self.wire = Connection(client, self._event)
            pages = self.wire.call('Target.getTargets')['targetInfos']
            owned = {p['targetId'] for p in pages if p.get('type') == 'page'
                     and p.get('browserContextId') == record['context'] and p['targetId'] in record['tabs']}
            target = record['target']
            if closing and not record['manual']:
                # A close by retained session ID concerns this original window.
                # The surviving tab only anchors its ownership check, not a page action.
                locations = record.get('child_windows', {})
                owned = {t for t in owned if self.wire.call(
                    'Browser.getWindowForTarget', {'targetId': t})['windowId'] == locations.get(t, record['window'])}
                if target not in owned and self.ledger.can_select_tab(record):
                    target = next(iter(owned), None)
            elif (selected in owned and self.ledger and self.ledger.can_select_tab(record)
                    and not any(p['targetId'] == target for p in pages)):
                # Only an explicit inspect of a surviving owned tab. The
                # original ledger record is still required by reattach.
                target = selected
            if target not in owned:
                raise RetainedTargetLost('The selected Chrome tab is no longer open.')
            self.context = record['context']
            self.owned.update(owned)
            self.owned_pages.update(owned)
            self.children = _live_children(record.get('children', {}), owned)
            self.kept_target = self.initial_target = target
            self.wire.call('Target.setDiscoverTargets', {'discover': True})
            self.check_device()
            self.ready = True

    def reconnect_active(self):
        """A transport failure alone never authorizes a replacement page."""
        with self.start_lock, consent_guard(self.data):
            self.check_device()
            if self.closed or not self.window_key:
                raise RuntimeError('The task is no longer active.')
            if self.disconnected:
                if not startup.process_alive(self.identity):
                    return []
                current = self._identity()
                if current != self.identity:
                    raise RuntimeError('The original Chrome endpoint changed.')
                self.wire = Connection(self._connect_mac(current['endpoint']), self._event)
                self.wire.call('Target.setDiscoverTargets', {'discover': True})
            pages = [t for t in self._inventory() if t.get('type') == 'page']
            with self.lock:
                self.owned_pages.intersection_update(p['targetId'] for p in pages)
                self.children = _live_children(self.children, self.owned_pages)
            return pages

    def replace_missing_window(self):
        """Only an active owner can retire a lost window. Never carry over its deadline."""
        with self.start_lock:
            if self.closed or not self.window_key:
                raise RuntimeError('No active window to recover.')
            self.check_device()
            if self.wire and not self.wire.closed:
                if any(p['type'] == 'page' for p in self._inventory()):
                    raise RuntimeError('A task page still exists.')
                self.wire.close()
            self.ledger.discard(self)
            self.window_key = self.wire = self.initial_target = self.kept_target = None
            self.channel = None
            self.main_window = self.identity = self.context = None
            self.ready = self.manual_window = self.detach_only = False
            self.owned.clear()
            self.owned_pages.clear()
            self.children.clear()
            self.opening.clear()
            if self.seed_dir:
                self.seed_dir.cleanup()
                self.seed_dir = None
            self.seed_url = self.seed_title = None
        self._start()

    def verify_manual_profile(self, record):
        """Check the directory in a disposable tab, never navigate the user's page."""
        target = record['target']
        if (self.wire.call('Browser.getWindowForTarget', {'targetId': target})['windowId']
                != record['window']):
            raise RuntimeError('The selected tab changed windows.')
        probe = self._open_owned_tab(target, 'chrome://version/')['targetId']
        try:
            sid = self.wire.call('Target.attachToTarget', {'targetId': probe, 'flatten': True})['sessionId']
            try:
                deadline = time.monotonic() + 6
                while time.monotonic() < deadline:
                    info = self.wire.call('Target.getTargetInfo', {'targetId': probe})['targetInfo']
                    if info.get('url') == 'chrome://version/' and info.get('browserContextId') == self.context:
                        path = self.wire.call('Runtime.evaluate', {
                            'expression': 'document.getElementById("profile_path")?.textContent || ""',
                            'returnByValue': True}, sid)['result'].get('value')
                        if path and Path(path).resolve() == self.data / self.profile:
                            self.check_device()
                            return
                    time.sleep(.05)
                raise RuntimeError('The selected manual window does not match the Chrome profile.')
            finally:
                self.wire.call('Target.detachFromTarget', {'sessionId': sid})
        finally:
            self.wire.call('Target.closeTarget', {'targetId': probe})

    def _start(self):
        with self.start_lock:
            self.check_device()
            if self.closed:
                raise RuntimeError('Browser session is closed.')
            if self.error:
                raise RuntimeError(self.error)
            if self.wire:
                if self.wire.closed:
                    raise ConnectionError(DISCONNECTED)
                return
            try:
                with consent_guard(self.data, timeout=150 if self.desktop else 60):
                    self.check_device()
                    if (self.profile_identity is not None
                            and self._profile().identity != self.profile_identity):
                        raise RuntimeError('The selected Chrome profile was replaced before startup.')
                    self.wire = Connection(self._open_seed(), self._event)
                    deadline = time.monotonic() + (6 if self.desktop else 0)
                    while True:
                        targets = self.wire.call('Target.getTargets')['targetInfos']
                        seeds = [t for t in targets if t.get('type') == 'page' and t.get('url') == self.seed_url]
                        if seeds or time.monotonic() >= deadline:
                            break
                        time.sleep(.1)
                    if len(seeds) != 1:
                        raise RuntimeError('The requested Chrome window could not be identified.')
                    target = seeds[0]['targetId']
                    self.owned.add(target)
                    self.owned_pages.add(target)
                    self.context = seeds[0].get('browserContextId')
                    sid = self.wire.call('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
                    self.wire.call('Page.navigate', {'url': 'chrome://version/'}, sid)
                    deadline = time.monotonic() + 6
                    actual = ''
                    while time.monotonic() < deadline:
                        actual = self.wire.call('Runtime.evaluate', {
                            'expression': 'document.getElementById("profile_path")?.textContent || ""',
                            'returnByValue': True}, sid).get('result', {}).get('value', '')
                        if actual:
                            break
                        time.sleep(.05)
                    matches = actual and (self.desktop.profile_matches(actual, self.profile) if self.desktop
                                          else Path(actual).resolve() == self.data / self.profile)
                    if not matches:
                        raise RuntimeError('Chrome opened a different profile; no browsing was performed.')
                    self.wire.call('Page.navigate', {'url': 'about:blank'}, sid)
                    deadline = time.monotonic() + 6
                    while self.wire.call('Target.getTargetInfo', {'targetId': target})['targetInfo'].get('url') != 'about:blank':
                        if time.monotonic() >= deadline:
                            raise RuntimeError('The startup page has not finished its initial navigation.')
                        time.sleep(.05)
                    self.wire.call('Target.detachFromTarget', {'sessionId': sid})
                    self.wire.call('Target.setDiscoverTargets', {'discover': True})
                    # A matching chrome://version path cannot detect a directory
                    # replaced while Chrome was opening or awaiting consent.
                    if self.cleanup_file is not None:
                        self.check_device()
                        self._retry_windows_cleanup()
                    self.check_device()
                    self.initial_target = target
                    if self.window_request is not None:
                        self.ledger.claim(self, *self.window_request)
                    self.ready = True
            except startup.ChromeProfileNotice:
                # Nothing was sent. A later call can check Chrome again in this same session.
                self.seed_dir.cleanup()
                self.seed_dir = None
                raise
            except Exception as exc:
                self.error = str(exc)
                if self.seed_url and self.identity is None:
                    try:
                        self.identity = self._identity()
                    except Exception:
                        pass  # Cleanup retains the unresolved seed until ownership can be verified.
                self._save_windows_cleanup()
                raise

    def _inventory(self, wire=None):
        infos = (wire or self.wire).call('Target.getTargets')['targetInfos']
        with self.lock:
            if self.ledger is None:
                targets = task_targets(infos, self.owned, self.seed_url, self.context)
            else:
                # A manual link from an agent page has the same openerId as a
                # task popup. Never infer authorship from that field at cleanup.
                if self.seed_url:
                    self.owned.update(t['targetId'] for t in infos if t.get('url') == self.seed_url)
                targets = [p for p in infos if p['targetId'] in self.owned]
            self.owned_pages.update(t['targetId'] for t in targets if t.get('type') == 'page')
            return targets

    def _command_targets(self):
        # A client cannot use even its previously owned inventory once the
        # binding has changed. Cleanup still needs _inventory on the old wire.
        targets = self._inventory()
        self.check_device()
        return targets

    def _open_owned_tab(self, parent, url):
        # Target.createTarget cannot address a specific Chrome window by ID.
        # Opening from an owned page keeps ordinary tabs together. The marker
        # and opener also identify the child if Chrome gives it another window.
        marker = 'about:blank#original-chrome-' + secrets.token_hex(16)
        session = self.wire.call('Target.attachToTarget', {'targetId': parent, 'flatten': True})['sessionId']
        try:
            frame = self.wire.call('Page.getFrameTree', {}, session)['frameTree']['frame']['id']
            world = self.wire.call('Page.createIsolatedWorld', {'frameId': frame}, session)
            self.check_device()
            opened = self.wire.call('Runtime.evaluate', {
                'contextId': world['executionContextId'], 'userGesture': True, 'returnByValue': True,
                'expression': 'Boolean(window.open(' + json.dumps(marker) + ', "_blank"))',
            }, session)
            if not opened.get('result', {}).get('value'):
                raise RuntimeError('Chrome could not open a tab in the task window.')
        finally:
            self.wire.call('Target.detachFromTarget', {'sessionId': session})
        deadline = time.monotonic() + 5
        while True:
            infos = self.wire.call('Target.getTargets')['targetInfos']
            target = next((t['targetId'] for t in infos if t.get('url') == marker
                           and t.get('openerId') == parent and t.get('browserContextId') == self.context), None)
            if target:
                with self.lock:
                    self.owned.add(target)
                    self.owned_pages.add(target)
                break
            if time.monotonic() >= deadline:
                raise RuntimeError('Chrome did not identify the new task tab.')
            time.sleep(.05)
        session = self.wire.call('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
        try:
            self.wire.call('Runtime.evaluate', {'expression': 'window.opener = null'}, session)
            # Retain the already owned blank page for cleanup, never forward a
            # destination admitted against a different profile or device.
            self.check_device()
            self.wire.call('Page.navigate', {'url': url or 'about:blank'}, session)
        finally:
            self.wire.call('Target.detachFromTarget', {'sessionId': session})
        return {'targetId': target}

    def _create_profile_target(self, params):
        """Open a page in the selected persistent profile through Chrome's own singleton."""
        if not self.seed_url or self._identity() != self.identity:
            raise RuntimeError('Chrome identity changed before profile window creation.')
        if (self.profile_identity is not None
                and self._profile().identity != self.profile_identity):
            raise RuntimeError('The selected Chrome profile was replaced before window creation.')
        self.check_device()
        if self.desktop:
            if self.desktop.launch(self.profile, self.seed_url, self.profile_identity) != self.identity:
                raise RuntimeError('Chrome changed during profile window creation.')
        else:
            arguments = [str(startup.CHROME / 'Contents/MacOS/Google Chrome'),
                         f'--user-data-dir={self.data}', f'--profile-directory={self.profile}',
                         '--new-window', self.seed_url]
            startup.notify_running_chrome(self.data, (self.identity['pid'], self.identity['started']), arguments)
        deadline = time.monotonic() + 20
        while True:
            matches = [t for t in self._inventory() if t.get('url') == self.seed_url]
            if matches:
                break
            if time.monotonic() >= deadline:
                raise RuntimeError('The requested profile window is unresolved. Inspect this session before creating another window.')
            time.sleep(.05)
        if len(matches) != 1 or matches[0].get('browserContextId') != self.context:
            raise RuntimeError('Chrome opened a different or ambiguous profile window.')
        target = matches[0]['targetId']
        attached = self.wire.call('Target.attachToTarget', {'targetId': target, 'flatten': True})['sessionId']
        try:
            self.check_device()
            self.wire.call('Page.navigate', {'url': params.get('url') or 'about:blank'}, attached)
            while any(t['targetId'] == target and t.get('url') == self.seed_url for t in self._inventory()):
                if time.monotonic() >= deadline:
                    raise RuntimeError('The new profile window has not finished its initial navigation.')
                time.sleep(.05)
        finally:
            self.wire.call('Target.detachFromTarget', {'sessionId': attached})
        bounds = {key: params[key] for key in ('left', 'top', 'width', 'height') if key in params}
        if bounds or 'windowState' in params:
            window = self.wire.call('Browser.getWindowForTarget', {'targetId': target})['windowId']
            if bounds:
                self.check_device()
                self.wire.call('Browser.setWindowBounds', {'windowId': window, 'bounds': bounds})
            if 'windowState' in params:
                self.check_device()
                self.wire.call('Browser.setWindowBounds', {'windowId': window,
                               'bounds': {'windowState': params['windowState']}})
        return {'targetId': target}

    def _event(self, message):
        method, params = message.get('method'), message.get('params', {})
        sid = message.get('sessionId')
        info = params.get('targetInfo', {})
        target = info.get('targetId') or params.get('targetId')
        with self.lock:
            # A viewer has its own flattened session. Never forward its
            # JPEGs to a Browser Use client or wait for a reply on this reader.
            cast = getattr(self, 'live_casts', {}).get(sid)
            if cast is not None:
                cast.event(method, params)
                return
            if self.ledger and method == 'Page.windowOpen':
                parent = next((tabs[sid] for tabs in self.clients.values() if sid in tabs), None)
                if parent in self.owned_pages:
                    # Several windowOpen events may precede the corresponding
                    # targetCreated events, including repeated destinations.
                    key = hash(params.get('url', ''))
                    if parent in self.dispatching.values() or params.get('userGesture') is False:
                        self.opening.setdefault(parent, []).append(key)
                    elif parent in self.opening:
                        # A manual click makes matching receipts ambiguous.
                        self.opening[parent] = [k for k in self.opening[parent] if k != key]
                        if not self.opening[parent]:
                            del self.opening[parent]
            parent = info.get('openerId')
            pending = self.opening.get(parent, ())
            if (method == 'Target.targetCreated' and info.get('type') == 'page'
                    and info.get('browserContextId') == self.context and parent in self.owned
                    and (self.ledger is None or parent in self.dispatching.values()
                         or hash(info.get('url', '')) in pending)):
                key = hash(info.get('url', ''))
                if key in pending:
                    pending.remove(key)
                    if not pending:
                        del self.opening[parent]
                if self.ledger:
                    self.children[target] = parent
                self.owned.add(target)
                self.owned_pages.add(target)
            # The private attachment has no websocket client. Track only its modal state.
            if sid and sid == getattr(self, 'private_observer', None):
                if method == 'Page.javascriptDialogOpening':
                    self.dialog_sessions.add(sid)
                    self.dialog_changed.notify_all()
                elif method == 'Page.javascriptDialogClosed':
                    self.dialog_sessions.discard(sid)
            clients = list(self.clients.items())
            for ws, sessions in clients:
                if sid in sessions and method == 'Target.attachedToTarget':
                    if self.ledger and info.get('type') == 'page' and target not in self.owned:
                        continue
                    sessions[params['sessionId']] = target
                    self.owned.add(target)
                    if info.get('type') == 'page':
                        self.owned_pages.add(target)
                visible = sid in sessions if sid else target in self.owned
                if visible:
                    if method == 'Page.javascriptDialogOpening':
                        self.dialog_sessions.add(sid)
                        self.dialog_changed.notify_all()
                    elif method == 'Page.javascriptDialogClosed':
                        self.dialog_sessions.discard(sid)
                    try:
                        ws.send(json.dumps(message))
                    except Exception:
                        pass
            if method == 'Target.targetDestroyed':
                self.opening.pop(target, None)
                parent = self.children.pop(target, None)
                if parent in self.owned:
                    # A popup can close itself after opening another one.
                    for child, opener in self.children.items():
                        if opener == target:
                            self.children[child] = parent
                self.owned.discard(target)
                self.owned_pages.discard(target)
                self.borrowed_pages.discard(target)
            elif method == 'Target.detachedFromTarget':
                self.dialog_sessions.discard(params.get('sessionId'))

    def command(self, client, method, params, sid=None):
        self._start()
        with self.lock:
            if self.closed:
                raise RuntimeError('Browser session is closed.')
            if getattr(self, 'private_phase', False) or getattr(self, 'private_residue', False):
                raise RuntimeError('The task is currently private.')
            sessions = self.clients[client]
            if sid and sid not in sessions:
                raise RuntimeError('CDP session does not belong to this connection.')
        if method in {'Browser.close', 'Browser.crash', 'Browser.crashGpuProcess',
                      'Browser.setDownloadBehavior', 'Browser.resetPermissions', 'Browser.grantPermissions',
                      'Browser.setPermission', 'Network.clearBrowserCookies', 'Network.clearBrowserCache'}:
            raise RuntimeError('This browser-wide operation would affect other Chrome users.')
        if method == 'Target.getTargets':
            return {'targetInfos': self._command_targets()}
        if method == 'Target.getBrowserContexts':
            return {'browserContextIds': [self.context] if self.context else []}
        if method == 'Target.setDiscoverTargets':
            return {}  # Already enabled on our upstream connection; events are filtered.
        if method == 'Target.createTarget':
            if params.get('browserContextId', self.context) != self.context:
                raise RuntimeError('Cannot create a target in another Chrome profile.')
            bootstrap = (params.get('url') == 'about:blank' and not params.get('newWindow')
                         and set(params) <= {'url', 'background', 'browserContextId', 'newWindow'})
            if self.desktop and bootstrap and self.initial_target:
                # Returning our existing page does not start Chrome or change
                # consent while another Windows session is still attaching.
                targets = self._command_targets()
                with self.lock:
                    initial = self.initial_target
                    if (not self.closed and initial and not self.kept_target and
                            any(t['targetId'] == initial and t.get('url') == 'about:blank' and
                                t.get('browserContextId') == self.context for t in targets)):
                        self.initial_target = None
                        return {'targetId': initial}
            with consent_guard(self.data):
                self.check_device()
                # Cleanup uses this same guard. A queued create must recheck admission
                # after acquiring it so no window can appear after the final inventory.
                if self.closed:
                    raise RuntimeError('Browser session is closed.')
                targets = self._command_targets()
                if self.kept_target and bootstrap and not sessions:
                    if self._retarget_kept_page(targets):
                        return {'targetId': self.kept_target}
                    raise RuntimeError('The kept Chrome window has closed.')
                if self.seed_url and any(t.get('url') == self.seed_url for t in targets):
                    raise RuntimeError('Inspect the original pending profile window before creating another window.')
                # The named native driver requests its first dedicated page here.
                # This endpoint already owns an exclusive, verified startup page.
                initial, self.initial_target = self.initial_target, None
                if (bootstrap
                        and any(t['targetId'] == initial and t.get('type') == 'page'
                                and t.get('url') == 'about:blank' and t.get('browserContextId') == self.context
                                for t in targets)):
                    return {'targetId': initial}
                pages = [t['targetId'] for t in targets if t.get('type') == 'page']
                if (pages and 'url' in params and not params.get('newWindow')
                        and set(params) <= {'url', 'background', 'browserContextId', 'newWindow'}):
                    parent = sessions.get(sid)
                    return self._open_owned_tab(parent if parent in pages else pages[0], params['url'])
                creation = dict(params, newWindow=True, background=True)
                if self.context:
                    creation['browserContextId'] = self.context
                try:
                    result = self.wire.call(method, creation)
                except CDPError as error:
                    # Chromium resolves persistent context IDs against the last-used profile.
                    # This exact refusal precedes creation, so the native profile launch is safe.
                    if (not self.context or error.error.get('code') != -32000
                            or error.error.get('message') != 'Failed to find browser context with id ' + self.context
                            or any(params.get(key) for key in ('forTab', 'hidden', 'enableBeginFrameControl'))):
                        raise
                    result = self._create_profile_target(params)
                with self.lock:
                    self.owned.add(result['targetId'])
                    if not params.get('forTab'):
                        self.owned_pages.add(result['targetId'])
                return result
        if method in {'Target.attachToTarget', 'Target.getTargetInfo', 'Target.closeTarget',
                      'Target.activateTarget', 'Browser.getWindowForTarget'}:
            target = params.get('targetId') or sessions.get(sid)
            if target not in {t['targetId'] for t in self._command_targets()}:
                # Frame targets discovered through this client's page attachment also belong to it.
                if target not in sessions.values():
                    raise RuntimeError('Chrome target does not belong to this browser session.')
            params = dict(params, targetId=target)
            if method == 'Target.attachToTarget':
                params['flatten'] = True
            if method == 'Target.activateTarget' and not self.independent:
                # Native provider helpers also serve cloud browsers and activate tabs.
                # Owned CDP attachments work while real Chrome stays in the background.
                return {}
            if method == 'Target.closeTarget':
                with consent_guard(self.data):
                    self.check_device()
                    if target == self.kept_target:
                        raise RuntimeError('Use close_window to close the kept Chrome window.')
                    result = self.wire.call(method, params)
                    if self.independent and result.get('success'):
                        self.cli_closed.add(target)
            else:
                result = self.wire.call(method, params)
            if method in {'Target.getTargetInfo', 'Browser.getWindowForTarget'}:
                self.check_device()
            if method == 'Target.attachToTarget':
                try:
                    self.check_device()
                    with self.lock:
                        if client not in self.clients:
                            raise ConnectionError('Browser client disconnected during attachment.')
                        sessions[result['sessionId']] = target
                except Exception:
                    with suppress(CDPError, ConnectionError, TimeoutError):
                        self.wire.call('Target.detachFromTarget', {'sessionId': result['sessionId']}, timeout=2)
                    raise
                # Keep cross-origin iframe targets discoverable to native helpers.
                # This attaches children of this page, never other browser windows.
                self.wire.call('Target.setAutoAttach', {
                    'autoAttach': True, 'waitForDebuggerOnStart': False, 'flatten': True,
                    'filter': [{'type': 'iframe'}, {'exclude': True}]}, result['sessionId'])
            return result
        if method == 'Target.detachFromTarget':
            if params.get('sessionId') not in sessions:
                raise RuntimeError('CDP session does not belong to this connection.')
            return self.wire.call(method, params)
        if method.startswith('Target.'):
            if method == 'Target.setAutoAttach' and sid:
                return self.wire.call(method, params, sid)
            raise RuntimeError('Use an owned page attachment for this Target operation.')
        if method.startswith('Browser.'):
            if method not in {'Browser.getVersion', 'Browser.getWindowBounds', 'Browser.setWindowBounds'}:
                raise RuntimeError('Unsupported browser-wide operation on shared Chrome.')
            if method != 'Browser.getVersion':
                windows = {self.wire.call('Browser.getWindowForTarget', {'targetId': t['targetId']})['windowId']
                           for t in self._command_targets() if t.get('type') == 'page'}
                if self.ledger and method == 'Browser.setWindowBounds':
                    windows.intersection_update({self.main_window})
                if params.get('windowId') not in windows:
                    raise RuntimeError('Chrome window does not belong to this browser session.')
                self.check_device()
            result = self.wire.call(method, params)
            if method == 'Browser.getWindowBounds':
                self.check_device()
            return result
        if not sid:
            raise RuntimeError('This command requires an owned page attachment.')
        if (not self.desktop and method == 'Input.dispatchKeyEvent' and 'nativeVirtualKeyCode' in params
                and params['nativeVirtualKeyCode'] == params.get('windowsVirtualKeyCode')):
            # The native helper mirrors Win32 codes into this macOS-only field.
            # Omit that encoding so unhandled page keys cannot reach Cocoa menus.
            params = {key: value for key, value in params.items() if key != 'nativeVirtualKeyCode'}
        if method == 'Page.bringToFront' and not self.independent:
            return {}
        if self.ledger and (method in ('Input.dispatchMouseEvent', 'Input.dispatchKeyEvent', 'Page.navigate')
                            or method in ('Runtime.evaluate', 'Runtime.callFunctionOn')
                            and (params.get('userGesture') or '.click(' in params.get('expression', ''))):
            token = object()
            with self.lock:
                self.dispatching[token] = sessions.get(sid)
            try:
                return self.wire.call(method, params, sid, timeout=None)
            finally:
                with self.lock:
                    self.dispatching.pop(token, None)
        # The native client owns the operation deadline. A resource download or
        # awaited script may legitimately exceed the transport's setup budget.
        return self.wire.call(method, params, sid, timeout=None)

    def _client(self, ws):
        if ws.request.path != self.path:
            ws.close(1008, 'Unknown browser session')
            return
        with self.lock:
            closed = (self.closed or getattr(self, 'private_phase', False)
                      or getattr(self, 'private_residue', False))
            if not closed:
                self.clients[ws] = {}
                self.accepted_client = True
        if closed:
            ws.close(1001, 'Browser session is closed.')
            return

        def respond(request):
            reply = {'id': request.get('id')}
            try:
                reply['result'] = self.command(ws, request['method'], request.get('params') or {},
                                               request.get('sessionId'))
            except CDPError as exc:
                reply['error'] = exc.error
            except Exception as exc:
                reply['error'] = {'code': -32000, 'message': str(exc)}
            if request.get('sessionId'):
                reply['sessionId'] = request['sessionId']
            ws.send(json.dumps(reply))

        def completed(_):
            with self.dialog_changed:
                self.dialog_changed.notify_all()

        # A dialog can suspend a page command until the client sends its answer.
        # Keep normal requests ordered. Harness uses target discovery to resume
        # the same daemon before it can inspect or answer the pending dialog.
        worker = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix='chrome-client')
        last = None
        try:
            for raw in ws:
                request = json.loads(raw)
                if request['method'] in {'Target.getTargets', 'Target.getTargetInfo', 'Page.handleJavaScriptDialog'}:
                    with self.dialog_changed:
                        if last is not None and not last.done():
                            last.add_done_callback(completed)
                            self.dialog_changed.wait_for(lambda: last.done() or self.closed or
                                                         not self.dialog_sessions.isdisjoint(self.clients[ws]))
                    respond(request)
                else:
                    last = worker.submit(respond, request)
        finally:
            worker.shutdown(wait=False, cancel_futures=True)
            with self.lock:
                sessions = self.clients.pop(ws, {})
                self.dialog_sessions.difference_update(sessions)
            if self.wire and not self.wire.closed:
                for sid in sessions:
                    try:
                        self.wire.call('Target.detachFromTarget', {'sessionId': sid}, timeout=2)
                    except Exception:
                        pass

    def _save_windows_cleanup(self):
        if self.cleanup_file is None or not (self.owned or self.seed_url):
            return
        path = self.cleanup_file
        temporary = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as output:
                    temporary = Path(output.name)
                    json.dump({'identity': self.identity, 'seed': self.seed_url,
                               'targets': sorted(self.owned), 'context': self.context}, output)
                temporary.replace(path)
            finally:
                if temporary:
                    temporary.unlink(missing_ok=True)
        except OSError:
            logging.getLogger(__name__).warning('Could not save pending Windows Chrome window cleanup.')

    def _retry_windows_cleanup(self):
        if self.cleanup_file is None:
            return
        # Only failed or closing sessions write records. Reuse this approved connection.
        for path in self.cleanup_file.parent.glob('*.json'):
            if path == self.cleanup_file or path.is_symlink() or not re.fullmatch('[a-f0-9]{32}', path.stem):
                continue
            try:
                record = json.loads(path.read_text())
                identity, seed, targets = record['identity'], record['seed'], record['targets']
                if (not isinstance(targets, list)
                        or any(not isinstance(t, str) or not re.fullmatch('[a-f0-9A-F]{32}', t) for t in targets)
                        or (seed is not None and (not isinstance(seed, str)
                            or not re.fullmatch('data:text/plain,Hermes-Chrome-[a-f0-9]{32}', seed)))
                        or (identity is not None and not isinstance(identity, dict))
                        or (targets and identity is None)
                        or (seed is not None and seed == self.seed_url) or self.owned.intersection(targets)):
                    continue
                if identity is not None and identity != self.identity:
                    cleared = not self.desktop.process_alive(identity)
                else:
                    owned = set(targets)

                    def inventory():
                        infos = self.wire.call('Target.getTargets')['targetInfos']
                        return task_targets(infos, owned, seed, record['context'])

                    cleared = not close_task_targets(self.wire, inventory)
                if cleared:
                    path.unlink(missing_ok=True)
            except (OSError, ValueError, KeyError, TypeError, RuntimeError, TimeoutError):
                continue  # Leave the record for another verified connection.

    def _recover_windows_cleanup(self):
        with consent_guard(self.data):
            if self.identity and not self.desktop.process_alive(self.identity):
                return True
            current = self.desktop.identity()
            if self.identity is not None and current != self.identity:
                return False
            if not self.owned:
                return self.desktop.close_seed(current, self.seed_url)
            if self.identity is None:
                return False
            # These target IDs came from a previously approved CDP connection.
            wire = Connection(self.desktop.connect_cleanup(
                current, logger=self.logger, max_size=64 * 1024 * 1024), lambda event: None)
            try:
                return not close_task_targets(wire, lambda: self._inventory(wire))
            finally:
                wire.close()

    def _recover_mac_cleanup(self):
        if self.identity and not startup.process_alive(self.identity):
            return True
        with consent_guard(self.data):
            if not self.owned:
                return startup.close_seed_tab(self.data, self.identity, self.seed_url, self.seed_title)
            if not self.identity or not self.identity.get('endpoint') or self._identity() != self.identity:
                return False
            wire = Connection(self._connect_mac(self.identity['endpoint']), lambda event: None)
            try:
                if self._identity() != self.identity:
                    return False
                return not close_task_targets(wire, lambda: self._inventory(wire))
            finally:
                wire.close()

    def _serve_endpoint(self):
        try:
            self.server.serve_forever()
        except OSError as exc:
            # websockets handles shutdown before fileno() (ValueError). On
            # kqueue, shutdown between fileno() and registration gives EBADF.
            if exc.errno != errno.EBADF or not self.closed or self.server.socket.fileno() != -1:
                raise

    def _stop_endpoint(self):
        if self.thread.is_alive():
            self.server.shutdown()
            self.thread.join(2)
            if self.thread.is_alive():
                return False
        self.server.socket.close()
        for fd, identity in list(self.wakeup_pipe.items()):
            try:
                # A released descriptor may already belong to another task.
                if os.path.samestat(identity, os.fstat(fd)):
                    os.close(fd)
            except OSError as exc:
                if exc.errno != errno.EBADF:
                    raise
            del self.wakeup_pipe[fd]
        return True

    def close(self, cleanup_wire=None):
        with self.start_lock:
            if self.cleanup_complete:
                return True
            with self.lock:
                self.closed = True
                self.dialog_changed.notify_all()
                # A manually opened tab was lent to this turn, not created by it.
                self.owned.difference_update(self.borrowed_pages)
                self.owned_pages.difference_update(self.borrowed_pages)
                self.borrowed_pages.clear()
                self._save_windows_cleanup()
            success = True
            wire = self.wire if self.wire and not self.wire.closed else cleanup_wire
            if wire and not self.detach_only:
                try:
                    with consent_guard(self.data):
                        remaining = close_task_targets(wire, lambda: self._inventory(wire))
                        with self.lock:
                            self.owned.intersection_update(remaining)
                            self.owned_pages.intersection_update(remaining)
                        success = not self.owned
                except Exception:
                    success = False
            if not self.detach_only and (self.owned or self.seed_url) and (wire is None or not success and wire.closed):
                try:
                    success = self._recover_windows_cleanup() if self.desktop else self._recover_mac_cleanup()
                except Exception:
                    success = False
            if success:
                if self.window_key:
                    if self.release_on_close or self.interrupted_on_close:
                        # Unload must not move interrupted work back to a previously parked tab.
                        target = None if self.interrupted_on_close else self.kept_target
                        self.ledger.checkpoint(self, target=target, keep=self.release_on_close,
                                               release=True, interrupted=self.interrupted_on_close)
                    else:
                        self.ledger.discard(self)
                    self.window_key = None
                # The seed is gone even if a later local transport close needs another attempt.
                self.owned.clear()
                self.owned_pages.clear()
                self.seed_url = None
                if self.cleanup_file is not None:
                    try:
                        self.cleanup_file.unlink(missing_ok=True)
                    except OSError:
                        success = False
            with self.lock:
                clients = list(self.clients)
            for client in clients:
                try:
                    client.close()
                except Exception:
                    success = False
            if self.wire and not self.wire.closed:
                try:
                    self.wire.close()
                except Exception:
                    success = False
            try:
                if not self._stop_endpoint():
                    success = False
            except Exception:
                success = False
            if success and self.seed_dir:
                try:
                    self.seed_dir.cleanup()
                except Exception:
                    success = False
            self.cleanup_complete = success
            return success
