"""Optional Telegram Live Browser. HTTPS carries signaling, not pictures or user input."""

import asyncio
from http.client import HTTPSConnection
import json
import os
import re
import secrets
import threading
import time

from .live import Cast, live_tasks, _private
from .live_ui import LIVE_PAGE
from .private import _Handler
from .telegram_private import HttpsApp, LaunchQueries, verify


def ice_servers(settings):
    """Either configured ICE servers or time-limited Cloudflare TURN credentials."""
    turn = settings.get('cloudflare_turn')
    if not turn:
        return settings.get('ice_servers', [])
    key = turn['key_id']
    if not re.fullmatch('[a-zA-Z0-9_-]+', key):
        raise ValueError('invalid_turn_key')
    conn = HTTPSConnection('rtc.live.cloudflare.com', timeout=6)
    try:
        conn.request('POST', f'/v1/turn/keys/{key}/credentials/generate-ice-servers',
                     json.dumps({'ttl': 3600}), {'Content-Type': 'application/json',
                     'Authorization': 'Bearer ' + os.environ[turn['token_env']]})
        reply = conn.getresponse()
        if reply.status != 200:
            raise ValueError('turn_unavailable')
        return json.loads(reply.read())['iceServers']
    finally:
        conn.close()


class Gallery:
    def __init__(self, provider, channel, owner=None):
        self.provider = provider
        self.owner = owner
        self.channel = channel
        self.casts = {}
        self.windows = {}
        self.selected = None
        self.sequence = 0
        self.view = 0
        self.busy = False
        self.visible = True

    def permitted(self, task):
        selected = getattr(self.provider, 'independent_selected', None)
        if selected and not selected():
            return False
        if self.owner is None:
            return True
        actor = getattr(task, 'telegram_actor', None)
        if actor is None:
            # For a task from another platform only Hermes can identify a sole DM owner.
            actor = os.environ.get('TELEGRAM_ALLOWED_USERS', '').strip()
        return actor == self.owner

    def send(self, message):
        self.channel.send(json.dumps(message, separators=(',', ':')))

    async def message(self, raw):
        if not isinstance(raw, str) or self.channel.readyState != 'open':
            return
        try:
            msg = json.loads(raw)
            number = msg['sequence']
            if type(number) is not int or number <= self.sequence:
                return
            self.sequence = number
            action = msg['action']
            if action == 'visibility':
                self.view = number
                self.visible = msg['visible'] is True
                self.selected = None
                if self.visible:
                    self.send(dict(event='visibility', sequence=number))
                return
            if not self.visible:
                return
            if action == 'gallery':
                self.selected = None
                return
            key, tab = msg['window'], msg['tab']
            task, tabs = self.windows[key]
            if tab not in tabs:
                return
            if action == 'select':
                self.selected = (key, tab)
                return
            cast = self.casts.get(key)
            if not cast or cast.task is not task or cast.target != tab:
                return
            if action == 'refresh':
                # The WebView cleared its image while hidden. A static page may
                # never emit another frame. Restart only this viewer's capture.
                frame = cast.frame
                if frame and msg.get('frame') == frame[0]:
                    await asyncio.to_thread(cast.stop)
                return
            selection = self.selected
            if self.busy or selection != (key, tab):
                return

            def current():
                # Re-selecting the same tab after leaving it is a new selection.
                return (self.selected is selection and self.channel.readyState == 'open'
                        and self.permitted(cast.task))

            self.busy = True
            try:
                applied = await asyncio.to_thread(cast.interact, msg, current=current)
            except Exception:
                applied = False
            finally:
                self.busy = False
            if not applied and current():
                self.send(dict(event='changed', window=key))
        except Exception:
            # Never put a typed message or a CDP exception in host diagnostics.
            return

    async def run(self):
        ids = {}
        deferred = None
        view = 0
        try:
            while self.channel.readyState == 'open':
                # A hide and return can both arrive during one capture. Discard
                # that capture and its queued images without touching the task.
                if view != self.view:
                    await self._stop_casts()
                    view = self.view
                tasks = await asyncio.to_thread(live_tasks, self.provider) if self.visible else {}
                tasks = {lease: pair for lease, pair in tasks.items() if self.permitted(pair[0])}
                for lease in tasks.keys() - ids.keys():
                    ids[lease] = secrets.token_urlsafe(9)
                self.windows = {ids[lease]: item for lease, item in tasks.items()}
                if self.selected and (self.selected[0] not in self.windows
                                      or self.selected[1] not in self.windows[self.selected[0]][1]):
                    self.selected = None
                for key in self.casts.keys() - self.windows.keys():
                    await asyncio.to_thread(self.casts.pop(key).stop)
                if view != self.view:
                    continue
                keys = list(self.windows)
                self.send(dict(event='windows', ids=keys))
                # Resume at the first skipped window without moving its gallery tile.
                start = keys.index(deferred) if deferred in self.windows else 0
                deferred = None
                for key in keys[start:] + keys[:start]:
                    task, tabs = self.windows[key]
                    tab = self.selected[1] if self.selected and self.selected[0] == key else task.engine.target
                    if tab not in tabs:
                        tab = tabs[0]
                    cast = self.casts.get(key)
                    if (not cast or cast.task is not task or cast.target != tab
                            or cast.wire is not task.engine.relay.wire):
                        if cast:
                            await asyncio.to_thread(cast.stop)
                        self.casts[key] = cast = Cast(task, tab)
                    if self.channel.bufferedAmount > 256 * 1024 and not _private(task, cast.relay):
                        deferred = deferred or key
                        continue
                    selection = self.selected
                    selected = selection == (key, tab)
                    status, image = await asyncio.to_thread(cast.sample, selected=selected)
                    if not self.visible or view != self.view:
                        break
                    # Stop can precede release of the window and its CDP connection.
                    if (task.phase == 'stopped' or not self.permitted(task) or ids.get(cast.lease) != key
                            or cast.lease != task.engine.relay.window_key):
                        del self.windows[key]
                        if self.selected and self.selected[0] == key:
                            self.selected = None
                        self.send(dict(event='windows', ids=list(self.windows)))
                        continue
                    if selected and self.selected is not selection:
                        continue
                    frame = cast.frame
                    if _private(task, cast.relay):
                        status, image = 'private', None
                    elif (cast.wire is not task.engine.relay.wire
                          or (status == 'live' and (not frame or frame[2] != task._view_epoch))):
                        # A reconnect or agent action can overtake sample() before send.
                        status, image = 'waiting', None
                    live = status == 'live' and frame is not None
                    if not live:
                        image = None
                    self.send(dict(event='page', window=key, tabs=tabs, tab=tab, status=status,
                                   origin=frame[1][0] if live else '', frame=frame[0] if live else '',
                                   focus=frame[1][4][-1] if live else '',
                                   size=len(image) if image else 0))
                    if image:
                        # Bound every SCTP message, even on a full-size HiDPI display.
                        for i in range(0, len(image), 32768):
                            self.channel.send(image[i:i+32768].encode('ascii'))
                await asyncio.sleep(.18 if self.selected else .4)
        finally:
            await self._stop_casts()

    async def _stop_casts(self):
        for cast in self.casts.values():
            await asyncio.to_thread(cast.stop)
        self.casts.clear()


class LiveHandler(_Handler):
    def send_header(self, keyword, value):
        if keyword == 'Content-Security-Policy':
            value = value.replace("connect-src 'self';", "img-src data:; connect-src 'self' " +
                                  self.server.form.signal + ";")
        super().send_header(keyword, value)

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', self.server.form.origin)
        self.send_header('Access-Control-Allow-Headers', 'content-type')
        self.send_header('Access-Control-Allow-Methods', 'POST')
        super().end_headers()

    def do_GET(self):
        app = self.server.form
        route = re.fullmatch(r'/live/([A-Za-z0-9_-]{24})', self.path)
        if (not route and self.path != '/live') or self.headers.get_all('Host') != [app.host]:
            return self._reply(404)
        nonce = secrets.token_urlsafe(24)
        page = LIVE_PAGE.replace('NONCE', nonce).replace('SIGNAL_ORIGIN', app.signal)
        self._reply(200, page.replace('__LIVE_BUTTON__', route[1] if route else ''), nonce)

    def signaling(self):
        app = self.server.form
        return (self.path == '/live/signal' and self.headers.get_all('Host') == [app.signal[8:]]
                and self.headers.get_all('Origin') == [app.origin])

    def do_OPTIONS(self):
        self._reply(204 if self.signaling() else 403)

    def do_POST(self):
        app = self.server.form
        if (not self.signaling() or self.headers.get_all('Content-Type') != ['application/json']
                or len(self.headers.get_all('Content-Length', [])) != 1 or 'Transfer-Encoding' in self.headers):
            return self._reply(403)
        try:
            body = self._input()
            if body['action'] == 'open':
                launch = body['value']
                owner, query, issued = verify(launch['data'], app.bot_id, time.time(), inline=True)
                with app.lock:
                    created, selector = app.owners[owner]
                    if created is None or issued + 5 < created or launch['button'] != selector:
                        raise ValueError()
                    app.queries.take(app.bot_id, query, issued, time.time())
                operation = app.offer(owner)
            elif body['action'] == 'answer':
                operation = app.answer(body['value'])
            else:
                raise ValueError()
            future = asyncio.run_coroutine_threadsafe(operation, app.loop)
            result = future.result(timeout=20)
        except Exception:
            return self._reply(403)
        self._reply(200, json.dumps(result))


class LiveApp(HttpsApp):
    def __init__(self, settings, provider, loop, *, queries=None):
        from aiortc import RTCPeerConnection  # optional: verify before publishing the button

        self.provider, self.loop = provider, loop
        self.settings = dict(settings)
        self.signal = settings.get('signaling_origin', settings['origin'])
        if not re.fullmatch(r'https://[A-Za-z0-9.-]+(?::[0-9]+)?', self.signal):
            raise ValueError('invalid_signaling_origin')
        self.lock = threading.Lock()
        self.queries = queries or LaunchQueries()
        self.owners, self.pending = {}, {}
        self.peers = set()
        super().__init__(settings, LiveHandler)

    def announce(self, owner, post):
        issued = int(time.time())
        with self.lock:
            _, selector = self.owners.setdefault(owner, (None, secrets.token_urlsafe(18)))
        if not post.web_app(self.bot_id, self.bot, owner, 'Chrome · Jendela agent', 'Lihat Live Browser',
                            self.origin + '/live/' + selector):
            return False
        with self.lock:
            if self.owners.get(owner) == (None, selector):
                self.owners[owner] = (issued, selector)
        return True

    async def offer(self, owner=None):
        from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection

        servers = await asyncio.to_thread(ice_servers, self.settings)
        peer = RTCPeerConnection(RTCConfiguration(iceServers=[RTCIceServer(**s) for s in servers]))
        self.peers.add(peer)
        claim = secrets.token_urlsafe(32)
        channel = peer.createDataChannel('live')
        gallery = Gallery(self.provider, channel, owner)

        @channel.on('open')
        async def start():
            try:
                await gallery.run()
            except Exception:
                await peer.close()

        channel.on('message', gallery.message)
        channel.on('close', peer.close)

        @peer.on('connectionstatechange')
        async def changed():
            if peer.connectionState in ('failed', 'closed'):
                self.pending.pop(claim, None)
                self.peers.discard(peer)
                if peer.connectionState == 'failed':
                    await peer.close()

        async def expire():
            if self.pending.pop(claim, None) is not None or peer.connectionState != 'connected':
                await peer.close()

        try:
            await peer.setLocalDescription(await peer.createOffer())
            self.pending[claim] = peer
            self.loop.call_later(45, lambda: self.loop.create_task(expire()))
            return dict(claim=claim, offer=peer.localDescription.sdp, iceServers=servers)
        except Exception:
            await peer.close()
            raise

    async def answer(self, body):
        from aiortc import RTCSessionDescription

        peer = self.pending.pop(body['claim'])
        try:
            await peer.setRemoteDescription(RTCSessionDescription(sdp=body['sdp'], type='answer'))
        except Exception:
            await peer.close()
            raise
        return dict(connected=True)

    def close(self):
        with self.lock:
            self.owners.clear()
        super().close()
        if self.loop.is_running():
            for peer in tuple(self.peers):
                asyncio.run_coroutine_threadsafe(peer.close(), self.loop)
