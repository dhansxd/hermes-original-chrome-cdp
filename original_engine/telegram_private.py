"""Optional first-party HTTPS surface. Bot tokens and credentials never go through Telegram chat."""

import asyncio
import base64
import ipaddress
import json
import re
import ssl
import threading
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from .private import _PrivateHTTPServer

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
