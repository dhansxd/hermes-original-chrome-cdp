"""One-shot private input. Only statuses cross the task boundary, never form data."""

import json
import os
import secrets
import select
import sys
import termios
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Destination:
    owner: str
    task: str
    profile: str
    target: str
    document: str
    origin: str
    purpose: str
    kind: str
    context: str = 'default'

    def __post_init__(self):
        if not all(isinstance(v, str) and v and v.isprintable() for v in vars(self).values()):
            raise ValueError('missing_private_context')
        url = urlsplit(self.origin)
        if (
            url.scheme != 'https'
            or not url.hostname
            or url.username is not None
            or not url.netloc.isascii()
            or '\\' in url.netloc
            or self.origin != 'https://' + url.netloc
        ):
            raise ValueError('invalid_private_origin')


class Request:
    def __init__(
        self,
        destination,
        current,
        consume,
        *,
        ttl=300,
        clock=time.monotonic,
        allow_save=False,
        choose=None,
        label=None,
    ):
        self.destination = destination
        self._current = current
        self._consume = consume
        self._lock = threading.Lock()
        self._clock = clock
        self.deadline = clock() + min(ttl, 300)
        self._status = 'waiting'
        self.done = threading.Event()
        self.allow_save = allow_save
        self._choose = choose
        self.label = label

    def describe(self):
        d = self.destination
        return dict(
            origin=d.origin,
            kind=d.kind,
            purpose=d.purpose,
            profile=d.profile,
            save=self.allow_save,
            label=self.label,
            stored=self._choose is not None,
            generate=self._choose is not None and d.purpose == 'signup',
            seconds=max(0, int(self.deadline - self._clock())),
        )

    def _finish(self, status):
        self._status = status
        self.done.set()
        return status

    @property
    def status(self):
        with self._lock:
            if self._status == 'waiting' and self.deadline <= self._clock():
                self._finish('expired')
            return self._status

    def receive(self, owner, action, value=''):
        with self._lock:
            if owner != self.destination.owner:
                return 'not_authorized'
            if self._status != 'waiting':
                return 'inactive'
            if self.deadline <= self._clock():
                return self._finish('expired')
            if action == 'cancel':
                return self._finish('cancelled')
            if action in ('stored', 'generate'):
                if self._choose is None or (action == 'generate' and self.destination.purpose != 'signup'):
                    return 'invalid_action'
                value = None
            elif action not in ('use', 'save') or (action == 'save' and not self.allow_save):
                return 'invalid_action'
            elif not isinstance(value, str) or not 1 <= len(value) <= 8192:
                return 'invalid_value'
            self._status = 'processing'
        try:
            if self._current() != self.destination:
                outcome = 'destination_changed'
            elif self.deadline <= self._clock():
                outcome = 'expired'
            else:
                accepted = (
                    self._choose(self.destination, action)
                    if action in ('stored', 'generate')
                    else self._consume(self.destination, value, action == 'save')
                )
                outcome = 'used' if accepted is True else 'unconfirmed'
        except Exception:
            outcome = 'unconfirmed'
        finally:
            value = None
        with self._lock:
            return self._finish(outcome)


_TTY_OWNER = threading.Lock()


def terminal(request, *, fd=None, save=False):
    # The interactive adapter must serialize input even when a second task has a different writer.
    if not _TTY_OWNER.acquire(blocking=False):
        return 'terminal_busy'
    try:
        return _terminal(request, fd=fd, save=save)
    finally:
        _TTY_OWNER.release()


def _terminal(request, *, fd=None, save=False):
    """No getpass echo fallback and no reads from redirected stdin."""
    fd = sys.stdin.fileno() if fd is None else fd
    if not os.isatty(fd):
        return 'interactive_terminal_required'
    if request.status != 'waiting':
        return request.status
    original = termios.tcgetattr(fd)
    hidden = termios.tcgetattr(fd)
    hidden[3] &= ~(termios.ECHO | termios.ECHONL)
    data = bytearray()
    try:
        termios.tcsetattr(fd, termios.TCSAFLUSH, hidden)
        if request.label and request.allow_save:
            choices = '1 use once; 2 use and save; 0 cancel'
            if request.describe()['stored']:
                choices += '; 3 use stored'
            if request.describe()['generate']:
                choices += '; 4 generate and save'
            os.write(
                fd,
                (
                    'Original Chrome · '
                    + request.destination.origin
                    + ' · '
                    + request.destination.profile
                    + ' · '
                    + request.destination.kind
                    + ' · '
                    + request.label
                    + '\n'
                    + choices
                    + ': '
                ).encode(),
            )
            while request.status == 'waiting' and not select.select([fd], [], [], 0.1)[0]:
                pass
            if request.status != 'waiting':
                return request.status
            reply = os.read(fd, 16).strip()
            if (reply == b'3' and request.describe()['stored']) or (
                reply == b'4' and request.describe()['generate']
            ):
                return request.receive(request.destination.owner, 'stored' if reply == b'3' else 'generate')
            if reply not in (b'1', b'2'):
                return request.receive(request.destination.owner, 'cancel')
            save = reply == b'2'
        os.write(
            fd,
            (
                'Original Chrome · '
                + request.destination.origin
                + ' · '
                + request.destination.kind
                + ' (empty cancels): '
            ).encode(),
        )
        while request.status == 'waiting':
            if select.select([fd], [], [], 0.1)[0]:
                data.extend(os.read(fd, 8193))
                if not data or data == b'\n':
                    return request.receive(request.destination.owner, 'cancel')
                if not data.endswith(b'\n'):
                    return request.receive(request.destination.owner, 'cancel')
                return request.receive(
                    request.destination.owner, 'save' if save else 'use', data[:-1].decode('utf8')
                )
        return request.status
    except (KeyboardInterrupt, UnicodeError, OSError):
        return request.receive(request.destination.owner, 'cancel')
    finally:
        data[:] = b'\0' * len(data)
        termios.tcsetattr(fd, termios.TCSAFLUSH, original)


class LocalForm:
    """A private loopback-only window, never mounted on the browser agent's relay."""

    def __init__(self, request):
        self.request = request
        self._key = secrets.token_urlsafe(32)
        self._srv = ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
        self._srv.form = self
        self.host = '127.0.0.1:' + str(self._srv.server_port)
        self.origin = 'http://' + self.host
        self._thread = threading.Thread(target=self._srv.serve_forever, args=(0.05,), daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def open_private(self, opener):
        # A trusted local UI receives the capability. Never return it through tools or chat.
        opener(self.origin + '/#' + self._key)

    def __exit__(self, *exc):
        self.request.receive(self.request.destination.owner, 'cancel')
        self._srv.shutdown()
        self._srv.server_close()
        self._thread.join()
        self._key = ''


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def _reply(self, status, body='', nonce=None):
        data = body.encode()
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8' if nonce else 'text/plain')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header(
            'Content-Security-Policy',
            "default-src 'none'; frame-ancestors 'none'; form-action 'none'; "
            "base-uri 'none'; connect-src 'self'; script-src 'nonce-" + (nonce or 'none') + "'",
        )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        form = self.server.form
        if self.path != '/' or self.headers.get('Host') != form.host:
            return self._reply(404)
        nonce = secrets.token_urlsafe(24)
        self._reply(200, _PAGE.replace('NONCE', nonce), nonce)

    def do_POST(self):
        form = self.server.form
        if (
            self.headers.get('Host') != form.host
            or self.headers.get('Origin') != form.origin
            or self.headers.get('Content-Type') != 'application/json'
            or self.headers.get('Transfer-Encoding')
            or self.path != '/input'
            or not form._key
            or not secrets.compare_digest(
                self.headers.get('X-Private-Request', '').encode(), form._key.encode()
            )
        ):
            return self._reply(403)
        request = form.request
        try:
            size = int(self.headers['Content-Length'])
            if not 0 < size <= 49152:
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if body == {'action': 'describe'} and request.status == 'waiting':
                return self._reply(200, json.dumps(request.describe()))
            result = request.receive(request.destination.owner, body['action'], body.get('value'))
        except (TypeError, ValueError, KeyError, RecursionError, OSError):
            return self._reply(400)
        self._reply(200, result)


_PAGE = """<!doctype html><meta charset=utf-8><title>Original Chrome · Private input</title>
<h2>Original Chrome</h2><p id=scope>Checking request…</p>
<form hidden autocomplete=off><label>Private value <input type=password autocomplete=off required></label>
<button value=use>Use once</button><button value=save hidden>Use and save</button>
<button value=stored hidden formnovalidate>Use stored</button>
<button value=generate hidden formnovalidate>Generate and save</button>
<button value=cancel formnovalidate>Cancel</button></form>
<script nonce=NONCE>
(async () => {
 const key = location.hash.slice(1);
 history.replaceState(null, '', '/');
 const form = document.querySelector('form'), field = document.querySelector('input');
 const scope = document.getElementById('scope');
 async function send(action, value, keepalive=false) {
   const r = await fetch('/input',{method:'POST',cache:'no-store',credentials:'omit',keepalive,
      headers:{'Content-Type':'application/json','X-Private-Request':key},
      body:JSON.stringify({action,value})});
   if (!r.ok) throw Error();
   return r.text();
 }
 let active = false;
 try {
   const d = JSON.parse(await send('describe'));
   scope.textContent = [d.origin,d.profile,d.kind,d.purpose,d.label].filter(Boolean).join(' · ');
   document.querySelector('[value=stored]').hidden = !d.stored;
   document.querySelector('[value=generate]').hidden = !d.generate;
   setTimeout(()=>{field.value='';form.hidden=true;if(active)scope.textContent='Expired';active=false;},d.seconds*1000);
   document.querySelector('[value=save]').hidden = !d.save;
   active = true; form.hidden = false;
 } catch { scope.textContent = 'Request unavailable'; return; }
 addEventListener('pagehide', () => { field.value=''; if(active) send('cancel',undefined,true).catch(()=>{}); });
 form.onsubmit = async event => {
   event.preventDefault(); if (!active) return;
   active = false; form.hidden = true;
   const action = event.submitter?.value || 'use';
   const response = send(action, ['use','save'].includes(action) ? field.value : undefined);
   field.value='';
   try {scope.textContent=await response;} catch {scope.textContent='Unconfirmed';}
 };
})();
</script>"""
