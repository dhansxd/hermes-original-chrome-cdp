"""Task-scoped progress and local handoff; no keyboard, image, navigation or desktop bridge."""

import json
import math
import threading
from dataclasses import dataclass

from .harness import EngineError
from .continuity import MAX_WAIT


@dataclass(frozen=True)
class Owner:
    owner: str


class _Control:
    """Revocable session for a single panel. Never wraps a private input request."""

    def __init__(self, panel, issued):
        self.panel = panel
        self.destination = panel.destination
        self.issued = issued
        self.seen = panel.task.clock()
        self.released = False

    def receive(self, owner, action, value=None):
        panel = self.panel
        with panel.lock:
            if owner != self.destination.owner:
                return 'not_authorized'
            if self.released or panel.controller is not self or panel.status != 'waiting':
                return 'inactive'
            if action == 'cancel':
                self.released = True
                return 'closed'
            self.seen = panel.task.clock()
            return panel.receive(owner, action, value)


class Panel:
    def __init__(self, task, owner, ttl=MAX_WAIT):
        self.task = task
        self.destination = Owner(owner)
        self.deadline = task.clock() + min(ttl, MAX_WAIT)
        self.controller = None
        self.closed = False
        self.lock = threading.RLock()
        self.slots = {}
        self.selected = 0
        self.seq = 0
        self.target = task.engine.target
        with task._state:
            if not self.target or not owner or task.phase not in ('active', 'observing'):
                raise EngineError('controls_unavailable')
            if task.panel and not task.panel.closed and task.panel.deadline > task.clock():
                raise EngineError('controller_busy')
            self.observation = task.observation_end
            if self.observation is not None:
                self.deadline = min(self.observation, self.deadline)
            task.panel = self

    def bind(self, issued, now):
        # Only the signed owner may re-open the same notice. Never extend the task deadline.
        # Called from the shared launch registry; never queue behind a slow target recheck.
        if not self.lock.acquire(blocking=False):
            raise ValueError('unavailable')
        try:
            if self.status != 'waiting' or self.task.panel is not self:
                raise ValueError('unavailable')
            old = self.controller
            if old is not None:
                inactive = self.task.clock() - old.seen >= 15
                if (
                    issued <= old.issued
                    or now - issued > 5
                    or not (old.released or (inactive and self.task.phase == 'paused'))
                ):
                    raise ValueError('unavailable')
                self.seq += 1
            self.controller = _Control(self, issued)
            return self.controller
        finally:
            self.lock.release()

    @property
    def status(self):
        if (
            self.closed
            or self.task.phase == 'stopped'
            or self.task.clock() >= self.deadline
            or (self.observation is not None and self.task.observation_end != self.observation)
        ):
            return 'inactive'
        return 'waiting'

    def describe(self):
        return dict(panel=True, profile=self.task.identity.profile)

    def close(self):
        with self.lock, self.task._state:
            self.closed = True
            if self.task.panel is self:
                self.task.panel = None
        # Disconnection never releases a pause, activates a tab or replays an action.

    def view(self):
        task = self.task
        relay = task.engine.relay
        with self.lock, task._state, relay.lock:
            connected = (
                not relay.disconnected
                and not relay.closed
                and self.target == task.engine.target
                and self.target in relay.owned_pages
            )
            ids = set(relay.owned_pages) if connected else set()
            hidden = (
                not connected
                or relay.private_phase
                or bool(relay.dialog_sessions)
                or getattr(relay, 'private_residue', False) is True
            )
            ordinary = task._tabs or {self.target}
            phase = task.phase
            if not connected:
                attention = 'disconnected'
            elif relay.dialog_sessions:
                attention = 'dialog_pending'
            elif ids - ordinary:
                attention = 'child_pending'
            elif phase == 'observing':
                signal = task.observation_signal
                attention = (
                    signal
                    if signal in ('verification_pending', 'dialog_pending', 'not_ready')
                    else 'checking'
                )
            elif phase == 'paused':
                attention = 'paused'
            else:
                attention = 'idle'
            tabs = []
            for identifier in sorted(ids):
                slot = self.slots.setdefault(identifier, len(self.slots) + 1)
                tabs.append(
                    dict(
                        slot=slot,
                        current=identifier == self.target,
                        child=identifier not in ordinary,
                        view=slot == self.selected,
                    )
                )
            return dict(
                phase=phase,
                remaining=max(0, math.ceil(self.deadline - task.clock())),
                tabs=sorted(tabs, key=lambda t: t['slot']),
                selection_lost=bool(self.selected and not any(t['view'] for t in tabs)),
                private=hidden,
                connected=connected,
                attention=attention,
                revision=self.seq,
            )

    def receive(self, owner, action, value=None):
        with self.lock:
            if owner != self.destination.owner:
                return 'not_authorized'
            if action == 'cancel':
                self.close()
                return 'closed'
            if self.status != 'waiting' or self.task.panel is not self:
                return 'inactive'
            if action == 'status':
                return json.dumps(self.view())
            if (
                not isinstance(value, dict)
                or type(value.get('revision')) is not int
                or value['revision'] != self.seq
            ):
                return 'stale'
            self.seq += 1
            task = self.task
            if action == 'stop':
                task.stop()
                self.close()
                return 'stopped'
            if action == 'select':
                slot = value.get('slot')
                if type(slot) is not int or not any(item['slot'] == slot for item in self.view()['tabs']):
                    return 'unknown_tab'
                self.selected = slot
                return 'selected'
            if action == 'pause':
                with task._state:
                    if task.phase not in ('active', 'observing'):
                        return 'unavailable'
                    task._prior = task.phase
                    task.pause_epoch += 1
                    task.observation_signal = None
                    task._phase = 'paused'
                    request = task.pending
                if request:
                    request.receive(owner, 'cancel')
                return 'paused'
            if action != 'resume' or task.phase != 'paused':
                return 'unavailable'
            relay = task.engine.relay
            if (
                task.engine.target != self.target
                or relay.disconnected
                or relay.closed
                or relay.dialog_sessions
            ):
                return 'reconcile'
            try:
                relay.check_device()
                if task.popup():
                    return 'reconcile'
            except Exception:
                return 'reconcile'
            # The inventory query may have overlapped a dialog, child or disconnect.
            # Commit only while the task and relay still describe this same owner.
            with task._state, relay.lock:
                if (
                    task.phase != 'paused'
                    or self.status != 'waiting'
                    or task.panel is not self
                    or task.engine.relay is not relay
                    or task.engine.target != self.target
                    or relay.closed
                    or relay.disconnected
                    or relay.dialog_sessions
                    or self.target not in relay.owned_pages
                    or relay.owned_pages - (task._tabs or {self.target})
                    or task._prior not in ('active', 'observing')
                    or (task._prior == 'active' and (task.lock.locked() or relay.private_phase))
                ):
                    return 'reconcile'
                task.observation_signal = None
                task._phase, task._prior = task._prior, None
                return 'resumed'
