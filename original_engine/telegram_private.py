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
from .private_ui import MINI_PAGE, wording
from .harness import EngineError

# https://core.telegram.org/bots/webapps#validating-data-for-third-party-use
_PRODUCTION = bytes.fromhex('e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d')


_LAUNCH_TTL = 90


def _fresh(issued, now):
    return -5 <= now - issued <= _LAUNCH_TTL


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
    button: str = ''


class LaunchQueries:
    """One signed Telegram query can start only one flow on this gateway."""

    def __init__(self):
        self.lock = threading.Lock()
        self.used = {}

    def take(self, bot, query, issued, now):
        with self.lock:
            self.used = {k: t for k, t in self.used.items() if t + _LAUNCH_TTL >= now}
            if not _fresh(issued, now) or (bot, query) in self.used:
                raise ValueError('unavailable')
            self.used[bot, query] = issued


class Launches:
    def __init__(self, bot_id, *, clock=time.time, queries=None, signed_start=False):
        self.bot_id = str(bot_id)
        self.signed_start = signed_start
        self.queries = queries
        self.lock = threading.Lock()
        self.pending = {}
        self.offers = {}
        self.closed = False
        self.clock = clock

    def add(self, request):
        with self.lock:
            if self.closed or request.status != 'waiting':
                raise EngineError('channel_offline')
            start = secrets.token_urlsafe(24)
            # A DM selector is not a start token or a session grant.
            button = ''
            if self.signed_start or self.queries is not None:
                button = secrets.token_urlsafe(24 if self.signed_start else 18)
            self.pending[start] = Pending(request, int(self.clock()), button=button)
            return start

    def claim(self, raw, *, button=None, selector=''):
        if self.signed_start:
            user, ref, issued = verify(raw, self.bot_id, self.clock())
            if button is not None or ref != selector:
                raise ValueError('invalid_button')
        elif button is None:
            user, start, issued = verify(raw, self.bot_id, self.clock())
        else:
            if not isinstance(button, str) or not re.fullmatch('inline|[A-Za-z0-9_-]{32}', button):
                raise ValueError('invalid_button')
            user, query, issued = verify(raw, self.bot_id, self.clock(), inline=True)
            start = button
        with self.lock:
            if self.closed:
                raise ValueError('unavailable')
            if self.signed_start:
                # Only the public DM reference is in the link, never a grant or its prefix.
                start = next((k for k, item in self.pending.items() if item.button == ref), None)
            elif button is not None:
                # A signed inline launch sees only its original pending requests.
                # A refresh can shrink the list, not claim a newer task or pick
                # the remaining option on the user's behalf.
                now = self.clock()
                self.offers = {q: offer for q, offer in self.offers.items() if offer[0] >= now - _LAUNCH_TTL}
                if not _fresh(issued, now):
                    raise ValueError('unavailable')
                if query not in self.offers:
                    if button != 'inline':
                        raise ValueError('unavailable')
                    ids = tuple(key for key, item in self.pending.items()
                                if item.session is None and item.request.destination.owner == user
                                and item.created <= issued + 5 and item.request.status == 'waiting')
                    if self.queries is not None:
                        if not selector or not any(self.pending[k].button == selector for k in ids):
                            raise ValueError('unavailable')
                        self.queries.take(self.bot_id, query, issued, now)
                    self.offers[query] = (issued, ids, selector)
                timestamp, ids, original = self.offers[query]
                if timestamp != issued or not ids or (button == 'inline' and selector != original):
                    raise ValueError('unavailable')
                if button == 'inline':
                    if len(ids) > 1:
                        launch_ms = int((issued + _LAUNCH_TTL - now) * 1000)
                        choices = [dict(id=key, text=item.request.summary(),
                                        remaining_ms=min(launch_ms, item.request.describe()['remaining_ms']))
                                   for key in ids
                                   if (item := self.pending.get(key)) and item.session is None
                                   and item.request.destination.owner == user and item.request.status == 'waiting']
                        if not choices:
                            raise ValueError('unavailable')
                        return dict(choices=choices)
                    start = ids[0]
                elif button not in ids:
                    raise ValueError('unavailable')
            item = self.pending.get(start)
            if (
                item is None
                or item.session is not None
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
                if self.offers.get(query) != (issued, ids, original):
                    raise ValueError('unavailable')
                self.offers[query] = (issued, (), original)
            item.session = session
            return dict(details, access=start + '.' + session)

    def request(self, token):
        start, _, session = token.partition('.')
        with self.lock:
            item = self.pending.get(start)
            if item and item.session and secrets.compare_digest(item.session.encode(), session.encode()):
                return item.request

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
            self.offers.clear()
        for item in pending.values():
            item.request.receive(item.request.destination.owner, 'cancel')


class MiniHandler(_Handler):
    _input_keys = _Handler._input_keys | {'access'}
    # Preserve the form's previous byte budget when moving the 76-byte
    # session grant from a header into the JSON envelope.
    _body_overhead = len(',"access":""') + 76

    def do_GET(self):
        form = self.server.form
        if form.launches.signed_start:
            route = re.fullmatch(r'/private\?tgWebAppStartParam=([A-Za-z0-9_-]{32})', self.path)
        else:
            route = re.fullmatch(r'/private/([A-Za-z0-9_-]{24})', self.path)
        if self.headers.get_all('Host') != [form.host] or not (route or self.path in ('/', '/private')):
            return self._reply(404)
        nonce = secrets.token_urlsafe(24)
        button = form.inline + ('/' + route[1] if route else '')
        page = MINI_PAGE.replace('NONCE', nonce).replace('__INLINE_LAUNCH__', button)
        self._reply(200, page, nonce)

    def do_POST(self):
        form = self.server.form
        if not self._input_headers(form):
            return self._reply(403)
        access = self.headers.get('X-Private-Request', '')
        try:
            body = self._input()
            # A WebView already open during an update may still use the old
            # header. Never accept two sources for the same request.
            if access == 'body':
                access = body.pop('access')
                if not isinstance(access, str):
                    return self._reply(403)
            elif 'access' in body:
                return self._reply(403)
            if body['action'] == 'describe' and isinstance(body.get('value'), str):
                button = body['value']
                if button == 'inline':
                    return self._reply(403)
                page, _, selector = button.partition('/')
                if page == form.inline:
                    button = None if form.launches.signed_start else 'inline'
                return self._reply(200, json.dumps(form.launches.claim(access, button=button, selector=selector)))
            request = form.launches.request(access)
            if request is None:
                return self._reply(403)
            return self._respond(request, body)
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
        with app.launches.lock:
            selector = app.launches.pending[start].button
        if app.launches.signed_start:
            url = f'https://t.me/{app.bot}?startapp={selector}'
        else:
            url = app.origin + '/private' + ('/' + selector if selector else '')
        return self.web_app(app.launches.bot_id, app.bot, request.destination.owner, text,
                            wording(request.destination)['title'], url, direct=app.launches.signed_start)

    def web_app(self, bot_id, username, owner, text, title, url, *, direct=False):
        from telegram import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

        if not self.binding:
            return False
        application, loop = self.binding
        bot = application.bot
        if (
            not application.running or not loop.is_running()
            or str(bot.id) != bot_id or bot.username.lower() != username.lower()
        ):
            return False
        button = InlineKeyboardButton(title, url=url) if direct else InlineKeyboardButton(title, web_app=WebAppInfo(url))
        receipt = self.post(text)
        if not receipt.ok or not receipt.message_id:
            return False
        chat, message = int(owner), int(receipt.message_id)

        def replace(markup):
            if not application.running or not loop.is_running():
                return False
            edit = bot.edit_message_reply_markup(chat_id=chat, message_id=message, reply_markup=markup)
            return bool(asyncio.run_coroutine_threadsafe(edit, loop).result(timeout=30))

        if not replace(InlineKeyboardMarkup([[button]])):
            return False
        # Retire only the button on the original receipt.
        return lambda: replace(None)


class HttpsApp:
    """Each Telegram app has its own origin, listener and handler."""

    def __init__(self, settings, handler):
        self.bot_id = str(settings['bot_id'])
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
            or not re.fullmatch('[1-9][0-9]{3,18}', self.bot_id)
        ):
            raise ValueError('invalid_private_endpoint')
        port = settings.get('listen_port', parsed.port or 443)
        termination = settings.get('tls_termination', 'local')
        if type(port) is not int or not 1 <= port <= 65535 or termination not in ('local', 'proxy'):
            raise ValueError('invalid_private_endpoint')
        if termination == 'proxy':
            # Only the loopback hop is HTTP. Host, Origin and Telegram's
            # signed launch are verified exactly as for direct HTTPS.
            if not bind.is_loopback:
                raise ValueError('invalid_private_endpoint')
            self._server = _PrivateHTTPServer((str(bind), port), handler)
        else:
            cert = Path(settings['certificate'])
            key = Path(settings['private_key'])
            if not (cert.is_absolute() and key.is_absolute()) or key.is_symlink() or key.stat().st_mode & 0o077:
                raise ValueError('invalid_certificate_files')
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.minimum_version = ssl.TLSVersion.TLSv1_2
            tls.load_cert_chain(cert, key, password=lambda: '')
            self._server = _Server((str(bind), port), handler)
            self._server.tls = tls
        self._server.form = self
        self._thread = threading.Thread(target=self._server.serve_forever, args=(0.1,), daemon=True)
        self._thread.start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()


class MiniApp(HttpsApp):
    def __init__(self, settings, *, queries=None):
        # A waiting WebView from before a restart must not claim a new task
        # at the same origin. This identifies the page generation, not the owner.
        self.inline = 'inline.' + secrets.token_urlsafe(12)
        signed_start = settings.get('signed_start', False)
        if type(signed_start) is not bool:
            raise ValueError('invalid_private_endpoint')
        self.launches = Launches(settings['bot_id'], queries=queries, signed_start=signed_start)
        super().__init__(settings, MiniHandler)

    def announce(self, request, post):
        try:
            start = self.launches.add(request)
        except EngineError:
            request.receive(request.destination.owner, 'cancel')
            raise
        try:
            text = 'Original Chrome · ' + wording(request.destination)['title'] + '. Gunakan tombol di bawah, bukan balasan chat.'
            sent = not self.launches.closed and post.deliver(self, request, text, start)
        except Exception:
            sent = False
        if not sent:
            self.launches.drop(start)
            raise EngineError('channel_offline')
        return start, sent

    def present(self, request, post):
        try:
            start, retire = self.announce(request, post)
        except EngineError:
            return 'channel_offline'
        try:
            while request.status in ('waiting', 'processing', 'showing') and not request.done.wait(0.2):
                request.poll_site()
            status = request.status
            return 'channel_offline' if self.launches.closed and status == 'cancelled' else status
        finally:
            self.launches.drop(start)
            # Revocation is local and final even if Telegram is unreachable.
            try:
                retire()
            except Exception:
                pass

    def close(self):
        self.launches.close()
        super().close()
