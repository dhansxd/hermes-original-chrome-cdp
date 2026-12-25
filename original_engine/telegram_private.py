"""Optional first-party HTTPS surface. Bot tokens and credentials never go through Telegram chat."""

import base64
import ipaddress
import json
import re
import secrets
import ssl
import threading
import time
from dataclasses import dataclass
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from .private import _Handler, _PAGE
from .panel import Panel

# https://core.telegram.org/bots/webapps#validating-data-for-third-party-use
_PRODUCTION = bytes.fromhex('e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d')


def verify(raw, bot_id, now, *, public_key=_PRODUCTION):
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
        start = fields['start_param']
        if (
            not -5 <= now - issued <= 90
            or type(user) is not int
            or user <= 0
            or not re.fullmatch('[A-Za-z0-9_-]{32}', start)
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


class Launches:
    def __init__(self, bot_id, *, clock=time.time):
        self.bot_id = str(bot_id)
        self.lock = threading.Lock()
        self.pending = {}
        self.clock = clock

    def add(self, request):
        with self.lock:
            start = secrets.token_urlsafe(24)
            self.pending[start] = Pending(request, int(self.clock()))
            return start

    def claim(self, raw):
        user, start, issued = verify(raw, self.bot_id, self.clock())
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
            if isinstance(item.request, Panel):
                item.controller = item.request.bind(issued, self.clock())
            item.session = secrets.token_urlsafe(32)
            return dict(item.request.describe(), access=start + '.' + item.session)

    def request(self, token):
        start, _, session = token.partition('.')
        with self.lock:
            item = self.pending.get(start)
            if item and item.session and secrets.compare_digest(item.session.encode(), session.encode()):
                return item.controller or item.request

    def drop(self, start):
        with self.lock:
            item = self.pending.pop(start, None)
        if item:
            item.request.receive(item.request.destination.owner, 'cancel')

    def close(self):
        with self.lock:
            starts = list(self.pending)
        for start in starts:
            self.drop(start)


_PANEL = """
if (d.panel) {
 const box=document.createElement('section');
 scope.after(box);
 let busy=false, ended=false;
 function button(label,action,data) {
   const el=document.createElement('button');
   el.textContent=label; el.type='button'; box.append(el);
   el.onclick=async()=>{
     if(busy||ended)return;
     busy=true;box.replaceChildren();
     try {
       const result=await send(action,data);
       if(result==='stopped')ended=true;
       scope.textContent=result;
     }catch{ended=true;scope.textContent='Disconnected';}
     finally{busy=false;}
     if(!ended)refresh();
   };
 }
 async function refresh(){
   if(ended||busy)return;
   busy=true;
   try {
     const r=JSON.parse(await send('status'));
     scope.textContent=[r.connected?'Online':'Disconnected',r.phase,
                       r.private?'Private · hidden':'Status only',
                       (r.remaining<=30?'Expiring · ':'')+r.remaining+'s'].join(' · ');
     box.replaceChildren();
     for(const t of r.tabs)button((t.view?'✓ ':'')+(t.child?'Popup ':'Tab ')+t.slot+
                              (t.current?' · target':''),'select',{revision:r.revision,slot:t.slot});
     if(r.connected)button(r.phase==='paused'?'Resume checks':'Pause · use Chrome locally',
                            r.phase==='paused'?'resume':'pause',{revision:r.revision});
     button('Stop','stop',{revision:r.revision});
   }catch{ended=true;box.replaceChildren();scope.textContent='Disconnected or finished. Reopen the status link if paused.';}
   finally{busy=false;}
 }
 await refresh();const timer=setInterval(refresh,1200);
 addEventListener('pagehide',()=>{ended=true;clearInterval(timer);send('cancel',undefined,true).catch(()=>{});});
 return;
}
"""

_MINI_PAGE = _PAGE.replace(
    'const key = location.hash.slice(1);',
    # A reused WebView may navigate only the fragment. Destroy the old UI before accepting a fresh launch.
    "addEventListener('hashchange',()=>{if(new URLSearchParams(location.hash.slice(1)).has('tgWebAppData'))"
    "{document.querySelector('input').value='';document.querySelector('form').hidden=true;location.reload();}});"
    "let key=new URLSearchParams(location.hash.slice(1)).get('tgWebAppData') || '';",
).replace(
    "const d = JSON.parse(await send('describe'));",
    "const d=JSON.parse(await send('describe')); key=d.access; delete d.access;" + _PANEL,
)


class MiniHandler(_Handler):
    def do_GET(self):
        form = self.server.form
        if self.headers.get('Host') != form.host or self.path.partition('?')[0] != '/':
            return self._reply(404)
        nonce = secrets.token_urlsafe(24)
        self._reply(200, _MINI_PAGE.replace('NONCE', nonce), nonce)

    def do_POST(self):
        form = self.server.form
        if (
            self.headers.get('Host') != form.host
            or self.headers.get('Origin') != form.origin
            or self.headers.get('Content-Type') != 'application/json'
            or self.headers.get('Transfer-Encoding')
            or self.path != '/input'
        ):
            return self._reply(403)
        access = self.headers.get('X-Private-Request', '')
        try:
            size = int(self.headers['Content-Length'])
            if not 0 < size <= 49152:
                return self._reply(400)
            body = json.loads(self.rfile.read(size))
            if body == {'action': 'describe'}:
                return self._reply(200, json.dumps(form.launches.claim(access)))
            request = form.launches.request(access)
            if request is None:
                return self._reply(403)
            status = request.receive(request.destination.owner, body['action'], body.get('value'))
            self._reply(200, status)
        except (TypeError, ValueError, OSError, RecursionError, KeyError, ImportError):
            return self._reply(403)


class _Server(ThreadingHTTPServer):
    def get_request(self):
        conn, peer = super().get_request()
        conn.settimeout(4)
        return self.tls.wrap_socket(conn, server_side=True, do_handshake_on_connect=False), peer

    def handle_error(self, *args):
        # No request headers, client IDs, body or tracebacks to the host.
        return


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

    def present(self, request, post):
        start = self.launches.add(request)
        try:
            link = 'https://t.me/' + self.bot + '?startapp=' + start
            handle = post('Original Chrome · Input privat. Jangan kirim nilainya ke chat.\n' + link)
            if not handle.ok:
                return 'channel_offline'
            while request.status in ('waiting', 'processing') and not request.done.wait(0.2):
                pass
            return request.status
        finally:
            self.launches.drop(start)

    def close(self):
        self.launches.close()
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()
