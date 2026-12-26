"""Protected in-memory viewport for a signed task panel. No pixels or DOM strings in the frame."""

import hashlib
import json
import re
import secrets
import time
from contextlib import nullcontext
from urllib.parse import urlsplit

from .native_surface import NativeSurface
from .surfaces import with_surfaces

# The viewer can render these fixed labels, never text taken from the page.
LABELS = (
    '',
    'Beranda',
    'Cari',
    'Kembali',
    'Berikutnya',
    'Lanjut',
    'Laporan',
    'Ringkasan',
    'Riwayat',
    'Tutup',
    'Selesai',
    'Bantuan',
    'Menu',
    'Dashboard',
    'Home',
    'Next',
    'Back',
    'Search',
    'Help',
    'Overview',
    'Reports',
    'History',
    'Cancel',
    'Close',
    'Settings',
    'Pengaturan',
    'Batal',
    'Detail',
    'Hasil',
    'Daftar',
    'Filter',
    'Domains',
    'About',
    'Tentang',
    'More information',
)


def display_origin(url):
    """Bind to the HTTPS origin requested by the task, not a redirect, title, referrer or path."""
    try:
        address = urlsplit(url)
        if (
            address.scheme != 'https'
            or address.username is not None
            or not address.hostname
            or not re.fullmatch(r'[a-z0-9.-]{1,253}', address.hostname)
        ):
            return None
        port = address.port
        if port == 0:
            return None
        return 'https://' + address.hostname + (f':{port}' if port and port != 443 else '')
    except (TypeError, ValueError):
        return None


# Coordinates are quantized to a fixed grid and clipped to the current viewport.
# No selectors, field/attribute values, colors, link targets or arbitrary strings in the result.
_LAYOUT_FUNCTION = with_surfaces(r"""(anchors=>{
 if(self!==top||location.protocol!=='https:'||document.prerendering||document.wasDiscarded||
    document.readyState!=='complete'||document.contentType!=='text/html'||!document.body)return null;
 const protectedContent='input[autocomplete^="cc-" i],[contenteditable]:not([contenteditable=false]),'+
   'iframe,frame,object,embed,dialog[open],[aria-modal=true],[role=dialog],[role=alertdialog]';
 if(document.querySelector(protectedContent)||document.designMode==='on'||
    document.getElementsByTagName('*').length>12000)return null;
 const layers=__SURFACES__(document);
 if(layers.blocked||layers.shadowLayout||layers.nestedPrivate||document.querySelector(layers.privateInputs))return null;
 for(const n of document.querySelectorAll('textarea,input:not([type=hidden])')){
   if(n.value&& !['button','submit','radio','checkbox','reset'].includes(n.type))return null;
 }
 const labels=__LABELS__.map(s=>s.toLowerCase());
 const parts=['header,footer,nav,main,aside,section,article,[role=navigation]',
   'img,svg,video,canvas,picture', 'p,li,td,th,blockquote,pre,label,[role=status]',
   'h1,h2,h3,h4,h5,h6,[role=heading]', 'a[href],[role=link]',
   'input,select,textarea,[role=textbox]', 'button,[role=button],[role=tab],summary'];
 const w=innerWidth,h=innerHeight;
 if(w<120||h<96||w>16384||h>16384)return null;
 const out=[];
 const grid=v=>Math.max(0,Math.min(256,Math.round(v*256)));
 for(let k=0;k<parts.length;k++){
  for(const n of document.querySelectorAll(parts[k])){
   const b=n.getBoundingClientRect();
   if(b.width<4||b.height<4||b.bottom<=0||b.right<=0||b.top>=h||b.left>=w)continue;
   if(!n.checkVisibility({opacityProperty:true,visibilityProperty:true})||
      n.closest('[inert],[hidden],[aria-hidden=true]'))continue;
   const x=grid(b.left/w),y=grid(b.top/h),r=grid(b.right/w),d=grid(b.bottom/h);
   if(x>=r||y>=d)continue;
   let label=0;
   if((k===3||k===4||k===6)&&n.childNodes.length===1&&n.firstChild.nodeType===3){
     const text=n.firstChild.nodeValue;
     if(text.length<=32)label=Math.max(0,labels.indexOf(text.trim().toLowerCase()));
   }
   const state=n.matches(':disabled,[aria-disabled=true]')?1:
     n.matches('[aria-selected=true],[aria-current=page],:checked')?2:0;
   // Optional identity map stays inside this isolated world, never in the frame.
   if(anchors&&label&&state!==1&&((k===4&&n.localName==='a')||(k===6&&n.localName==='summary')))
     anchors.set(n,out.length);
   out.push([k,x,y,r,d,label,state]);
   if(out.length>240)return null;
  }
 }
 return out.length?[Math.round(w/h*100),out]:null;
})""").replace('__LABELS__', json.dumps(LABELS))
_LAYOUT = _LAYOUT_FUNCTION + '()'


def validated(data):
    if not isinstance(data, list) or len(data) != 2:
        return None
    aspect, boxes = data
    if (
        type(aspect) is not int
        or not 20 <= aspect <= 500
        or not isinstance(boxes, list)
        or not 1 <= len(boxes) <= 240
    ):
        return None
    for box in boxes:
        if not isinstance(box, list) or len(box) != 7 or any(type(x) is not int for x in box):
            return None
        role, x, y, r, d, label, state = box
        if not (
            0 <= role <= 6
            and 0 <= x < r <= 256
            and 0 <= y < d <= 256
            and 0 <= label < len(LABELS)
            and (not label or role in (3, 4, 6))
            and 0 <= state <= 2
        ):
            return None
    return dict(aspect=aspect, boxes=boxes)


def _frame_binding(tree, origin, *, allow_frames=False):
    """Keep the live CDP tree local. Only an ordinary pause may bind direct same-origin children."""

    def identify(frame):
        if (
            frame.get('unreachableUrl')
            or not frame.get('id')
            or not frame.get('loaderId')
            or display_origin(frame['url']) != origin
            or frame.get('securityOrigin') != origin
        ):
            raise ValueError
        return frame['id'], frame['loaderId'], frame['url'], frame.get('urlFragment', '')

    parent = identify(tree['frame'])
    children = []
    seen = {parent[0]}
    for child in tree.get('childFrames', ()):
        if not allow_frames or child.get('childFrames') or child['frame'].get('parentId') != parent[0]:
            raise ValueError
        item = identify(child['frame'])
        if item[0] in seen:
            raise ValueError
        seen.add(item[0])
        children.append(item)
    return (*parent, tuple(children))


class _NativeBlock(Exception):
    """No diagnostic text, geometry or identity can enter a viewer reply."""

    def __init__(self, status):
        self.reason = (
            'native_dialog_pending' if status == 'native_dialog_pending' else 'native_surface_unverified'
        )
        super().__init__(self.reason)


def _clear_native(observer, target, report):
    status = observer.check(target)
    if report and status:
        raise _NativeBlock(status)
    return not status


def _pause_binding(before, value, nonce, *, exact=False):
    if value == 'anonymous':
        result = ('same_document', before[1])
    elif isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value):
        result = ('account', value)
    else:
        return None
    if before[-1] or exact:
        # No paths, fragments, account labels or raw frame IDs in the paused task.
        material = json.dumps([nonce, before, result]).encode()
        return ('exact' if exact else 'framed', hashlib.sha256(material).hexdigest())
    return result


def _observe(
    engine, target, origin, *, pause=None, reading=None, allow_frames=False, report=False, exact=False
):
    """Observe one authorized page, never the desktop or the URL of a different target."""
    relay = engine.relay
    relay.check_device()
    observer = NativeSurface(relay)

    def clear():
        return _clear_native(observer, engine.target, report) and (
            target == engine.target or _clear_native(observer, target, report)
        )

    if not clear():
        return None
    wire = relay.wire
    sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True), timeout=0.35)['sessionId']
    try:

        def call(method, params=None):
            return wire.call(method, params or {}, sid, timeout=0.35)

        def binding():
            return _frame_binding(
                call('Page.getFrameTree')['frameTree'],
                origin,
                allow_frames=allow_frames and pause is not None and reading is None,
            )

        before = binding()
        world = call('Page.createIsolatedWorld', dict(frameId=before[0], worldName='original-chrome-view'))
        with reading.dispatch(before[1]) if reading else nullcontext():
            expression = _LAYOUT
            if reading:
                expression = reading.expression()
            elif pause is not None:
                expression = '(' + _CHECKPOINT + ')(' + json.dumps([*pause, len(before[-1])]) + ')'
            reply = call(
                'Runtime.evaluate',
                dict(
                    expression=expression,
                    contextId=world['executionContextId'],
                    returnByValue=True,
                    awaitPromise=reading is not None or pause is not None,
                    silent=True,
                    timeout=220,
                ),
            )
        value = reply['result'].get('value')
        if reading:
            result = reading.result(value, before[1])
        elif pause is None:
            result = validated(value)
        else:
            result = _pause_binding(before, value, pause[0], exact=exact)
        if 'exceptionDetails' in reply or not result or before != binding():
            return None
    finally:
        wire.call('Target.detachFromTarget', dict(sessionId=sid), timeout=0.35)
    relay.check_device()
    return result if clear() else None


def read_layout(engine, target, origin):
    return _observe(engine, target, origin, report=True)


# Unlike the layout this comparison never goes to the panel. No identifiers,
# page text, account names or hashes are returned to the host or written to disk.
# Without an account marker only the same document may be handed back.
_CHECKPOINT = with_surfaces(r"""async ([nonce,returning,count])=>{
 if(document.readyState!=='complete'||document.prerendering||document.wasDiscarded||
    self!==top||location.protocol!=='https:'||document.contentType!=='text/html')return null;
 const surfaces=__SURFACES__;
 const check=()=>{
   const layers=surfaces(document);
   // Compare both inventories: an out-of-process or inaccessible iframe may
   // not appear under this target in Page.getFrameTree.
   const frames=layers.across('iframe,frame');
   // Chrome's indexed windows omit shadow children; CDP includes them.
   if(frames.length!==count||window.length!==document.querySelectorAll('iframe,frame').length)return null;
   const names=[];
   for(const n of frames){
     const d=n.contentDocument;
     if(!d||n.localName!=='iframe'||n.hasAttribute('srcdoc')||n.hasAttribute('sandbox')||
        d.location.origin!==location.origin||d.readyState!=='complete'||d.contentType!=='text/html'||
        !d.defaultView||d.defaultView.frameElement!==n||d.defaultView.length||
        d.designMode==='on'||d.wasDiscarded||d.prerendering)return null;
     const child=surfaces(d);
     if(child.accounts().length||child.nestedPrivate||child.shadowLayout||
        child.across('form,input,textarea,select,[contenteditable],[role=textbox],iframe,frame,object,embed').length)
       return null;
     names.push([n.getAttribute('name'),n.getAttribute('title')]);
   }
   if(returning&&(layers.blocked||layers.privateControls()||
       document.querySelector('dialog[open],[aria-modal=true],[role=alertdialog],'+layers.privateInputs)))return null;
   const found=layers.accounts();
   if(!found.length)return count?JSON.stringify([null,names]):'';
   if(found.length!==1)return null;
   const label=found[0];
   if(!layers.visible(label)||layers.inside(label,'form,[contenteditable]')||
      label.matches('input,textarea,select')||layers.parts(label,'input,textarea,select').length)return null;
   const value=label.innerText.trim();
   if(!value||value.length>256)return null;
   return count?JSON.stringify([value,names]):value;
 };
 const value=check();
 if(value===null)return null;
 if(!value)return 'anonymous';
 const bytes=new TextEncoder().encode(nonce+':'+value);
 const digest=await crypto.subtle.digest('SHA-256',bytes);
 if(check()!==value)return null;
 return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
}""")


def private_checkpoint(field, origin):
    """Bind an unanswered form in its own isolated world. Never attach a viewer."""

    def frame():
        return _frame_binding(field._call('Page.getFrameTree')['frameTree'], origin)

    try:
        before = frame()
        nonce = secrets.token_hex(16)
        reply = field._call(
            'Runtime.callFunctionOn',
            {
                'objectId': field.handle,
                'functionDeclaration': _CHECKPOINT,
                'arguments': [{'value': [nonce, False, 0]}],
                'awaitPromise': True,
                'returnByValue': True,
                'silent': True,
            },
        )
        if 'exceptionDetails' in reply or before != frame():
            return None
        binding = _pause_binding(before, reply['result'].get('value'), nonce, exact=True)
        if binding:
            return (field.target, origin, nonce, binding)
    except (AttributeError, LookupError, OSError, RuntimeError, TypeError, ValueError):
        # Missing evidence prevents handback, not the original private request.
        return None


def checkpoint(task, target, *, returning=False, allow_frames=False):
    """Bind the agent tab, never the owner's selected preview, across controller changes."""
    try:
        relay = task.engine.relay
        with task._state, relay.lock:
            if (
                task.phase != 'paused'
                or task._prior != 'active'
                # A same-tab inspection has no pending write. Sample the active
                # account at Pause, never lazily at Resume after it could change.
                or (task.lock.locked() and (returning or task._inspection_target != target))
                or target != task.engine.target
                or task._private_binding
                or task.pending
                or relay.private_phase
                or getattr(relay, 'private_residue', False) is True
                or relay.disconnected
                or relay.closed
                or relay.dialog_sessions
                or target not in relay.owned_pages
                or task.engine.aborted.is_set()
            ):
                return None
            origin = task._origins.get(target)
            if not origin:
                return None
            previous = task._pause_identity
            if returning and (not previous or previous[:2] != (target, origin)):
                return None
            nonce = previous[2] if returning else secrets.token_hex(16)
        binding = _observe(
            task.engine,
            target,
            origin,
            pause=[nonce, returning],
            allow_frames=allow_frames,
            exact=returning and previous[-1][0] == 'exact',
        )
        if binding:
            return (target, origin, nonce, binding)
    except Exception:
        return None


def _ticket(control, owner, revision):
    """A pending native notice never grants a page read or an input ticket."""
    return _binding(control, owner, revision, None)


def _binding(control, owner, revision, notice):
    """Caller holds the panel, state and relay locks."""
    panel = control.panel
    task = panel.task
    engine = task.engine
    relay = engine.relay
    if (
        owner != control.destination.owner
        or control is not panel.controller
        or control.released
        or control.expired
        or task.panel is not panel
        or not panel.live
        or panel.binding_lost
        or panel.status != 'waiting'
        or revision != panel.seq
        or task.lock.locked()
        or task.pending
        or task._private_binding
        or task.phase not in ('active', 'paused')
        or (task.phase == 'paused' and task._prior != 'active')
        or relay.closed
        or relay.disconnected
        or relay.dialog_sessions
        or engine.surface.status != notice
        or relay.private_phase
        or getattr(relay, 'private_residue', False) is True
        or task.router.decisions.pending
        or engine.aborted.is_set()
        or engine.target != panel.target
        or panel.target not in relay.owned_pages
        or relay.owned_pages - task._tabs
    ):
        return None
    target = panel.target
    if panel.selected:
        target = next((key for key, n in panel.slots.items() if n == panel.selected), None)
    if not target or target not in task._tabs or target not in relay.owned_pages:
        return None
    origin = task._origins.get(target)
    if not origin:
        return None
    return engine, target, origin, task._view_epoch, task.phase


def refresh_notice(control, owner):
    """A hidden live panel cannot ask for previews. Recheck just the writer's window."""
    panel = control.panel
    task = panel.task
    engine = task.engine
    relay = engine.relay
    surface = engine.surface
    notice = surface.status
    if notice not in ('native_dialog_pending', 'native_surface_unverified'):
        return
    if not task._viewer.acquire(blocking=False):
        return
    try:
        with panel.lock, task._state, relay.lock:
            if task.engine is not engine or engine.relay is not relay or not isinstance(relay.identity, dict):
                return
            revision = panel.seq
            binding = _binding(control, owner, revision, notice)
            if not binding:
                return
            target, held, identity = panel.target, surface.held, dict(relay.identity)

        # Do not take the writer's observer lock across CDP/AX. A delayed
        # sample must neither block Stop nor commit to a replacement task.
        observer = NativeSurface(relay)
        observer.held, observer.status = held, notice
        relay.check_device()
        if relay.identity != identity:
            return
        status = observer.check(target)
        relay.check_device()
        with panel.lock, task._state, relay.lock:
            if (
                task.engine is not engine
                or engine.relay is not relay
                or engine.surface is not surface
                or panel.target != target
                or relay.identity != identity
                or binding != _binding(control, owner, revision, notice)
                or not surface.lock.acquire(blocking=False)
            ):
                return
            try:
                if surface.status == notice and surface.held == held:
                    surface.status, surface.held = status, observer.held
                    control.offer = None
            finally:
                surface.lock.release()
    except (RuntimeError, OSError, ValueError, KeyError, TypeError):
        # Missing device evidence is not a successful dismissal.
        return
    finally:
        task._viewer.release()


def snapshot(control, owner, value):
    """One nonblocking reader. Recheck after CDP; never lock out Pause, Stop or a new controller."""
    panel = control.panel
    task = panel.task
    if owner != control.destination.owner:
        return 'not_authorized'
    if not isinstance(value, dict) or type(value.get('revision')) is not int:
        return 'stale'
    notice = value.get('notice') is True
    if set(value) != ({'revision', 'notice'} if notice else {'revision'}):
        return 'stale'
    revision = value['revision']
    if not task._viewer.acquire(blocking=False):
        return 'hidden'
    try:
        start = time.monotonic()
        with panel.lock, task._state, task.engine.relay.lock:
            ticket = _ticket(control, owner, revision)
            reading = control.reading
            if ticket and reading:
                control.offer = None
                issued = task.clock()
        if ticket is None:
            return 'hidden'
        engine, target, origin, _, _ = ticket
        try:
            if reading:
                from .reading import present

                result = present(control, ticket, revision, issued)
            else:
                result = read_layout(engine, target, origin)
        except _NativeBlock as blocked:
            # Even a fixed notice requires an unchanged, non-private viewer grant.
            result = blocked
        if not result:
            return 'hidden'
        with panel.lock, task._state, task.engine.relay.lock:
            if time.monotonic() - start > 1 or ticket != _ticket(control, owner, revision):
                return 'hidden'
            if isinstance(result, _NativeBlock):
                return result.reason if notice else 'hidden'
            if reading:
                result, offer = result
                if not control.reading or task.clock() >= offer.expires:
                    return 'hidden'
            body = json.dumps(dict(result, site=origin, revision=revision), separators=(',', ':'))
            if reading:
                control.offer = offer
            return body
    except Exception:
        return 'hidden'
    finally:
        task._viewer.release()
