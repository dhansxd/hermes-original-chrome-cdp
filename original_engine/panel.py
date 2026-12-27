"""Owner-only progress, protected layout and explicit, revocable handoff."""

import json
import math
import threading
from dataclasses import dataclass

from .harness import EngineError
from .continuity import MAX_WAIT

CONTROL_IDLE_SECONDS = 15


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
        self.reading = False
        self.offer = None

    @property
    def expired(self):
        return self.panel.task.clock() - self.seen >= CONTROL_IDLE_SECONDS

    def receive(self, owner, action, value=None):
        panel = self.panel
        if action in ('status', 'resync'):
            if owner != self.destination.owner:
                return 'not_authorized'
            if panel.live and value is None:
                from .preview import refresh_notice

                refresh_notice(self, owner)
            return panel._poll(self, action, value)
        if action == 'preview' and panel.live:
            from .preview import snapshot

            return snapshot(self, owner, value)
        if action == 'read_step' and panel.live:
            from .reading import step

            return step(self, owner, value)
        with panel.lock:
            if owner != self.destination.owner:
                return 'not_authorized'
            if not panel._current(self):
                return 'inactive'
            if action == 'cancel':
                self.released = True
                self.reading = False
                self.offer = None
                return 'closed'
            started = panel.task.clock()
            result = panel.receive(owner, action, value, controller=self)
            # Pause can be committed before its checkpoint finishes. Keep the
            # pause, but never renew a controller that expired during the check.
            if result in ('paused', 'resumed', 'selected', 'taken') and panel._current(self):
                self.seen = started
        # Stop is final before releasing the panel lock. Do not take the
        # provider lock or wait for Chrome cleanup while holding that lock.
        if result == 'stopped' and panel.task.on_owner_stop is not None:
            panel.task.on_owner_stop(panel.task)
        return result


class Panel:
    def __init__(self, task, owner, ttl=MAX_WAIT, *, revoke=None):
        self.task = task
        self.destination = Owner(owner)
        self.deadline = task.clock() + min(ttl, MAX_WAIT)
        self.controller = None
        self.closed = False
        self.live = revoke is not None
        self.revoke = revoke
        self.announced = False
        self._waiter = None
        self.change_slot = 0
        self.followed = False
        self.lock = threading.RLock()
        self.slots = {}
        self.selected = 0
        self.seq = 0
        self.binding_lost = False
        self._probe = None
        self.target = task.engine.target
        with task._state:
            if (
                not self.target
                or not owner
                or task.phase not in (('active', 'paused') if self.live else ('active', 'observing'))
            ):
                raise EngineError('controls_unavailable')
            if self.live and (self.target not in task._tabs or task.lock.locked() or task._private_binding):
                raise EngineError('controls_unavailable')
            if task._handoff and (not self.live or task._handoff.owner != owner):
                raise EngineError('controls_unavailable')
            if task.panel and not task.panel.closed and task.panel.deadline > task.clock():
                raise EngineError('controller_busy')
            self.observation = task.observation_end
            if self.observation is not None:
                self.deadline = min(self.observation, self.deadline)
            task.panel = self

    @property
    def moving(self):
        # The exclusive input reservation outlives a particular viewer. A
        # read-only preview is revocable by revision and must not block Resume.
        with self.task._state:
            return bool(self.task._handoff and self.task._handoff.moving)

    @property
    def handoff(self):
        """Keep the panel's read-only handoff indicator across controller renewals."""
        with self.task._state:
            return self.task.panel is self and self.task._handoff is not None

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
                if issued <= old.issued or now - issued > 5 or not (old.released or old.expired):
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

    def monitor(self, owner):
        """A second monitor call joins a deliberate pause, never the browser writer."""
        task = self.task
        with self.lock, task._state:
            if (
                not self.live
                or not self.announced
                or self.destination.owner != owner
                or self.status != 'waiting'
                or task.panel is not self
                or self._waiter is not None
            ):
                raise EngineError('controller_busy')
            if task.phase != 'paused' or task._prior != 'active':
                if task.phase == 'active' and task._handback:
                    return self._returned()
                return {'success': True, 'executor': 'independent', 'status': 'monitor_active'}
            limit = task.engine.dialog_wait
            if type(limit) is not int or not 1 <= limit <= MAX_WAIT:
                raise EngineError('invalid_wait_limit')
            epoch = task.pause_epoch
            until = min(self.deadline, task.clock() + limit)
            self._waiter = event = threading.Event()
        # No task, channel, provider, panel or CDP lock across the wait. The
        # signed owner can re-claim the same notice without waking the agent.
        try:
            signalled = event.wait(max(0, until - task.clock()))
            with self.lock, task._state:
                if not signalled or task.clock() >= until:
                    raise EngineError('monitor_wait_expired')
                if (
                    self.status != 'waiting'
                    or task.panel is not self
                    or task.phase != 'active'
                    or task.pause_epoch != epoch
                    or task.engine.target != self.target
                ):
                    raise EngineError('control_not_returned')
                return self._returned()
        finally:
            with self.lock:
                self._waiter = None

    def _returned(self):
        reply = {
            'success': True,
            'executor': 'independent',
            'status': 'control_returned',
            'next_action': 'inspect',
            'guidance': (
                'The owner has returned control. Do not replay any previous action. '
                'Call original_chrome now with action=inspect only. Read the current agent tab before switching. '
                'Omit target. Include session only for an existing named session.'
            ),
        }
        if self.task._handback:
            reply['handback'] = dict(self.task._handback)
        return reply

    def describe(self):
        details = {
            'panel': True,
            'profile': self.task.identity.profile,
            'remaining_ms': max(0, int(1000 * (self.deadline - self.task.clock()))),
        }
        if self.live:
            from .preview import LABELS

            details.update(live=True, labels=LABELS)
        return details

    def follow(self, previous, current, *, navigated):
        # Only a completed, explicit task operation can move the agent marker.
        # The owner's display selection never writes to engine.target.
        with self.lock, self.task._state:
            if (
                self.task.panel is self
                and self.target == previous
                and current == self.task.engine.target
                and current in self.task._tabs
                and self.task.phase == 'active'
            ):
                if self.target != current or navigated:
                    self.seq += 1
                self.target = current

    def close(self):
        with self.lock, self.task._state:
            self.closed = True
            if self._waiter is not None:
                self._waiter.set()
            if self.controller:
                self.controller.reading = False
                self.controller.offer = None
            revoke, self.revoke = self.revoke, None
            if self.task.panel is self:
                self.task.panel = None
        if revoke:
            revoke(self)
        # Disconnection never releases a pause, activates a tab or replays an action.

    def _poll(self, controller, action, value):
        with self.lock:
            if controller is None or not self._current(controller):
                return 'inactive'
            if action == 'resync':
                # Retire the previous UI revision before checking Chrome.
                # A reconnect is not a heartbeat and never releases Pause.
                if not self.live or value is not None:
                    return 'unavailable'
                self.seq += 1
                controller.offer = None
            started = self.task.clock()
            probe = self._probe = object()
            relay = self.task.engine.relay

        # Filesystem I/O must not hold up Stop, revocation or a newer poll.
        lost = self._lost(relay)
        with self.lock:
            if not self._current(controller):
                return 'inactive'
            # A newer check owns connection state, revision and heartbeat.
            latest = probe is self._probe and relay is self.task.engine.relay
            body = json.dumps(self._checked_view(relay, lost) if latest else self._view(relay, verified=False))
            if not self._current(controller):
                return 'inactive'
            if latest and action == 'status':
                controller.seen = max(controller.seen, started)
            return body

    @staticmethod
    def _lost(relay):
        # The socket and owned target IDs can outlive their admitted profile.
        try:
            relay.check_device()
            return False
        except (RuntimeError, OSError, ValueError, KeyError, TypeError):
            return True

    def view(self):
        with self.lock:
            self._probe = None
            relay = self.task.engine.relay
            return self._checked_view(relay, self._lost(relay))

    def _checked_view(self, relay, lost):
        if lost != self.binding_lost:
            self.binding_lost = lost
            self.seq += 1
            if self.controller:
                self.controller.offer = None
        return self._view(relay)

    def _view(self, relay, *, verified=True):
        task = self.task
        with task._state, relay.lock:
            connected = (
                verified
                and not self.binding_lost
                and relay is task.engine.relay
                and not relay.disconnected
                and not relay.closed
                and self.target == task.engine.target
                and self.target in relay.owned_pages
            )
            ids = set(relay.owned_pages) if connected else set()
            native = task.engine.surface.status
            hidden = (
                not connected
                or relay.private_phase
                or bool(relay.dialog_sessions)
                or bool(native)
                or bool(task._private_binding)
                or getattr(relay, 'private_residue', False) is True
            )
            ordinary = task._tabs or {self.target}
            phase = task.phase
            if not connected:
                attention = 'disconnected'
            elif self.live and native in ('native_dialog_pending', 'native_surface_unverified'):
                attention = native
            elif relay.dialog_sessions or native:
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
            elif phase == 'unconfirmed':
                attention = 'unconfirmed'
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
                        view=slot == self.selected
                        or (self.live and not self.selected and identifier == self.target),
                    )
                )
            takeover = bool(
                self.controller
                and self.controller.reading
                and not self.controller.released
                and not self.controller.expired
                and phase == 'paused'
            )
            return dict(
                phase=phase,
                takeover=takeover,
                may_take=bool(
                    self.live
                    and phase == 'paused'
                    and not takeover
                    and task._prior == 'active'
                    and task._pause_identity
                    and not task.lock.locked()
                    and not hidden
                    and not ids - ordinary
                    and any(t['view'] for t in tabs)
                ),
                changed=connected and bool(self.change_slot),
                change_slot=self.change_slot if connected else 0,
                followed=connected and self.followed,
                remaining=max(0, math.ceil(self.deadline - task.clock())),
                tabs=sorted(tabs, key=lambda t: t['slot']),
                selection_lost=bool(self.selected and not any(t['view'] for t in tabs)),
                private=hidden,
                connected=connected,
                attention=attention,
                revision=self.seq,
            )

    def _current(self, controller):
        """Caller holds the panel lock. Browser checks may outlast either deadline."""
        if self.status != 'waiting' or self.task.panel is not self:
            return False
        return controller is None or (
            controller is self.controller and not controller.released and not controller.expired
        )

    def receive(self, owner, action, value=None, *, controller=None):
        with self.lock:
            if owner != self.destination.owner:
                return 'not_authorized'
            if action == 'cancel':
                self.close()
                return 'closed'
            if not self._current(controller):
                return 'inactive'
            if action == 'status':
                body = json.dumps(self.view())
                return body if self._current(controller) else 'inactive'
            if (
                not isinstance(value, dict)
                or type(value.get('revision')) is not int
                or value['revision'] != self.seq
            ):
                return 'stale'
            if self.moving and action != 'stop':
                return 'unavailable'
            if action == 'takeover' and (
                not self.live
                or controller is None
                or controller is not self.controller
                or controller.reading
                or set(value) != {'revision'}
            ):
                return 'unavailable'
            self.seq += 1
            if self.controller:
                self.controller.offer = None
            task = self.task
            if action == 'stop':
                task.stop()
                self.close()
                return 'stopped'
            if self.binding_lost and action in ('resume', 'takeover', 'select'):
                return 'reconcile'
            if action == 'select':
                slot = value.get('slot')
                if type(slot) is not int:
                    return 'unknown_tab'
                tabs = self.view()['tabs']
                if not self._current(controller):
                    return 'inactive'
                if not any(item['slot'] == slot for item in tabs):
                    return 'unknown_tab'
                self.selected = slot
                return 'selected'
            if action == 'takeover':
                from .reading import Handoff, available

                try:
                    if not available(controller):
                        return 'reconcile'
                except Exception:
                    return 'reconcile'
                with task._state:
                    if (
                        task.panel is not self
                        or task.phase != 'paused'
                        or self.status != 'waiting'
                        or controller.expired
                    ):
                        return 'inactive'
                    if not task._handoff:
                        task._handoff = Handoff(owner)
                    controller.reading = True
                return 'taken'
            if action == 'pause':
                with task._state:
                    if task.phase not in ('active', 'observing'):
                        return 'unavailable'
                    self.change_slot = 0
                    self.followed = False
                    task._prior = task.phase
                    task._pause_identity = None
                    task.pause_epoch += 1
                    task.observation_signal = None
                    task._phase = 'paused'
                    request = task.pending
                cancelled = request is not None and request.receive(owner, 'cancel') == 'cancelled'
                if self.live and task._prior == 'active':
                    from .preview import checkpoint

                    if request is None:
                        identity = checkpoint(task, self.target, allow_frames=True)
                    else:
                        # Only a Pause that won before delivery can use the form's
                        # original binding. Never sample a new page during teardown.
                        identity = request._pause_identity if cancelled else None
                    with task._state:
                        if task._phase == 'paused' and task.panel is self:
                            task._pause_identity = identity
                return 'paused'
            if action != 'resume' or task.phase != 'paused':
                return 'unavailable'
            relay = task.engine.relay
            if (
                # wait_for owns the writer until observation ends, including while paused.
                # Resume only that observation; never release its lock or grant manual input.
                (self.live and task.lock.locked() and task._prior != 'observing')
                or task.engine.target != self.target
                or relay.disconnected
                or relay.closed
                or relay.dialog_sessions
            ):
                return 'reconcile'
            try:
                relay.check_device()
                handoff = task._handoff
                if handoff:
                    from .reading import _native_ready, ready

                    if (
                        handoff.owner != owner
                        or controller is None
                        or controller is not self.controller
                        or self.view()['selection_lost']
                        or self.binding_lost
                        or not _native_ready(relay, self.target)
                        or not ready(task, self.target)
                    ):
                        return 'reconcile'
                if task.popup() or task.engine.surface.check(self.target):
                    return 'reconcile'
                if self.live and task._prior == 'active' and not handoff:
                    from .preview import checkpoint

                    identity = checkpoint(task, self.target, returning=True, allow_frames=True)
                    if not identity or identity != task._pause_identity:
                        return 'reconcile'
                # A native surface check or checkpoint can overlap a profile change.
                relay.check_device()
            except Exception:
                return 'reconcile'
            # The inventory query may have overlapped a dialog, child or disconnect.
            # Commit only while the task and relay still describe this same owner.
            with task._state, relay.lock:
                # Revalidation can be slower than the panel lease. Never hand back
                # a writer on the strength of a request from a vanished operator.
                if controller is not None and (
                    controller is not self.controller or controller.released or controller.expired
                ):
                    return 'inactive'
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
                    or task._handoff is not handoff
                    or (handoff and handoff.moving)
                    or (handoff and not handoff.visits.keys() <= (relay.owned_pages & task._tabs))
                    or (
                        handoff
                        and self.selected
                        and not any(
                            self.slots.get(key) == self.selected for key in relay.owned_pages & task._tabs
                        )
                    )
                    or relay.owned_pages - (task._tabs or {self.target})
                    or task._prior not in ('active', 'unconfirmed', 'observing')
                    or (
                        self.live and task._prior == 'observing'
                        and (task.observation_end is None or task.clock() >= task.observation_end)
                    )
                    or (task._prior != 'observing' and (task.lock.locked() or relay.private_phase))
                ):
                    return 'reconcile'
                if self.controller:
                    self.controller.reading = False
                if handoff:
                    task._handback = handoff.summary(self.target, task._handback)
                task._handoff = None
                task.observation_signal = None
                task._pause_identity = None
                task._phase, task._prior = task._prior, None
                if self._waiter is not None:
                    self._waiter.set()
                return 'resumed'
