"""Optional first-party HTTPS surface. Bot tokens and credentials never go through Telegram chat."""

import asyncio
import base64
import ipaddress
import json
import re
import secrets
import ssl
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from .private import Request, _Handler, _PrivateHTTPServer
from .private_ui import MINI_PAGE
from .panel import Panel, _Control
from .harness import EngineError

# https://core.telegram.org/bots/webapps#validating-data-for-third-party-use
_PRODUCTION = bytes.fromhex('e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d')


def _fresh(issued, now):
    return -5 <= now - issued <= 90


def verify(raw, bot_id, now, *, public_key=_PRODUCTION, inline=False):
    """Verify Telegram's signed, short-lived launch data. No custom signature implementation."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.exceptions import InvalidSignature

    if not isinstance(raw, str) or not 0 < len(raw) <= 12288 or not re.fullmatch('[1-9][0-9]{3,18}', bot_id):
        raise ValueError('invalid_launch')
    items = parse_qsl(raw, keep_blank_values=True, strict_parsing=True, errors='strict', max_num_fields=32)
    fields = dict(items)
    if len(fields) != len(items) or any(
        not re.fullmatch('[a-z_]+', k) or '\n' in v or '\r' in v for k, v in items
    ):
        raise ValueError('invalid_launch')
    try:
        signature = fields.pop('signature')
        fields.pop('hash', None)
        if not re.fullmatch('[A-Za-z0-9_-]{86}={0,2}', signature):
            raise ValueError('invalid_signature')
        content = [bot_id + ':WebAppData'] + [k + '=' + v for k, v in sorted(fields.items())]
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            base64.urlsafe_b64decode(signature.rstrip('=') + '=='), '\n'.join(content).encode()
        )
        issued = int(fields['auth_date'])
        user = json.loads(fields['user'])['id']
        # Telegram signs a query_id for inline Web Apps, not a start_param.
        start = fields['query_id' if inline else 'start_param']
        if (
            not _fresh(issued, now)
            or type(user) is not int
            or user <= 0
            or (inline and (not start or 'start_param' in fields))
            or (not inline and not re.fullmatch('[A-Za-z0-9_-]{32}', start))
        ):
            raise ValueError('invalid_identity')
    except (InvalidSignature, TypeError, KeyError, ValueError, RecursionError):
        raise ValueError('invalid_launch') from None
    return str(user), start, issued


@dataclass
class Pending:
    request: object
    created: int
    session: str | None = None
    controller: object | None = None
    notice: str | None = None


class Launches:
    def __init__(self, bot_id, *, clock=time.time):
        self.bot_id = str(bot_id)
        self.lock = threading.Lock()
        self.pending = {}
        self.used_queries = {}
        self.closed = False
        self.clock = clock

    def add(self, request):
        with self.lock:
            if self.closed or (isinstance(request, Panel) and request.status != 'waiting'):
                raise EngineError('channel_offline')
            start = secrets.token_urlsafe(24)
            self.pending[start] = Pending(request, int(self.clock()))
            return start

    def revoke(self, panel):
        """Remove a long-lived panel without calling back into the task while locked."""
        with self.lock:
            for key, item in list(self.pending.items()):
                if item.request is panel:
                    del self.pending[key]

    def claim(self, raw, *, button=None):
        if button is None:
            user, start, issued = verify(raw, self.bot_id, self.clock())
        else:
            if not isinstance(button, str) or not re.fullmatch('[A-Za-z0-9_-]{32}', button):
                raise ValueError('invalid_button')
            user, query, issued = verify(raw, self.bot_id, self.clock(), inline=True)
            start = button
        with self.lock:
            item = self.pending.get(start)
            if (
                item is None
                or (item.session and not isinstance(item.request, Panel))
                or item.created > issued + 5
                or item.request.destination.owner != user
                or item.request.status != 'waiting'
            ):
                raise ValueError('unavailable')
            previous = item.session
        # Preparing a response must not hold up Stop or retirement. A completed
        # claim, not a partly built response, owns the one-time session.
        details = item.request.describe()
        session = secrets.token_urlsafe(32)
        with self.lock:
            if (
                self.pending.get(start) is not item
                or item.session is not previous
                or item.request.status != 'waiting'
            ):
                raise ValueError('unavailable')
            now = self.clock()
            if not _fresh(issued, now):
                raise ValueError('unavailable')
            if button is not None:
                # A signed query may claim only one request across all concurrent tasks.
                self.used_queries = {q: t for q, t in self.used_queries.items() if t >= now - 90}
                if query in self.used_queries:
                    raise ValueError('unavailable')
                self.used_queries[query] = issued
            if isinstance(item.request, Panel):
                item.controller = item.request.bind(issued, now)
            item.session = session
            return dict(details, access=start + '.' + session)

    def request(self, token):
        start, _, session = token.partition('.')
        with self.lock:
            item = self.pending.get(start)
            if item and item.session and secrets.compare_digest(item.session.encode(), session.encode()):
                return item.controller or item.request

    def form_status(self, control, raw):
        """Only the authenticated Mini App may see the same public link as its owner's DM."""
        panel = control.panel
        if not panel.live or not raw.startswith('{'):
            return raw
        view = json.loads(raw)
        if not view['private'] or not view['connected'] or view['attention'] != 'idle':
            return raw
        task = panel.task
        with panel.lock, task._state:
            request = task.pending
            if (
                not panel._current(control) or view['revision'] != panel.seq or task.phase != 'active'
                or not task.engine.relay.private_phase or not isinstance(request, Request)
            ):
                return raw
            d = request.destination
            if (
                d.owner != panel.destination.owner or d.task != task.identity.task
                or d.profile != task.identity.profile or d.target != panel.target or d.target != task.engine.target
            ):
                return raw
        # Never take the registry lock while holding a panel or task lock.
        with self.lock:
            item = next((i for i in self.pending.values() if i.request is request), None)
            if not item or not item.notice or not any(i.controller is control for i in self.pending.values()):
                return raw
            status = request.status
            if status == 'processing':
                view['attention'] = 'form_processing'
            elif status == 'waiting' and item.session:
                view['attention'] = 'form_open'
            elif status == 'waiting':
                view.update(attention='form_ready', form_link=item.notice)
        return json.dumps(view)

    def drop(self, start):
        with self.lock:
            item = self.pending.pop(start, None)
        if item:
            item.request.receive(item.request.destination.owner, 'cancel')

    def close(self):
        # Retire the registry and revoke every access token before callbacks.
        # Another host call may already hold this app beyond the Channels lock.
        with self.lock:
            self.closed = True
            pending, self.pending = self.pending, {}
            self.used_queries.clear()
        for item in pending.values():
            item.request.receive(item.request.destination.owner, 'cancel')


class MiniHandler(_Handler):
    def do_GET(self):
        form = self.server.form
        if self.headers.get_all('Host') != [form.host] or self.path.partition('?')[0] != '/':
            return self._reply(404)
        nonce = secrets.token_urlsafe(24)
        self._reply(200, MINI_PAGE.replace('NONCE', nonce), nonce)

    def do_POST(self):
        form = self.server.form
        if not self._input_headers(form):
            return self._reply(403)
        access = self.headers.get('X-Private-Request', '')
        try:
            body = self._input()
            if body == {'action': 'describe'}:
                return self._reply(200, json.dumps(form.launches.claim(access)))
            if body['action'] == 'describe' and isinstance(body.get('value'), str):
                return self._reply(200, json.dumps(form.launches.claim(access, button=body['value'])))
            request = form.launches.request(access)
            if request is None:
                return self._reply(403)
            status = request.receive(request.destination.owner, body['action'], body.get('value'))
            if isinstance(request, _Control) and body['action'] in ('status', 'resync'):
                status = form.launches.form_status(request, status)
            self._reply(200, status)
        except (TypeError, ValueError, OSError, RecursionError, KeyError, ImportError):
            return self._reply(403)


class _Server(_PrivateHTTPServer):
    def get_request(self):
        conn, peer = super().get_request()
        conn.settimeout(4)
        return self.tls.wrap_socket(conn, server_side=True, do_handshake_on_connect=False), peer


class TelegramButtons:
    """Keep delivery in the bound Hermes DM. Attach a Web App to its exact receipt."""

    def __init__(self, ctx):
        self.post = ctx.post_message
        self.binding = None
        ctx.register_telegram_handler(self.connect)

    def connect(self, application, adapter):
        self.binding = (application, asyncio.get_running_loop())

    def deliver(self, app, request, text, start):
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

        if not self.binding:
            return False
        application, loop = self.binding
        bot = application.bot
        if (
            not application.running or not loop.is_running()
            or str(bot.id) != app.launches.bot_id or bot.username.lower() != app.bot.lower()
        ):
            return False
        label = 'Pantau tab tugas' if isinstance(request, Panel) else 'Buka input privat'
        button = InlineKeyboardButton(label, web_app=WebAppInfo(app.origin + '/?oc_task=' + start))
        receipt = self.post(text)
        if not receipt.ok or not receipt.message_id:
            return False
        edit = bot.edit_message_reply_markup(
            chat_id=int(request.destination.owner), message_id=int(receipt.message_id),
            reply_markup=InlineKeyboardMarkup([[button]]),
        )
        result = asyncio.run_coroutine_threadsafe(edit, loop).result(timeout=30)
        return bool(result)


class MiniApp:
    """Disabled unless an explicit private network bind and TLS configuration are supplied."""

    def __init__(self, settings):
        self.launches = Launches(settings['bot_id'])
        self.origin = settings['origin']
        parsed = urlsplit(self.origin)
        self.host = parsed.netloc
        bind = ipaddress.IPv4Address(settings['listen'])
        self.bot = settings['bot_username']
        if (
            not (bind.is_private or bind in ipaddress.IPv4Network('100.64.0.0/10'))
            or bind.is_unspecified
            or bind.is_multicast
            or parsed.scheme != 'https'
            or not parsed.hostname
            or parsed.username is not None
            or self.origin != 'https://' + self.host
            or not re.fullmatch('[a-zA-Z0-9_]{5,32}', self.bot)
            or not re.fullmatch('[1-9][0-9]{3,18}', self.launches.bot_id)
        ):
            raise ValueError('invalid_private_endpoint')
        cert = Path(settings['certificate'])
        key = Path(settings['private_key'])
        if not (cert.is_absolute() and key.is_absolute()) or key.is_symlink() or key.stat().st_mode & 0o077:
            raise ValueError('invalid_certificate_files')
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(cert, key, password=lambda: '')
        self._server = _Server((str(bind), parsed.port or 443), MiniHandler)
        self._server.tls = tls
        self._server.form = self
        self._thread = threading.Thread(target=self._server.serve_forever, args=(0.1,), daemon=True)
        self._thread.start()

    def announce(self, request, post):
        try:
            start = self.launches.add(request)
        except EngineError:
            request.receive(request.destination.owner, 'cancel')
            raise
        link = 'https://t.me/' + self.bot + '?startapp=' + start
        message = (
            'Menunggu hasil di situs. Status dan jeda:'
            if isinstance(request, Panel)
            else 'Input privat. Jangan kirim nilainya ke chat.'
        )
        if isinstance(request, Panel) and request.live:
            message = 'Pantau tab tugas, jeda, atau hentikan:'
        try:
            text = 'Original Chrome · ' + message
            if isinstance(post, TelegramButtons):
                sent = not self.launches.closed and post.deliver(self, request, text, start)
            else:
                sent = not self.launches.closed and post(text + '\n' + link).ok
        except Exception:
            # Transport failures may include links or account details.
            sent = False
        if not sent or self.launches.closed:
            self.launches.drop(start)
            raise EngineError('channel_offline')
        if isinstance(request, Request):
            with self.launches.lock:
                item = self.launches.pending.get(start)
                if item and item.request is request:
                    item.notice = link
        return start

    def present(self, request, post):
        try:
            start = self.announce(request, post)
        except EngineError:
            return 'channel_offline'
        try:
            while request.status in ('waiting', 'processing') and not request.done.wait(0.2):
                request.poll_site()
            status = request.status
            return 'channel_offline' if self.launches.closed and status == 'cancelled' else status
        finally:
            self.launches.drop(start)

    def close(self):
        self.launches.close()
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()
