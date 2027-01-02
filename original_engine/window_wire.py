"""A window owns its Chrome socket. Hermes turns own only local relay clients."""
import json
import logging
import os
from pathlib import Path
import socket
import sqlite3
import struct
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import closing, nullcontext, suppress

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect, unix_connect
from websockets.sync.server import unix_serve


LOG = logging.Logger('original-chrome-window', logging.CRITICAL + 1)
OPTIONS = dict(logger=LOG, compression=None, max_size=64 * 1024 * 1024, close_timeout=1)


def available(channel):
    return bool(channel and Path(channel).is_socket())


def _prepare_local_socket(sock):
    # Both sync WebSocket peers hold a protocol lock during sendall. A CLI
    # query crossing a Chrome event can fill both 8 KiB macOS Unix queues.
    if sock.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF) < 65536:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 65536)
    # Bound stalled writes only. Idle reads and Chrome's CDP socket are untouched.
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack('@ll', 5, 0))


def join(channel):
    # The socket is inside a per-window 0700 directory. No TCP listener or
    # address in tool output. Only the existing relay interprets page commands.
    client = unix_connect(channel, open_timeout=5, **OPTIONS)
    try:
        _prepare_local_socket(client.socket)
    except OSError:
        client.close()
        raise
    return client


def join_existing(channel):
    if available(channel):
        try:
            return join(channel)
        except FileNotFoundError:
            return None
        except ConnectionRefusedError:
            # The active relay won consent_guard before the supervisor. Retire
            # only its dead socket so they cannot both replace this connection.
            path = Path(channel)
            if path.is_socket() and path.name == 'cdp' and path.parent.name.startswith('ocw-'):
                path.unlink(missing_ok=True)
            return None


def worker_args(script, *args):
    # Hermes Main can load its venv through PYTHONPATH. Keep -I and pass only
    # the package roots used by the transport and process identity checks.
    import psutil
    import websockets

    roots = list(dict.fromkeys(str(Path(m.__file__).resolve().parents[1]) for m in (websockets, psutil)))
    boot = ('import json,runpy,sys; sys.path.extend(json.loads(sys.argv.pop(1))); '
            'runpy.run_path(sys.argv.pop(1), run_name="__main__")')
    return [sys.executable, '-I', '-B', '-c', boot, json.dumps(roots), str(Path(script).resolve()), *args]


def start(root, data, identity):
    """Called under the relay's consent_guard, through handshake completion."""
    child = subprocess.Popen(
        worker_args(__file__),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        close_fds=True, start_new_session=True, text=True,
        env={k: os.environ[k] for k in ('HOME', 'LANG', 'LC_ALL', 'TMPDIR', 'PATH') if k in os.environ},
    )
    threading.Thread(target=child.wait, daemon=True).start()
    with child.stdin, child.stdout:
        child.stdin.write(json.dumps([str(root.resolve()), str(data), identity]) + '\n')
        child.stdin.flush()
        result = json.loads(child.stdout.readline() or '{}')
    if 'channel' not in result:
        raise RuntimeError(result.get('error', 'Chrome window transport did not start.'))
    return result['channel'], join(result['channel'])


class WindowWire:
    """Multiplex inventory, countdown and the one admitted writer, not actions."""
    def __init__(self, ws):
        self.ws = ws
        self.lock = threading.RLock()
        self.serial = 0
        self.clients = set()
        self.pending = {}
        self.attached = {}
        self.used = threading.Event()
        self.destroyed = threading.Event()

    def send(self, client, message):
        with self.lock:
            self.serial += 1
            if client:
                self.pending[self.serial] = (client, message['id'], message['method'])
            message['id'] = self.serial
            self.ws.send(json.dumps(message))

    def serve(self, client):
        _prepare_local_socket(client.socket)
        with self.lock:
            self.clients.add(client)
            self.used.set()
        try:
            for raw in client:
                self.send(client, json.loads(raw))
        finally:
            with self.lock:
                self.clients.discard(client)
                for sid, owner in list(self.attached.items()):
                    if owner is client:
                        del self.attached[sid]
                        self.send(None, dict(method='Target.detachFromTarget', params=dict(sessionId=sid)))

    def forward(self, message):
        with self.lock:
            if 'id' in message:
                request = self.pending.pop(message['id'], None)
                if not request:
                    return
                client, message['id'], method = request
                sid = message.get('result', {}).get('sessionId')
                if method == 'Target.attachToTarget' and sid:
                    if client not in self.clients:
                        self.send(None, dict(method='Target.detachFromTarget', params=dict(sessionId=sid)))
                        return
                    self.attached[sid] = client
                recipients = self.clients.intersection((client,))
            else:
                if message.get('method') == 'Target.targetDestroyed':
                    self.destroyed.set()
                if message.get('method') == 'Target.detachedFromTarget':
                    self.attached.pop(message['params']['sessionId'], None)
                recipients = self.clients.copy()
        for client in recipients:
            with suppress(ConnectionClosed, OSError):
                client.send(json.dumps(message))

    def read(self):
        try:
            # The registered Chrome socket delegates recv, not __iter__.
            while True:
                self.forward(json.loads(self.ws.recv()))
        except (ConnectionClosed, OSError):
            pass
        finally:
            # Invalidate all pending replies and renderer session IDs, never
            # send an outstanding command to the replacement Chrome connection.
            with self.lock:
                clients = list(self.clients)
                self.pending.clear()
                self.attached.clear()
            for client in clients:
                client.close()


def record(db, channel):
    for (value,) in db.execute('SELECT data FROM windows'):
        row = json.loads(value)
        if row.get('channel') == channel:
            return row
    return None


def retire_job(root, row):
    """A scheduled writer has no interactive recovery or keep grant."""
    if not row.get('scheduled') or not row.get('writer') or row['manual'] or row['kept']:
        return False
    from original_engine.windows import Windows, _active

    if _active(row):
        return False
    with Windows(root).transaction() as rows:
        for name, current in rows.items():
            if current == row:
                del rows[name]
                return True
    return False


def can_restart(root, identity, channel):
    with closing(sqlite3.connect((root / 'windows.db').as_uri() + '?mode=ro', uri=True, timeout=15)) as db:
        row = record(db, channel)
    return bool(row and not retire_job(root, row) and row['chrome'] == [identity['pid'], identity['started']]
                and not row['manual'] and not row.get('disconnected')
                and (row['deadline'] is None or row['deadline'] > time.time()))


def supervise(root, data, identity, channel):
    """Wait for this transport only. No CDP socket, site operations or polling here."""
    from consent import consent_guard

    recovering = False
    while True:
        # On first launch the relay owns the lock until it receives our reply.
        with consent_guard(data) if recovering else nullcontext():
            if recovering:
                if not available(channel) or not can_restart(root, identity, channel):
                    return
                Path(channel).unlink(missing_ok=True)
            child = subprocess.Popen(
                worker_args(__file__, channel),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            )
            with child.stdin, child.stdout:
                print(json.dumps([str(root), str(data), identity, recovering]), file=child.stdin, flush=True)
                reply = child.stdout.readline()
            if not recovering:
                sys.stdout.write(reply)
                sys.stdout.close()
        # Never retry a refused handshake, a normal release or a site command.
        if child.wait() == 0 or not reply or json.loads(reply).get('channel') != channel:
            return
        recovering = True


def run(root, data, identity, channel, recovering):
    import startup
    from consent import _connect_with_consent, consent_guard

    def dial():
        if startup.endpoint_identity(data) != identity:
            raise RuntimeError('The original Chrome process changed.')
        # The relay or supervisor holds the lock for the first call.
        return _connect_with_consent(identity['endpoint'], data, lambda *a, **k: connect(
            *a, **k, logger=LOG, max_size=64 * 1024 * 1024))

    link = WindowWire(dial())
    try:
        with unix_serve(link.serve, channel, origins=[None], **OPTIONS) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            print(json.dumps(dict(channel=channel)), flush=True)
            sys.stdout.close()
            if recovering:
                # Idle windows have no local client. Restore discovery, not a writer.
                link.send(None, dict(method='Target.setDiscoverTargets', params=dict(discover=True)))
                link.destroyed.set()  # reconcile closures during the outage
            elif not link.used.wait(10):
                return
            db = None
            while True:
                reader = threading.Thread(target=link.read, daemon=True)
                reader.start()
                while reader.is_alive():
                    reader.join(.5)
                    if link.clients:
                        continue
                    if db is None:
                        if not (root / 'windows.db').exists():
                            return
                        db = sqlite3.connect((root / 'windows.db').as_uri() + '?mode=ro', uri=True, timeout=15)
                    row = record(db, channel)
                    if not link.clients and (not row or retire_job(root, row)):
                        return
                    if (row and not row['writer'] and link.destroyed.is_set()
                            and reader.is_alive() and not link.clients):
                        # Reconcile only after Chrome announces a closure. Never
                        # run site commands or open a Chrome socket to poll.
                        from original_engine.windows import Windows
                        link.destroyed.clear()
                        try:
                            Windows(root).inventory(data)
                        except (OSError, RuntimeError, ValueError, TimeoutError):
                            # Inventory failure isn't proof that the user closed the window.
                            pass
                link.ws.close()
                if db is None:
                    db = sqlite3.connect((root / 'windows.db').as_uri() + '?mode=ro', uri=True, timeout=15)
                with consent_guard(data):
                    row = record(db, channel)
                    if not row or retire_job(root, row) or not startup.process_alive(identity):
                        return
                    link.ws = dial()
                    link.send(None, dict(method='Target.setDiscoverTargets', params=dict(discover=True)))
    finally:
        link.ws.close()


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    root, data, identity, *flags = json.loads(sys.stdin.readline())
    try:
        if flags:
            run(Path(root), Path(data), identity, sys.argv[1], flags[0])
        else:
            with tempfile.TemporaryDirectory(prefix='ocw-', dir='/tmp') as folder:
                supervise(Path(root), Path(data), identity, str(Path(folder) / 'cdp'))
    except Exception as error:
        if not sys.stdout.closed:
            print(json.dumps(dict(error=str(error))), flush=True)
