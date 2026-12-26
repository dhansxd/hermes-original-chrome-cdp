"""Owner reading controls. Only discrete document presentation changes in a live paused panel."""

import json
import re
import secrets
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass

from .native_surface import NativeSurface
from .panel import CONTROL_IDLE_SECONDS
from .preview import LABELS, _LAYOUT, _observe, _ticket, checkpoint, validated
from .surfaces import with_surfaces


# Display the same reduced layout as the monitor. The second pass must still
# describe this exact view after the asynchronous digest, before any change.
# No clicks, URLs, selectors, key events or text can be supplied by the client.
_READ = (
    with_surfaces(r"""async spec=>{
 const labels=__LABELS__.map(s=>s.toLowerCase());
 const now=()=>performance.timeOrigin+performance.now();
 const sample=()=>{
   const layout=__LAYOUT__;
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
   const choices=[], elements=[];
   const add=(op,label=0,n=null)=>{choices.push([op,label]);elements.push(n)};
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
   const mark=JSON.stringify([spec.salt,performance.timeOrigin,location.href,account,
        innerWidth,innerHeight,scrollX,scrollY,root.scrollHeight,layout,choices]);
   return {layout,choices,elements,mark};
 };
 const first=sample();
 if(!first)return null;
 const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(first.mark));
 const stamp=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');
 const current=sample();
 if(!current||first.mark!==current.mark||
    first.elements.some((el,i)=>el!==current.elements[i]))return null;
 if(!spec.apply)return [current.layout,current.choices,stamp];
 const i=spec.index;
 if(stamp!==spec.stamp||!current.choices[i]||now()>=spec.until)return null;
 const [verb]=current.choices[i];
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
    .replace('__LAYOUT__', _LAYOUT)
)


def _native_ready(relay, target):
    # A missing observer is not evidence that the chosen Chrome window is clear.
    if sys.platform != 'darwin' or relay.desktop is not None or not isinstance(relay.identity, dict):
        return False
    identity = dict(relay.identity)
    return not NativeSurface(relay).check(target) and relay.identity == identity and relay.desktop is None


def _current(control, revision):
    task = control.panel.task
    with task._state, task.engine.relay.lock:
        ticket = _ticket(control, control.destination.owner, revision)
        if ticket and task._pause_identity and task.phase == 'paused':
            return ticket
    return None


def available(control):
    """Only after an explicit pause; caller holds the panel lock."""
    panel = control.panel
    task = panel.task
    ticket = _current(control, panel.seq)
    return bool(
        ticket
        and _native_ready(task.engine.relay, ticket[1])
        and checkpoint(task, panel.target, returning=True) == task._pause_identity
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


class Reading:
    """Internal browser request. Only a validated list index comes from the owner's UI."""

    def __init__(self, control, ticket, revision, *, offer=None, index=None):
        self.control = control
        self.ticket = ticket
        self.revision = revision
        self.offer = offer
        self.salt = offer.salt if offer else secrets.token_hex(16)
        self.index = index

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
            if (
                not control.reading
                or _current(control, self.revision) != self.ticket
                or task.clock() >= self.offer.expires
            ):
                raise ValueError('stale')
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
            return data is True
        if not isinstance(data, list) or len(data) != 3:
            return None
        layout, choices, stamp = data
        frame = validated(layout)
        if (
            not frame
            or not isinstance(choices, list)
            or len(choices) > 14
            or not isinstance(stamp, str)
            or not re.fullmatch('[0-9a-f]{64}', stamp)
        ):
            return None
        for choice in choices:
            if not isinstance(choice, list) or len(choice) != 2 or type(choice[1]) is not int:
                return None
            verb, label = choice
            if not (
                (verb in ('up', 'down') and label == 0)
                or (verb in ('expand', 'collapse') and 0 < label < len(LABELS))
            ):
                return None
        return frame, choices, stamp, loader


def present(control, ticket, revision, start):
    engine, target, origin, _, _ = ticket
    if not _native_ready(engine.relay, target):
        return None
    reading = Reading(control, ticket, revision)
    result = _observe(engine, target, origin, reading=reading)
    if not result:
        return None
    frame, choices, stamp, loader = result
    serial = secrets.randbelow(2**48 - 1) + 1
    # A late status heartbeat can renew the session, never a previously offered action.
    expires = min(start + 1.85, control.seen + CONTROL_IDLE_SECONDS, control.panel.deadline)
    offer = Offer(ticket, loader, reading.salt, stamp, len(choices), serial, expires)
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
    with panel.lock:
        offer = control.offer
        if (
            not control.reading
            or not offer
            or panel.moving
            or not 0 <= value['index'] < offer.size
            or value['serial'] != offer.serial
            or task.clock() >= offer.expires
            or _current(control, value['revision']) != offer.ticket
            or not task._viewer.acquire(blocking=False)
        ):
            return 'stale'
        panel.moving = True
        control.offer = None
        panel.seq += 1
        op = Reading(control, offer.ticket, panel.seq, offer=offer, index=value['index'])
    try:
        engine, target, origin, _, _ = offer.ticket
        if checkpoint(task, panel.target, returning=True) != task._pause_identity:
            return 'reconcile'
        result = _observe(engine, target, origin, reading=op)
        with panel.lock:
            if not result or _current(control, op.revision) != offer.ticket:
                return 'reconcile'
            panel.change_slot = panel.slots.setdefault(target, len(panel.slots) + 1)
            return 'view_changed'
    except Exception:
        return 'reconcile'
    finally:
        with panel.lock:
            panel.moving = False
            task._viewer.release()
