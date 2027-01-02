"""In-memory Live Browser views. The existing relay and task still own every tab."""

from collections import deque
from contextlib import suppress
from hashlib import sha256
import math
import secrets
import threading
import time
from urllib.parse import urlsplit

from .preview import display_origin
from .surfaces import with_surfaces
from .windows import window_id

FRAME_TTL = 5  # Same freshness window as the Mini App.


# Inspect in Chrome's isolated world. Never send document text, paths or input values.
_VIEW = with_surfaces(r"""(()=>{
 const layers=__SURFACES__(document,true);
 if(self!==top||document.prerendering||!document.body||
    layers.opaqueFrame||layers.privateControls())return null;
 let a=document.activeElement;
 while(a?.shadowRoot?.activeElement)a=a.shadowRoot.activeElement;
 const editable=a&&(a.isContentEditable||a.matches('textarea,input:not([type=password])'));
 // Bind typing to the actual field, without reading it or marking the site's DOM.
 const fields=globalThis.liveFields??=new WeakMap();
 if(editable&&!fields.has(a))fields.set(a,crypto.getRandomValues(new Uint32Array(4)).join('-'));
 return [innerWidth,innerHeight,devicePixelRatio,visualViewport.scale,
         scrollX,scrollY,document.hidden,editable?fields.get(a):''];
})()""")


def live_tasks(provider):
    with provider.lock:
        tasks = list(provider.independent.values()) if not provider.unloading else []
    result = {}
    for task in tasks:
        relay = task.engine.relay
        if (task.phase == 'stopped' or not relay.ledger or relay.manual_window
                or relay.closed or relay.disconnected or not relay.window_key):
            continue
        try:
            owned = relay.ledger.live_tabs(relay)
            # The ledger sorts opaque Chrome IDs, not the order Dyra opened the tabs.
            order = {target: i for i, target in enumerate(task._origins)}
            tabs = tuple(t for t in sorted(owned, key=lambda t: order.get(t, len(order)))
                         if t in task._tabs and window_id(relay.wire, t) == relay.main_window)
            if tabs:
                result[relay.window_key] = task, tabs
        except Exception:
            # Ownership could not be confirmed for this sample.
            continue
    return result


def _private(task, relay):
    return (task._private_binding is not None or task.pending is not None or relay.private_phase
            or relay.private_residue or relay.dialog_sessions)


def _digest(picture):
    return sha256(picture['data'].encode('ascii')).digest()


def pointer(message, width, height):
    x, y = message['x'], message['y']
    if any(type(v) not in (int, float) or not 0 <= v < 1 for v in (x, y)):
        raise ValueError('outside_frame')
    return dict(x=x * width, y=y * height)


class Cast:
    """One selected page per window, never the OS foreground or the whole desktop."""

    def __init__(self, task, target):
        self.task, self.target = task, target
        self.relay = task.engine.relay
        self.wire = self.relay.wire
        self.lease = self.relay.window_key
        self.sid = self.document = self.frame = self.world = None
        self.queue = deque()
        self.lock = threading.RLock()
        self.generation = 0
        self.visibility_epoch = 0
        self.visible = True
        self.image_digest = None
        self.checked_at = time.monotonic()

    def event(self, method, params):
        # Runs under relay.lock on the CDP reader. No blocking I/O here.
        if method == 'Page.screencastFrame':
            self.queue.append((self.visibility_epoch, self.task._view_epoch, params, time.monotonic()))
        elif method == 'Page.screencastVisibilityChanged' and self.visible != params['visible']:
            # Neither switching away nor returning makes an old frame current.
            self.visible = params['visible']
            self.visibility_epoch += 1
            self.frame = None
        elif method in ('Page.frameNavigated', 'Page.navigatedWithinDocument', 'Page.frameDetached',
                        'Page.javascriptDialogOpening', 'Inspector.detached'):
            self.generation += 1
            self.frame = None
            self.queue.clear()

    def stop(self):
        with self.lock:
            sid, self.sid = self.sid, None
            self.frame = self.document = self.world = None
            if not sid:
                return
            with self.relay.lock:
                self.relay.live_casts.pop(sid, None)
                self.visibility_epoch = 0
                self.visible = True
                self.image_digest = None
            self.queue.clear()
            with suppress(Exception):
                self.wire.call('Page.stopScreencast', {}, sid, timeout=1)
            with suppress(Exception):
                self.wire.call('Target.detachFromTarget', dict(sessionId=sid), timeout=1)

    def call(self, method, **params):
        return self.wire.call(method, params, self.sid, timeout=2)

    def owns(self):
        task, relay = self.task, self.relay
        relay.check_device()
        return (task.phase != 'stopped' and task.engine.relay is relay and relay.wire is self.wire
                and relay.window_key == self.lease and not relay.manual_window
                and self.target in task._tabs and self.target in relay.ledger.live_tabs(relay)
                and window_id(self.wire, self.target) == relay.main_window)

    def inspect(self):
        frame = self.call('Page.getFrameTree')['frameTree']['frame']
        address = urlsplit(frame['url'])
        origin = display_origin(frame['url']) or address.scheme + '://'
        if frame.get('unreachableUrl'):
            return None
        if self.world is None:
            self.world = self.call('Page.createIsolatedWorld', frameId=frame['id'])['executionContextId']
        state = self.call('Runtime.evaluate', expression=_VIEW, contextId=self.world,
                          returnByValue=True)['result'].get('value')
        if not state or min(state[:2]) <= 0:
            return None
        return origin, frame['loaderId'], frame['url'], self.generation, state

    def sample(self, *, selected=False):
        task = self.task
        if not task._viewer.acquire(False):
            return 'waiting', None
        try:
            with self.lock:
                if not self.owns():
                    self.stop()
                    return 'closed', None
                if _private(task, self.relay):
                    self.stop()
                    return 'private', None
                if not self.sid:
                    self.sid = self.wire.call('Target.attachToTarget',
                                              dict(targetId=self.target, flatten=True))['sessionId']
                    with self.relay.lock:
                        self.relay.live_casts[self.sid] = self
                    self.call('Page.enable')
                # A frame received during inspection belongs to the next check.
                with self.relay.lock:
                    view_epoch = task._view_epoch
                    pictures = list(self.queue)
                    self.queue.clear()
                info = self.inspect()
                if not info or _private(task, self.relay):
                    self.stop()
                    return 'private', None
                if not self.document:
                    self.document = info[:4]
                    self.call('Page.startScreencast', format='jpeg', quality=72)
                    return 'opening', None
                if self.document != info[:4] or (self.frame and self.frame[2] != task._view_epoch):
                    self.stop()
                    return 'opening', None
                previous = self.frame
                background = info[4][-2]
                for _, _, picture, _ in pictures:
                    self.call('Page.screencastFrameAck', sessionId=picture['sessionId'])
                now = time.monotonic()
                if (pictures and pictures[-1][0] == self.visibility_epoch
                        and now - pictures[-1][3] < FRAME_TTL):
                    epoch, view_epoch, picture, received = pictures[-1]
                elif ((selected and (background or (previous and previous[1] != info)))
                      or (previous and now - self.checked_at >= FRAME_TTL)):
                    # The viewport can change without a new screencast frame after a scroll.
                    # A screenshot can briefly wake Chrome's compositor. Check
                    # the actual document (including document.hidden) on both sides.
                    picture = self.call('Page.captureScreenshot', format='jpeg', quality=72,
                                        fromSurface=True, captureBeyondViewport=False)
                    received = now
                    epoch = self.visibility_epoch
                    current = None if _private(task, self.relay) else self.inspect()
                    if current != info:
                        self.stop()
                        return ('waiting' if current else 'private'), None
                else:
                    if self.frame and self.frame[1] == info:
                        if not self.owns():
                            self.stop()
                            return 'closed', None
                        return 'live', None
                    return ('waiting' if self.frame or self.visibility_epoch else 'opening'), None
                if (not self.owns() or _private(task, self.relay) or info[:4] != self.document
                        or self.generation != info[3]):
                    self.stop()
                    return 'private', None
                # Do not stamp a delayed image with the epoch of a newer agent action.
                if task._view_epoch != view_epoch or not picture.get('data') or time.monotonic() - received >= FRAME_TTL:
                    self.stop()
                    return 'opening', None
                # The stream may echo the snapshot while a gesture is in progress.
                digest = _digest(picture) if selected and background else None
                with self.relay.lock:
                    if epoch != self.visibility_epoch or self.generation != info[3]:
                        return 'waiting', None
                    self.checked_at = received
                    if digest and digest == self.image_digest and previous and previous[1] == info:
                        self.frame = previous
                        return 'live', None
                    self.image_digest = digest
                    self.frame = (secrets.token_urlsafe(12), info, view_epoch)
                    return 'live', picture['data']
        except Exception:
            self.stop()
            return 'waiting', None
        finally:
            task._viewer.release()

    def interact(self, message, *, current=None):
        task = self.task
        with self.lock:
            # Public wait_for owns the writer but only reads. Serialize user input
            # with the end of that observation, never with a private prompt.
            phase = task.phase
            guard = task._state if phase == 'observing' else task.lock
            frame = self.frame
            if (not frame or not self.sid or phase not in ('active', 'observing')
                    or time.monotonic() - self.checked_at >= FRAME_TTL):
                return False
            image, info, epoch = frame
            width, height, *_, editable = info[4]
            action = message['action']
            # A caret repaint invalidates coordinates, not the focused field.
            keyboard = action in ('text', 'key')
            if keyboard:
                if not editable or message.get('focus') != editable:
                    return False
            elif message.get('frame') != image:
                return False
            if not guard.acquire(False):
                return False
            try:
                # Moving a tab to a personal window does not change its document.
                if (not self.owns() or _private(task, self.relay) or task._view_epoch != epoch
                        or self.inspect() != info or not self.owns() or _private(task, self.relay)
                        or task.phase != phase):
                    return False
                with self.relay.lock:
                    if self.frame is not frame or time.monotonic() - self.checked_at >= FRAME_TTL:
                        return False
                    # Apply the same image check before and after a stream echo is acked.
                    if not keyboard and any(
                        not self.image_digest or _digest(picture) != self.image_digest
                        for version, _, picture, _ in self.queue if version == self.visibility_epoch
                    ):
                        return False
                if current is not None and not current():
                    return False
                if action in ('tap', 'scroll'):
                    position = pointer(message, width, height)
                    if action == 'scroll':
                        dx, dy = message['dx'], message['dy']
                        if not all(type(v) in (int,float) and math.isfinite(v) for v in (dx,dy)):
                            return False
                        self.call('Input.dispatchMouseEvent', type='mouseWheel', **position,
                                  deltaX=dx*width, deltaY=dy*height)
                    else:
                        for event in ('mousePressed', 'mouseReleased'):
                            self.call('Input.dispatchMouseEvent', type=event, button='left', clickCount=1, **position)
                elif action == 'text' and isinstance(message.get('text'), str):
                    self.call('Input.insertText', text=message['text'])
                elif action == 'key' and message.get('key') in ('Backspace', 'Enter'):
                    for event in ('keyDown','keyUp'):
                        self.call('Input.dispatchKeyEvent', type=event, key=message['key'],
                                  windowsVirtualKeyCode=8 if message['key']=='Backspace' else 13)
                else:
                    return False
                return True
            finally:
                guard.release()
