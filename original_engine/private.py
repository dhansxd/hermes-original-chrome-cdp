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

from .private_ui import LOCAL_PAGE, MAX_INPUT_BYTES, wording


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


def account_hint(account):
    # Hints distinguish accounts in the private UI. They are never proof.
    if account:
        name = account.partition('@')[0]
        return name[:1] + '•••' + (name[-1:] if len(name) > 3 else '')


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
        allow_stored=True,
        choose=None,
        manage=None,
        device='local',
        label=None,
        field=None,
        fields=None,
        account=None,
        project=None,
        settled=None,
        manager=None,
        provider=None,
    ):
        self.destination = destination
        self._current = current
        self._pause_identity = None
        self._settled = settled
        self._inspection = threading.Lock()
        self._next_poll = 0
        self._consume = consume
        self._lock = threading.Lock()
        self._clock = clock
        self.deadline = clock() + min(ttl, 300)
        self._status = 'waiting'
        self.done = threading.Event()
        self.allow_save = allow_save
        if manager is not None and (
            manager not in ('google_save', 'google_update') or label or allow_save or not account
            or destination.purpose not in ('login', 'signup') or destination.kind != 'password'
        ):
            raise ValueError('invalid_storage_scope')
        self.manager = manager
        self.provider = provider
        self._choose = choose
        self._stored = choose is not None and allow_stored
        self._generate = (choose is not None and allow_save and destination.purpose == 'signup'
                          and destination.kind == 'password')
        if manage is not None and (
            not label or not allow_save or destination.kind in ('otp', 'device', 'passkey')
        ):
            raise ValueError('invalid_management_scope')
        self._manage = manage
        self._approval = None
        self._rechecking = False
        self.device = device
        self.label = label
        for text in (field, project, account, label, device):
            if text is not None and (not isinstance(text, str) or not text.isprintable() or len(text) > 160):
                raise ValueError('invalid_description')
        self.field = field
        self.fields = fields
        self.project = project
        self.hint = account_hint(account)

    def summary(self):
        d = self.destination
        return ' · '.join(
            x
            for x in (
                'Original Chrome',
                d.origin,
                self.device,
                d.profile,
                d.purpose,
                self.project,
                self.hint,
                self.field,
                d.kind,
                (self.provider or 'Keychain Mac (local)') if self.label else None,
                'Google Password Manager' if self.manager else None,
                self.label,
                str(self.describe()['seconds']) + 's',
            )
            if x
        )

    def describe(self):
        d = self.destination
        remaining = max(0, int(1000 * (self.deadline - self._clock())))
        return dict(
            **wording(d),
            origin=d.origin,
            kind=d.kind,
            purpose=d.purpose,
            field=self.field,
            fields=self.fields,
            project=self.project,
            account_hint=self.hint,
            profile=d.profile,
            device=self.device,
            storage_location='Google Password Manager' if self.manager else ((self.provider or 'Keychain Mac · lokal') if self.label else None),
            **({'manager': self.manager} if self.manager else {}),
            manage=self._manage is not None,
            save=self.allow_save,
            label=self.label,
            stored=self._stored,
            generate=self._generate,
            seconds=remaining // 1000,
            remaining_ms=remaining,
        )

    def _finish(self, status):
        self._approval = None
        self._status = status
        self.done.set()
        return status

    @property
    def status(self):
        with self._lock:
            checking = self._status == 'processing' and self._rechecking
            if (self._status == 'waiting' or checking) and self.deadline <= self._clock():
                self._finish('expired')
            return self._status

    def _refusal(self, owner, *, cancel=False):
        # Called with the request lock, including after a slow browser check.
        if owner != self.destination.owner:
            return 'not_authorized'
        if self._status != 'waiting' and not (cancel and self._status == 'processing' and self._rechecking):
            return 'inactive'
        if self.deadline <= self._clock():
            return self._finish('expired')

    @staticmethod
    def _inspect(check):
        # A navigation may invalidate the browser context. Keep transport
        # exceptions (and their potentially private messages) inside the request.
        try:
            return True, check()
        except Exception:
            return False, None

    def _site_changed(self):
        # Only the private attachment can retire an unused form. This is NOT a
        # success verdict: fresh site evidence is required after channel teardown.
        return self._settled is not None and self._inspect(self._settled)[1] is True

    def poll_site(self):
        """Presentation loop only; no polling from the UI protocol or hidden tty."""
        if self._settled is None or not self._inspection.acquire(blocking=False):
            return
        try:
            with self._lock:
                if (
                    self._refusal(self.destination.owner)
                    or self._rechecking
                    or self._approval
                    or self._clock() < self._next_poll
                ):
                    return
                self._next_poll = self._clock() + 0.8
            changed = self._site_changed()
            with self._lock:
                if self._refusal(self.destination.owner) or self._rechecking or self._approval:
                    return
                if changed:
                    self._finish('site_changed')
        finally:
            self._inspection.release()

    def _destination_error(self, *, resume=False, management=False):
        # Serialize reads on the attachment, not cancellation/expiry. A response
        # during a probe owns the next check and cannot race a parallel read.
        with self._inspection:
            read, current = self._inspect(self._current)
            if read and current == self.destination:
                return None
            error = 'destination_changed' if read or resume else 'unconfirmed'
            if not management and self._site_changed():
                return 'expired' if self.deadline <= self._clock() else 'site_changed'
            return error

    def _resume_input(self, owner, value):
        """Reopen an empty form, never a previous confirmation or its payload."""
        with self._lock:
            if refusal := self._refusal(owner):
                return refusal
            if value not in (None, '') or self._rechecking:
                return 'invalid_action'
            self._approval = None
            self._rechecking = True
        # Do not hold the request lock while checking the original task/document.
        # Stop, expiry and cancellation must still win without waiting for Chrome.
        error = self._destination_error(resume=True)
        with self._lock:
            self._rechecking = False
            if refusal := self._refusal(owner):
                return refusal
            return self._finish(error) if error else 'waiting'

    def _valid_fields(self, values):
        if not isinstance(values, list) or len(values) != len(self.fields) or not any(values):
            return False
        for item, value in zip(self.fields, values):
            if not isinstance(value, str) or len(value) > 8192 or (item['required'] and not value):
                return False
            if value and item['type'] == 'select-one':
                if value not in (str(i) for i in range(1, len(item['choices']) + 1)):
                    return False
        body = json.dumps(dict(action='use', value=values), ensure_ascii=False, separators=(',', ':'))
        return len(body.encode('utf-8')) <= MAX_INPUT_BYTES

    def receive(self, owner, action, value=''):
        if action == 'resume_input':
            return self._resume_input(owner, value)
        with self._lock:
            if refusal := self._refusal(owner, cancel=action == 'cancel'):
                return refusal
            if action == 'status':
                return self._status
            if action == 'cancel':
                return self._finish('cancelled')
            if self._rechecking:
                return 'invalid_action'
            if action in ('prepare_update', 'prepare_delete'):
                if not self._manage or value not in (None, '') or self._approval:
                    return 'invalid_action'
                nonce = secrets.token_urlsafe(24)
                self._approval = (action.removeprefix('prepare_'), nonce)
                return 'confirm:' + nonce
            if action == 'back' and self._approval:
                self._approval = None
                return 'waiting'
            if action in ('update', 'delete'):
                if (
                    not self._approval
                    or self._approval[0] != action
                    or not isinstance(value, dict)
                    or set(value)
                    != ({'confirmation', 'replacement'} if action == 'update' else {'confirmation'})
                    or not isinstance(value.get('confirmation'), str)
                    or not value['confirmation'].isascii()
                    or not secrets.compare_digest(value['confirmation'], self._approval[1])
                ):
                    return 'invalid_action'
                value = value.get('replacement')
                if action == 'update' and (not isinstance(value, str) or not 1 <= len(value) <= 8192):
                    return 'invalid_value'
                self._approval = None
            elif self._approval:
                return 'invalid_action'
            elif action in ('stored', 'generate'):
                if not (self._stored if action == 'stored' else self._generate):
                    return 'invalid_action'
                value = None
            elif action not in ('use', 'save') and not (self.manager and action == self.manager):
                return 'invalid_action'
            elif action == 'save' and not self.allow_save:
                return 'invalid_action'
            elif self.fields:
                if action != 'use' or not self._valid_fields(value):
                    return 'invalid_value'
            elif not isinstance(value, str) or not 1 <= len(value) <= 8192:
                return 'invalid_value'
            self._status = 'processing'
            self._rechecking = True
        try:
            # Checking the destination reserves the reply, not the action itself.
            error = self._destination_error(management=action in ('update', 'delete'))
            with self._lock:
                self._rechecking = False
                if self._status != 'processing':
                    return 'inactive'
            if error:
                outcome = error
            elif self.deadline <= self._clock():
                outcome = 'expired'
            elif action in ('update', 'delete'):
                result = self._manage(self.destination, action, value)
                expected = 'updated' if action == 'update' else 'deleted'
                outcome = (
                    result
                    if type(result) is str
                    and result in (expected, 'locked', 'not_found', 'keychain_unavailable', 'cancelled')
                    else 'unconfirmed'
                )
            else:
                accepted = (
                    self._choose(self.destination, action)
                    if action in ('stored', 'generate')
                    else self._consume(self.destination, value, action != 'use')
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


def _terminal_item(request, fd):
    """Use the existing exclusive, non-echo tty. Do not send a view through stdout."""
    d = request.destination

    def line():
        while request.status in ('waiting', 'showing'):
            if select.select([fd], [], [], 0.1)[0]:
                data = os.read(fd, 8193)
                if data.endswith(b'\n') and not any(c in data for c in (0, 3, 4, 27)):
                    return data[:-1].decode('utf8')
                break
        return None

    os.write(fd, (request.summary() + '\nType ' + d.operation.upper() + ' to confirm: ').encode())
    if line() != d.operation.upper():
        return request.receive(d.owner, 'cancel')
    if d.operation == 'view':
        def display(value):
            # Never interpret provider data as terminal control sequences.
            text = ''.join(c if c.isprintable() or c == '\n' else ascii(c)[1:-1] for c in value)
            data = (text + '\nEnter: close').encode()
            return os.write(fd, data) == len(data)

        os.write(fd, b'\x1b[?1049h\x1b[2J\x1b[H')
        try:
            result = request.reveal(d.owner, display)
            if result != 'showing':
                return result
            return request.receive(d.owner, 'done' if line() is not None else 'cancel')
        finally:
            os.write(fd, b'\x1b[2J\x1b[H\x1b[?1049l')
    if d.operation in ('save', 'update'):
        if not d.label:
            os.write(fd, b'Label (empty cancels): ')
            label = line()
            if not label:
                return request.receive(d.owner, 'cancel')
        os.write(fd, b'Private value (empty cancels): ')
        value = line()
        if not value:
            return request.receive(d.owner, 'cancel')
        return request.receive(d.owner, d.operation, value if d.label else dict(label=label, value=value))
    return request.receive(d.owner, d.operation)


def _terminal(request, *, fd=None, save=False):
    """No getpass echo fallback and no reads from redirected stdin."""
    fd = sys.stdin.fileno() if fd is None else fd
    if not os.isatty(fd):
        return 'interactive_terminal_required'
    if request.status != 'waiting':
        return request.status
    original = termios.tcgetattr(fd)
    hidden = termios.tcgetattr(fd)
    # A TUI can leave the terminal in raw mode. A partial keystroke is not a response.
    hidden[0] = (hidden[0] | termios.ICRNL) & ~(termios.INLCR | termios.IGNCR)
    hidden[3] = (hidden[3] | termios.ICANON) & ~(termios.ECHO | termios.ECHONL)
    data = bytearray()
    approval = None
    try:
        termios.tcsetattr(fd, termios.TCSAFLUSH, hidden)
        from .exchange import ItemRequest
        if isinstance(request, ItemRequest):
            return _terminal_item(request, fd)
        if request.fields:
            os.write(fd, (request.summary() + '\n').encode())
            values = []
            for item in request.fields:
                for i, choice in enumerate(item['choices'], 1):
                    text = ''.join(c if c.isprintable() else ' ' for c in choice)
                    os.write(fd, f'{i}. {text}\n'.encode())
                hint = 'required' if item['required'] else 'optional'
                os.write(fd, f"{item['field']} ({hint}): ".encode())
                while request.status == 'waiting' and not select.select([fd], [], [], 0.1)[0]:
                    pass
                if request.status != 'waiting':
                    return request.status
                line = os.read(fd, 8193)
                if not line.endswith(b'\n') or any(byte in line for byte in (0, 3, 4, 27)):
                    return request.receive(request.destination.owner, 'cancel')
                values.append(line[:-1].decode('utf8'))
            return request.receive(request.destination.owner, 'use', values)
        can_save = request.manager or request.allow_save
        if request.manager or (request.label and (can_save or request.describe()['stored'])):
            choices = '1 use once; 2 use and save; 0 cancel' if can_save else '1 use once; 0 cancel'
            if request.manager == 'google_update':
                choices = '1 use once; 2 use and UPDATE the existing Google Password Manager entry; 0 cancel'
            if request.describe()['stored']:
                choices += '; 3 use stored'
            if request.describe()['generate']:
                choices += '; 4 generate and save'
            if request.describe()['manage']:
                choices += '; 5 update local only; 6 delete local only'
            os.write(fd, (request.summary() + '\n' + choices + ': ').encode())
            while request.status == 'waiting' and not select.select([fd], [], [], 0.1)[0]:
                pass
            if request.status != 'waiting':
                return request.status
            # A canonical read can stop on VEOF or at the byte limit without
            # Enter. A truncated prefix must never select a stored item or save.
            line = os.read(fd, 16)
            if not line.endswith(b'\n'):
                return request.receive(request.destination.owner, 'cancel')
            reply = line[:-1].strip(b' \t')
            if (reply == b'3' and request.describe()['stored']) or (
                reply == b'4' and request.describe()['generate']
            ):
                return request.receive(request.destination.owner, 'stored' if reply == b'3' else 'generate')
            if reply in (b'5', b'6') and request.describe()['manage']:
                action = 'update' if reply == b'5' else 'delete'
                token = request.receive(request.destination.owner, 'prepare_' + action)
                if not token.startswith('confirm:'):
                    return request.receive(request.destination.owner, 'cancel')
                approval = {'confirmation': token.partition(':')[2]}
                word = action.upper().encode()
                os.write(fd, b'Keychain Mac only; no site input. Type ' + word + b' to confirm: ')
                while request.status == 'waiting' and not select.select([fd], [], [], 0.1)[0]:
                    pass
                if request.status != 'waiting':
                    return request.status
                if os.read(fd, 32) != word + b'\n':
                    return request.receive(request.destination.owner, 'cancel')
                if action == 'delete':
                    return request.receive(request.destination.owner, 'delete', approval)
            elif reply not in (b'1', b'2') or (reply == b'2' and not can_save):
                return request.receive(request.destination.owner, 'cancel')
            save = reply == b'2'
        hint = ' · new value for local update' if approval else ''
        os.write(fd, (request.summary() + hint + ' (empty cancels): ').encode())
        while request.status == 'waiting':
            if select.select([fd], [], [], 0.1)[0]:
                data.extend(os.read(fd, 8193))
                if not data or data == b'\n':
                    return request.receive(request.destination.owner, 'cancel')
                if not data.endswith(b'\n') or any(byte in data for byte in (0, 3, 4, 27)):
                    return request.receive(request.destination.owner, 'cancel')
                if approval:
                    return request.receive(
                        request.destination.owner,
                        'update',
                        dict(approval, replacement=data[:-1].decode('utf8')),
                    )
                return request.receive(
                    request.destination.owner, (request.manager or 'save') if save else 'use', data[:-1].decode('utf8')
                )
        return request.status
    except (KeyboardInterrupt, UnicodeError, OSError):
        return request.receive(request.destination.owner, 'cancel')
    finally:
        data[:] = b'\0' * len(data)
        termios.tcsetattr(fd, termios.TCSAFLUSH, original)


class _PrivateHTTPServer(ThreadingHTTPServer):
    def handle_error(self, *args):
        # A disconnect must not send request details or tracebacks to host logs.
        return


class LocalForm:
    """A private loopback-only window, never mounted on the browser agent's relay."""

    def __init__(self, request):
        self.request = request
        self._lock = threading.Lock()
        self._launch = secrets.token_urlsafe(32)
        self._access = ''
        self._srv = _PrivateHTTPServer(('127.0.0.1', 0), _Handler)
        self._srv.form = self
        self.host = '127.0.0.1:' + str(self._srv.server_port)
        self.origin = 'http://' + self.host
        self._thread = threading.Thread(target=self._srv.serve_forever, args=(0.05,), daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def launch(self, opener):
        with self._lock:
            if not self._launch:
                raise RuntimeError('local_form_unavailable')
            ticket = self._launch
        return opener(self.origin, ticket)

    def open_private(self, opener):
        # Compatibility link for explicit external viewers, not the Desktop launcher.
        return self.launch(lambda origin, ticket: opener(origin + '/#' + ticket))

    @property
    def claimed(self):
        with self._lock:
            return bool(self._access)

    def _claim(self, ticket):
        with self._lock:
            if not self._launch or not secrets.compare_digest(ticket, self._launch.encode()):
                return None
            if self.request.status != 'waiting':
                return None
            self._launch = ''
            self._access = secrets.token_urlsafe(32)
            return self._access

    def _matches(self, ticket, *, allow_launch=False):
        with self._lock:
            expected = self._access or (self._launch if allow_launch else '')
            return bool(expected) and secrets.compare_digest(ticket, expected.encode())

    def __exit__(self, *exc):
        with self._lock:
            self._launch = self._access = ''
        self.request.receive(self.request.destination.owner, 'cancel')
        self._srv.shutdown()
        self._srv.server_close()
        self._thread.join()


class _Handler(BaseHTTPRequestHandler):
    _input_keys = {'action', 'value'}
    _body_overhead = 0

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        # BaseHTTPRequestHandler includes attacker-controlled syntax in error pages.
        self.close_connection = True
        self._reply(code)

    def _input_headers(self, form):
        return (
            self.path == '/input'
            and self.headers.get_all('Host') == [form.host]
            and self.headers.get_all('Origin') == [form.origin]
            and self.headers.get_all('Content-Type') == ['application/json']
            and 'Transfer-Encoding' not in self.headers
            and 'Content-Encoding' not in self.headers
            and len(self.headers.get_all('X-Private-Request', [])) == 1
            and len(self.headers.get_all('Content-Length', [])) == 1
        )

    def _input(self):
        def unique(pairs):
            result = dict(pairs)
            if len(pairs) != len(result):
                raise ValueError('duplicate')
            return result

        length = self.headers['Content-Length']
        limit = MAX_INPUT_BYTES + (self._body_overhead if self.headers.get('X-Private-Request') == 'body' else 0)
        if not length.isascii() or not length.isdecimal() or not 0 < int(length) <= limit:
            raise ValueError('size')
        data = self.rfile.read(int(length))
        if len(data) != int(length):
            raise ValueError('short')
        body = json.loads(data.decode('utf8'), object_pairs_hook=unique)
        if (
            not isinstance(body, dict)
            or set(body) - self._input_keys
            or not isinstance(body.get('action'), str)
        ):
            raise ValueError('envelope')
        return body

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
            f"base-uri 'none'; connect-src 'self'; script-src 'nonce-{nonce or 'none'}'; "
            f"style-src 'nonce-{nonce or 'none'}'",
        )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        form = self.server.form
        if self.path != '/' or self.headers.get_all('Host') != [form.host]:
            return self._reply(404)
        nonce = secrets.token_urlsafe(24)
        self._reply(200, LOCAL_PAGE.replace('NONCE', nonce), nonce)

    def do_POST(self):
        form = self.server.form
        ticket = self.headers.get('X-Private-Request', '').encode()
        if not self._input_headers(form) or not form._matches(ticket, allow_launch=True):
            return self._reply(403)
        request = form.request
        try:
            body = self._input()
            # The body may arrive after another window claimed the link. Check again.
            if body['action'] == 'describe':
                access = form._claim(ticket) if body == {'action': 'describe'} else None
                if not access:
                    return self._reply(403)
                return self._reply(200, json.dumps(dict(request.describe(), access=access)))
            if not form._matches(ticket):
                return self._reply(403)
            return self._respond(request, body)
        except (TypeError, ValueError, KeyError, RecursionError, OSError):
            return self._reply(400)

    def _respond(self, request, body):
        from .exchange import ItemRequest
        owner = request.destination.owner
        if isinstance(request, ItemRequest) and body == {'action': 'view'}:
            sent = False

            def display(value):
                nonlocal sent
                sent = True
                self._reply(200, json.dumps({'display': value}))
                return True

            status = request.reveal(owner, display)
            if not sent:
                self._reply(200, json.dumps({'status': status}))
            return
        self._reply(200, request.receive(owner, body['action'], body.get('value')))
