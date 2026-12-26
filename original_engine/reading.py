"""Owner reading and same-site navigation on a live paused panel."""

import json
import re
import secrets
import sys
import time
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field

from .native_surface import NativeSurface
from .panel import CONTROL_IDLE_SECONDS
from .preview import LABELS, _LAYOUT_FUNCTION, _clear_native, _observe, _ticket, checkpoint, validated
from .surfaces import with_surfaces


# Only a fixed, non-sensitive vocabulary can label a link in the private panel.
LINKS = tuple(
    LABELS.index(name)
    for name in (
        'Beranda',
        'Home',
        'Bantuan',
        'Help',
        'Overview',
        'Ringkasan',
        'Laporan',
        'Reports',
        'Riwayat',
        'History',
        'Detail',
        'Domains',
        'About',
        'Tentang',
        'More information',
    )
)

# Display the same reduced layout as the monitor. The second pass must still
# describe this exact view after the asynchronous digest, before any change.
# No coordinates, URLs, selectors, key events or text can be supplied by the client.
_READ = (
    with_surfaces(r"""async spec=>{
 const labels=__LABELS__.map(s=>s.toLowerCase());
 const now=()=>performance.timeOrigin+performance.now();
 const sample=()=>{
   const positions=new Map(), layout=__LAYOUT_FUNCTION__(positions);
   if(!layout||document.querySelector('form,input,textarea,select,[contenteditable],[role=textbox]'))
       return null;
   const layers=__SURFACES__(document);
   const accounts=layers.accounts();
   if(accounts.length>1||accounts.some(n=>!layers.visible(n)))return null;
   const account=accounts.length?accounts[0].innerText.trim():'';
   if(accounts.length&&(!account||account.length>256))return null;
   const root=document.scrollingElement;
   if(!root)return null;
   const range=root.scrollHeight-innerHeight;
   const choices=[], elements=[], urls=[];
   const add=(op,label=0,n=null)=>{
     choices.push([op,label]);elements.push(n);urls.push(op==='follow'?n.href:null);
   };
   if(scrollY>1)add('up');
   if(scrollY<range-1)add('down');
   const seen=new Set(), entries=[], duplicates=new Set();
   for(const n of document.querySelectorAll('details>summary')){
     const section=n.parentElement;
     if(n!==section.querySelector(':scope>summary')||section.hasAttribute('name')||
        n.childNodes.length!==1||n.firstChild.nodeType!==3||!layers.visible(n)||
        layers.inside(n,'[aria-disabled=true],[aria-hidden=true],:disabled,[inert]'))continue;
     const text=n.firstChild.nodeValue.trim();
     if(text.length>32||n.innerText.trim()!==text)continue;
     const label=labels.indexOf(text.toLowerCase());
     if(label<=0)continue;
     const b=n.getBoundingClientRect();
     if(b.width<4||b.height<4||b.left<0||b.right>innerWidth||b.top<0||b.bottom>innerHeight||
        layers.center(n)!==n)continue;
     if(seen.has(label))duplicates.add(label);
     seen.add(label);
     entries.push([section.open?'collapse':'expand',label,n]);
     if(entries.length>12)return null;
   }
   for(const entry of entries)if(!duplicates.has(entry[1]))add(...entry);
   // A visible link, not a generic click. Never authorize the destination by label alone.
   const seenLinks=new Map();
   if(!document.querySelector('base[target]'))for(const n of document.querySelectorAll('a[href]')){
     if(n.childNodes.length!==1||n.firstChild.nodeType!==3||!layers.visible(n))continue;
     const text=n.firstChild.nodeValue.trim(), label=labels.indexOf(text.toLowerCase());
     if(!__LINKS__.includes(label)||n.innerText.trim()!==text)continue;
     if(seenLinks.has(label)){seenLinks.set(label,null);continue;}
     seenLinks.set(label,null);
     if(n.origin!==location.origin||n.protocol!=='https:'||n.username||n.password||
        n.href===location.href||n.href.includes('?')||n.href.includes('#')||
        (n.target&&n.target!=='_self')||n.matches('[download],[ping],[attributionsrc],[onclick],[role],[aria-label],[aria-labelledby]')||
        layers.inside(n,'[aria-disabled=true],:disabled,[inert],button,[role=button],summary'))continue;
     const b=n.getBoundingClientRect();
     if(b.width<4||b.height<4||b.left<0||b.right>innerWidth||b.top<0||b.bottom>innerHeight||
        layers.center(n)!==n)continue;
     seenLinks.set(label,n);
   }
   for(const [label,n] of seenLinks)if(n && choices.length<14)add('follow',label,n);
   // Never infer a location by matching text. Bind the exact offered element
   // to its reduced box and cover that relationship with the existing stamp.
   const anchors=elements.map(n=>positions.get(n)??null);
   const mark=JSON.stringify([spec.salt,performance.timeOrigin,location.href,account,
        innerWidth,innerHeight,scrollX,scrollY,root.scrollHeight,layout,choices,urls,anchors]);
   return {layout,choices,elements,mark,urls,account,anchors};
 };
 const first=sample();
 if(!first)return false;
 const digest=async value=>{
    const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value));
    return Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('');
 };
 const receipt=url=>digest(JSON.stringify([spec.salt,url,first.account]));
 // A scroll or disclosure stays in the same loader. Its receipt binds the
 // account and origin, not scroll position, layout or history.replaceState.
 const stamp=await (spec.proof?receipt(spec.view?location.origin:location.href):digest(first.mark));
 let targets=null;
 if(!spec.apply&&!spec.proof){
   const view=first.urls.includes(null)?{view:await receipt(location.origin)}:null;
   targets=await Promise.all(first.urls.map(url=>url?receipt(url):view));
 }
 const current=sample();
 if(!current||first.mark!==current.mark||
    first.elements.some((el,i)=>el!==current.elements[i]))return false;
 if(spec.proof)return stamp;
 if(!spec.apply)return [current.layout,current.choices,stamp,targets,current.anchors];
 const i=spec.index;
 if(stamp!==spec.stamp||!current.choices[i]||now()>=spec.until)return false;
 const [verb]=current.choices[i];
 if(verb==='follow'){
   current.elements[i].click();
   return true;
 }
 if(verb==='up'||verb==='down'){
   const before=scrollY;
   scrollBy({top:(verb==='up'?-1:1)*Math.floor(innerHeight*.8),behavior:'instant'});
   return verb==='up'?scrollY<before:scrollY>before;
 }
 const section=current.elements[i].parentElement, expand=verb==='expand';
 section.open=expand;
 return section.isConnected&&section.open===expand;
}""")
    .replace('__LABELS__', json.dumps(LABELS))
    .replace('__LINKS__', json.dumps(LINKS))
    .replace('__LAYOUT_FUNCTION__', _LAYOUT_FUNCTION)
)


def _native_ready(relay, target, *, report=False):
    # A missing observer is not evidence that the chosen Chrome window is clear.
    if sys.platform != 'darwin' or relay.desktop is not None or not isinstance(relay.identity, dict):
        return False
    identity = dict(relay.identity)
    return (
        _clear_native(NativeSurface(relay), target, report)
        and relay.identity == identity
        and relay.desktop is None
    )


def _current(control, revision):
    task = control.panel.task
    with control.panel.lock, task._state, task.engine.relay.lock:
        ticket = _ticket(control, control.destination.owner, revision)
        if ticket and task._pause_identity and task.phase == 'paused':
            return ticket
    return None


@dataclass(eq=False)
class Visit:
    """Owner navigation or same-document view. No account text or page paths."""

    origin: str
    salt: str = field(repr=False)
    receipt: str = field(repr=False)
    loader: str | None = field(default=None, repr=False)
    view: bool = False

    def dispatch(self, loader):
        return nullcontext()

    def expression(self):
        return '(' + _READ + ')(' + json.dumps(dict(salt=self.salt, proof=True, view=self.view)) + ')'

    def result(self, data, loader):
        return loader if isinstance(data, str) and secrets.compare_digest(data, self.receipt) else None


@dataclass
class Handoff:
    # Tied to the pause, not the launch ticket. Closing a panel cannot release a pending visit.
    owner: str
    visits: dict = field(default_factory=dict)
    views: dict = field(default_factory=dict, repr=False)
    moving: bool = False

    def proof(self, tab):
        # A deliberate navigation supersedes this tab's prior view. If a
        # press is declined before dispatch the earlier view is still binding.
        return self.visits.get(tab) or self.views.get(tab)

    def required(self, owned):
        # A closed, view-only secondary tab has no remaining writer. Selection
        # loss still needs an explicit new selection. Never drop a navigation.
        return {tab: self.views[tab] for tab in self.views.keys() & owned} | self.visits

    def summary(self, target, previous):
        """After ready() only. No URLs, slots, controls, identifiers or interaction history."""
        changes = dict(previous or {})
        for tab in self.views.keys() | self.visits.keys():
            key = 'agent_tab' if tab == target else 'other_tabs'
            if tab in self.visits:
                changes[key] = 'navigation_verified'
            else:
                changes.setdefault(key, 'view_requested')
        return changes or None


def _arrived(task, target, visit):
    relay = task.engine.relay
    with task._state, relay.lock:
        if (
            task.phase != 'paused'
            or not task._handoff
            or task._handoff.proof(target) is not visit
            or task._private_binding
            or task.pending
            or task.lock.locked()
            or relay.closed
            or relay.disconnected
            or relay.dialog_sessions
            or relay.private_phase
            or getattr(relay, 'private_residue', False) is True
            or target not in task._tabs
            or target not in relay.owned_pages
            or task._origins.get(target) != visit.origin
        ):
            return None
    if not _native_ready(relay, target):
        return None
    loader = _observe(task.engine, target, visit.origin, reading=visit)
    with task._state:
        if not loader or not task._handoff or task._handoff.proof(target) is not visit:
            return None
        if visit.loader is None:
            visit.loader = loader
        return loader if visit.loader == loader else None


def ready(task, target):
    """Recheck every touched tab, not just the selected one or the agent's tab."""
    relay = task.engine.relay
    with task._state, relay.lock:
        handoff = task._handoff
        previous = task._pause_identity
        visits = handoff.required(relay.owned_pages) if handoff else {}
    if not previous:
        return False
    arrived = {}
    for tab, visit in visits.items():
        arrived[tab] = _arrived(task, tab, visit)
        if not arrived[tab]:
            return False
    current = checkpoint(task, target, returning=True)
    with task._state, task.engine.relay.lock:
        if (
            not current
            or task._pause_identity != previous
            or task._handoff is not handoff
            or task.engine.relay is not relay
            or (handoff and visits != handoff.required(relay.owned_pages))
            or not visits.keys() <= relay.owned_pages
        ):
            return False
    if current == previous:
        return True
    # Only a verified owner navigation can replace an anonymous document. Never
    # accept a lost/changed account marker or apply a sibling tab's receipt.
    return (
        target in arrived
        and not visits[target].view
        and current[:3] == previous[:3]
        and previous[-1][0] == 'same_document'
        and current[-1] == ('same_document', arrived[target])
    )


def available(control):
    """Only after an explicit pause; caller holds the panel lock."""
    panel = control.panel
    task = panel.task
    ticket = _current(control, panel.seq)
    return bool(
        ticket
        and _native_ready(task.engine.relay, ticket[1])
        and ready(task, panel.target)
        and _current(control, panel.seq) == ticket
    )


@dataclass(frozen=True)
class Offer:
    ticket: tuple
    loader: str
    salt: str
    stamp: str
    size: int
    serial: int
    expires: float
    receipts: tuple = field(repr=False)


class Reading:
    """Internal browser request. Only a validated list index comes from the owner's UI."""

    def __init__(self, control, ticket, revision, *, offer=None, index=None):
        self.control = control
        self.ticket = ticket
        self.revision = revision
        self.offer = offer
        self.salt = offer.salt if offer else secrets.token_hex(16)
        self.index = index
        self.visit = None
        self.previous = None

    @contextmanager
    def dispatch(self, loader):
        if self.offer is None:
            yield
            return
        control = self.control
        panel = control.panel
        task = panel.task
        if (
            loader != self.offer.loader
            or task.popup()
            or not _native_ready(task.engine.relay, self.ticket[1])
        ):
            raise ValueError('scope_changed')
        # Serialize final admission with Stop, release and handback. Never hold
        # the relay event lock during the bounded browser round trip.
        with panel.lock, task._state:
            # The window probe can outlive the profile checked at attachment.
            # Reject before reserving a visit or sending any owner's action.
            task.engine.relay.check_device()
            if (
                not control.reading
                or _current(control, self.revision) != self.ticket
                or task.clock() >= self.offer.expires
            ):
                raise ValueError('stale')
            if not task._handoff or task._handoff.owner != control.destination.owner:
                raise ValueError('stale')
            tab = self.ticket[1]
            receipt = self.offer.receipts[self.index]
            if isinstance(receipt, str):
                # Reserve before the browser call: navigation can destroy the execution
                # context before its reply. Never retry the press on a lost response.
                self.previous = task._handoff.visits.get(tab)
                self.visit = Visit(self.ticket[2], self.salt, receipt)
                task._handoff.visits[tab] = self.visit
            else:
                # Reserve before a potentially lost reply, without overwriting
                # the original proof on a later request or claiming success.
                task._handoff.views.setdefault(
                    tab, Visit(self.ticket[2], self.salt, receipt['view'], loader, view=True)
                )
            yield

    def expression(self):
        payload = dict(salt=self.salt)
        if self.offer:
            left = self.offer.expires - self.control.panel.task.clock()
            payload.update(
                apply=True,
                stamp=self.offer.stamp,
                index=self.index,
                until=int((time.time() + min(left, 0.30)) * 1000),
            )
        return '(' + _READ + ')(' + json.dumps(payload) + ')'

    def result(self, data, loader):
        if self.offer:
            if self.visit and data is False:
                # The fixed program explicitly declined before calling click().
                task = self.control.panel.task
                tab = self.ticket[1]
                with task._state:
                    if task._handoff and task._handoff.visits.get(tab) is self.visit:
                        if self.previous:
                            task._handoff.visits[tab] = self.previous
                        else:
                            del task._handoff.visits[tab]
                self.visit = None
            return data is True
        if not isinstance(data, list) or len(data) not in (3, 4, 5):
            return None
        layout, choices, stamp = data[:3]
        frame = validated(layout)
        if (
            not frame
            or not isinstance(choices, list)
            or len(choices) > 14
            or not isinstance(stamp, str)
            or not re.fullmatch('[0-9a-f]{64}', stamp)
        ):
            return None
        receipts = data[3] if len(data) >= 4 else [None] * len(choices)
        if not isinstance(receipts, list) or len(receipts) != len(choices):
            return None
        for choice, receipt in zip(choices, receipts):
            if not isinstance(choice, list) or len(choice) != 2 or type(choice[1]) is not int:
                return None
            verb, label = choice
            if verb == 'follow':
                if (
                    label not in LINKS
                    or not isinstance(receipt, str)
                    or not re.fullmatch('[0-9a-f]{64}', receipt)
                ):
                    return None
                continue
            if not (
                isinstance(receipt, dict)
                and set(receipt) == {'view'}
                and isinstance(receipt['view'], str)
                and re.fullmatch('[0-9a-f]{64}', receipt['view'])
            ):
                return None
            if not (
                (verb in ('up', 'down') and label == 0)
                or (verb in ('expand', 'collapse') and 0 < label < len(LABELS))
            ):
                return None
        if len(data) == 5:
            anchors, boxes = data[4], frame['boxes']
            if not isinstance(anchors, list) or len(anchors) != len(choices):
                return None
            used = set()
            for pos, (verb, label) in zip(anchors, choices):
                if pos is None:
                    continue
                if type(pos) is not int or not 0 <= pos < len(boxes) or pos in used:
                    return None
                role, *_, name, state = boxes[pos]
                if not label or label != name or state == 1 or role != (4 if verb == 'follow' else 6):
                    return None
                used.add(pos)
            if used:
                frame['anchors'] = anchors
        return frame, choices, stamp, loader, tuple(receipts)


def present(control, ticket, revision, start):
    engine, target, origin, _, _ = ticket
    if not _native_ready(engine.relay, target, report=True):
        return None
    task = control.panel.task
    with task._state:
        visit = task._handoff and task._handoff.proof(target)
    if visit and not _arrived(task, target, visit):
        return None
    reading = Reading(control, ticket, revision)
    result = _observe(engine, target, origin, reading=reading, report=True)
    if not result:
        return None
    frame, choices, stamp, loader, receipts = result
    serial = secrets.randbelow(2**48 - 1) + 1
    # A late status heartbeat can renew the session, never a previously offered action.
    expires = min(start + 1.85, control.seen + CONTROL_IDLE_SECONDS, control.panel.deadline)
    offer = Offer(ticket, loader, reading.salt, stamp, len(choices), serial, expires, receipts)
    return dict(frame, choices=choices, serial=serial), offer


def step(control, owner, value):
    panel = control.panel
    task = panel.task
    if owner != control.destination.owner:
        return 'not_authorized'
    if (
        not isinstance(value, dict)
        or set(value) != {'revision', 'serial', 'index'}
        or any(type(v) is not int for v in value.values())
    ):
        return 'stale'
    with panel.lock, task._state:
        offer = control.offer
        handoff = task._handoff
        if (
            not control.reading
            or not offer
            or not handoff
            or handoff.moving
            or not 0 <= value['index'] < offer.size
            or value['serial'] != offer.serial
            or task.clock() >= offer.expires
            or _current(control, value['revision']) != offer.ticket
            or not task._viewer.acquire(blocking=False)
        ):
            return 'stale'
        handoff.moving = True
        control.offer = None
        panel.seq += 1
        op = Reading(control, offer.ticket, panel.seq, offer=offer, index=value['index'])
    try:
        engine, target, origin, _, _ = offer.ticket
        if not ready(task, panel.target):
            return 'reconcile'
        try:
            result = _observe(engine, target, origin, reading=op)
        except Exception:
            if not op.visit:
                raise
        if op.visit:
            # Inspect only. A navigation can commit before Runtime.evaluate returns.
            until = time.monotonic() + 1.25
            result = None
            while time.monotonic() < until and _current(control, op.revision) == offer.ticket:
                try:
                    result = _arrived(task, target, op.visit)
                except Exception:
                    result = None
                if result:
                    break
                time.sleep(0.08)
        with panel.lock:
            if not result or _current(control, op.revision) != offer.ticket:
                return 'reconcile'
            panel.change_slot = panel.slots.setdefault(target, len(panel.slots) + 1)
            panel.followed = op.visit is not None
            return 'view_changed'
    except Exception:
        return 'reconcile'
    finally:
        with panel.lock, task._state:
            handoff.moving = False
            task._viewer.release()
