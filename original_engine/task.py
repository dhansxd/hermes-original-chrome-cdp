"""Execution boundary shared by standalone and the plugin's tool adapter."""

import os
import stat
import time
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock, RLock

from .harness import BrowserUse, DispatchRefused, EngineError, SelectionRejected
from .router import Router, Intent


def _public_read(request):
    return (request.effect == 'read' and request.action in ('read_controls', 'read_page')
            and not (request.cli or request.recipe or request.account or request.object or request.parameters))


@dataclass(frozen=True)
class Identity:
    workspace: Path
    conversation: str
    task: str
    device: str
    profile: str

    def __post_init__(self):
        if not (
            self.workspace.is_absolute() and self.conversation and self.task and self.device and self.profile
        ):
            raise EngineError('invalid_identity')

    def prepare_workspace(self):
        """A fresh host can return its plugin-data path before the directory exists."""
        try:
            self.workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
            info = self.workspace.lstat()
        except OSError:
            raise EngineError('workspace_unavailable') from None
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise EngineError('workspace_unavailable')
        return self.workspace


class Task:
    def __init__(self, identity, python, session, *, clock=time.monotonic, admit_navigation=None):
        self.identity = identity
        session.independent = True
        self.engine = BrowserUse(python, session, workspace=identity.workspace / 'browser-use')
        self.router = Router(identity, self.engine, clock=clock, admit_navigation=admit_navigation)
        self.clock = clock
        self.lock = Lock()
        self._state = RLock()
        self._phase = 'active'
        self.pending = None
        self._target = None
        self._until = None
        self._hold_revision = 0
        self._prior = None
        self._pause_identity = None
        self._inspection_target = None
        self._handoff = None
        self._handback = None
        self._tabs = set()
        self._popup_chain = []
        self._origins = {}
        self._navigation = {}
        self._link_proofs = {}
        self._admit_navigation = admit_navigation
        self._passkey_launches = set()
        self._email_click = None
        self._view_epoch = 0
        self._viewer = Lock()
        self.pause_epoch = 0
        self.observation_end = None
        self.observation_signal = None
        self._expired_public_wait = None
        self._private_binding = None
        self.engine.dispatch = self._dispatch

    @contextmanager
    def _dispatch(self):
        # The outer writer also permits read-only evidence checks while unconfirmed.
        # Pause can arrive during target selection, AX polling or client startup.
        with self._state:
            phase = self.phase
            if phase not in ('active', 'unconfirmed'):
                raise DispatchRefused('task_' + phase)
            yield

    def _uncertain(self):
        with self._state:
            self._expired_public_wait = None
            if self._phase == 'paused':
                if self._prior == 'active':
                    self._prior = 'unconfirmed'
            elif self._phase != 'stopped':
                self._phase = 'unconfirmed'

    @property
    def phase(self):
        with self._state:
            if self._phase == 'waiting' and self._until is not None and self.clock() >= self._until:
                self._phase = 'expired'
            return self._phase

    def _opener(self, page):
        # Chrome can still report the ID of a closed intermediate popup.
        relay = self.engine.relay
        opener = page.get('openerId')
        if isinstance(relay.children, dict) and opener not in relay.owned_pages:
            return relay.children.get(page['targetId'])
        return opener

    def popup(self, *, selected_child=False):
        relay = self.engine.relay
        owned = {p['targetId']: p for p in relay._inventory() if p['type'] == 'page'}
        target = self.engine.target
        if target not in owned:
            raise EngineError('target_lost')
        pending = owned.keys() - (self._tabs or {target})
        # Only an explicitly selected leaf can act. An unrelated tab or
        # broken opener chain is never promoted to a task popup.
        if selected_child and target in pending and relay.context and pending <= relay.owned_pages:
            for child in pending:
                seen = set()
                while child in pending:
                    page = owned[child]
                    if child in seen or page.get('browserContextId') != relay.context:
                        return True
                    seen.add(child)
                    child = self._opener(page)
                    if child == target:
                        return True
                if child not in self._tabs or child not in owned or child not in relay.owned_pages:
                    return True
            return False
        return bool(pending)

    def guard(self, *, selected_child=False):
        if self.engine.target is None:
            raise EngineError('open_site_first')
        if self.engine.relay.dialog_sessions:
            raise EngineError('dialog_pending')
        if self.popup(selected_child=selected_child):
            raise EngineError('child_pending')
        if self.engine.surface.check(self.engine.target) == 'native_dialog_pending':
            raise EngineError('native_dialog_pending')

    def hold(self, reason, *, target=None, ttl=None):
        with self._state:
            if reason not in ('parked', 'waiting', 'manual'):
                return False
            if self.phase != 'active':
                # Expiring a read-only wait is not a Stop. Keep the requested
                # window at turn end, never confirm a result or replay an action.
                relay = self.engine.relay
                if not (reason == 'parked' and self._phase == 'unconfirmed'
                        and self._expired_public_wait and self._expired_public_wait == self.engine.target
                        and relay.window_key and relay.kept_target == (target or self.engine.target)
                        and relay.kept_target in relay.owned_pages and not relay.private_phase
                        and not relay.private_residue and self._idle_for_detach()):
                    return False
            if self.lock.locked():
                return False
            self._target = target or self.engine.target
            if self._private_binding and self._target != self.engine.target:
                self._target = None
                return False
            if not self._target:
                return False
            self._until = self.clock() + ttl if ttl is not None else None
            self._expired_public_wait = None
            self._hold_revision += 1
            self._phase = reason
        return True

    def _idle_for_detach(self):
        return (not self.lock.locked() and not self._viewer.locked()
                and self._private_binding is None and self.pending is None and self._handoff is None
                and self._handback is None and self._inspection_target is None and self.observation_end is None
                and self.router.outstanding is None and self.router.decisions.pending is None)

    def can_detach(self):
        with self._state:
            return self._phase == 'parked' and self._idle_for_detach()

    def release_public_keep(self):
        """A failed observation does not revoke an explicit keep or confirm the observation."""
        relay = self.engine.relay
        with self._state:
            if (self._phase != 'unconfirmed' or not self._idle_for_detach() or not relay.window_key
                    or relay.private_phase or relay.private_residue or relay.dialog_sessions
                    or relay.kept_target != self.engine.target or relay.kept_target not in relay.owned_pages):
                return False
        return relay.ledger.retained(relay, public_checkpoint=True)

    def rotate_parked(self, previous, current):
        """Update a retained conversation after host commit. Never resume or transfer a pending action."""
        with self._state:
            if (
                not self.can_detach()
                or self.identity.conversation != previous
                or not isinstance(current, str)
                or not current.strip()
                or current == previous
            ):
                return False
            identity = replace(self.identity, conversation=current)
            # Invalidate any resume that released _state for the target check.
            self._hold_revision += 1
            self.identity = self.router.identity = self.router.decisions.identity = identity
            return True

    def resume(self, conversation, reason, *, still_current=None, handover=False):
        # Never reacquire by tab order, window focus or an alias from a different owner.
        with self._state:
            if (
                (conversation != self.identity.conversation and not (handover and reason == 'parked'))
                or reason not in ('parked', 'waiting', 'manual')
                or self.phase != reason
            ):
                return False
            target, revision = self._target, self._hold_revision
            # The retained tab can differ from the tab the agent must acknowledge.
            agent_target = self.engine.target if self._handback else target
        if not agent_target or not self.engine.resumable(target):
            return False
        if agent_target != target and not self.engine.resumable(agent_target):
            return False
        with self._state:
            if (
                self.phase != reason
                or self._target != target
                or revision != self._hold_revision
                or (self._handback and self.engine.target != agent_target)
                or (still_current and not still_current())
            ):
                return False
            previous = self.identity.conversation
            if previous != conversation and not self.rotate_parked(previous, conversation):
                return False
            self.engine.target = agent_target
            self._phase = 'active'
            self._target = self._until = None
            return True

    @contextmanager
    def writer(self, *, read=False, private=False, inspect_target=...):
        with self._state:
            if self.phase == 'stopped':
                raise EngineError('invalid_engine_lifecycle')
            if self._private_binding and not private:
                raise EngineError('private_pending')
            if self.phase != 'active' and not (read and self.phase == 'unconfirmed'):
                raise EngineError('task_' + self.phase)
            # An agent command prepared before a manual step may repeat it.
            # Only a fresh, successful tab inspection acknowledges the handback.
            # Inspecting another tab changes the engine target. Check before dispatch,
            # not against the new target afterwards. Ellipsis is a non-inspect call.
            current_read = read and not private and (
                inspect_target is None
                or (isinstance(inspect_target, str) and inspect_target == self.engine.target)
            )
            if self._handback and (not read or private or (inspect_target is not ... and not current_read)):
                raise EngineError('inspect_after_takeover')
            if not self.lock.acquire(blocking=False):
                raise EngineError('writer_busy')
            if current_read:
                self._inspection_target = self.engine.target
            self._view_epoch += 1
        try:
            # A dead CLI worker is not a failed Chrome session. Start its replacement
            # lazily on the next request, without resending the previous operation.
            old = self.engine
            if (old.proc is not None and (old.aborted.is_set() or old.proc.poll() is not None)
                    and not old.relay.closed and not old.relay.disconnected and self.phase != 'stopped'):
                old.close()
                self.engine = self.router.engine = old.replacement(old.target)
            # No new sample can begin with the writer held. Drain any old one
            # before a private page can receive input, without blocking Stop.
            if private:
                if not self._viewer.acquire(timeout=1.5):
                    raise EngineError('private_not_isolated')
                self._viewer.release()
                if self.phase not in ('active', 'unconfirmed'):
                    raise EngineError('task_cancelled')
            yield
        except SelectionRejected:
            # A rejected selection or discarded read does not change the task phase.
            raise
        except EngineError as error:
            # A popup can close between a read and its reply. Discard that
            # reply, but keep the same path to its opener as before the read.
            if current_read and str(error) == 'target_lost' and self._surviving_opener(self._inspection_target):
                raise
            if self.router.outstanding is not None or self._private_binding:
                self._uncertain()
            raise
        finally:
            with self._state:
                self._inspection_target = None
                self.lock.release()

    @contextmanager
    def native_focus(self, *, observe_target=None):
        """Serialize foreground access across cooperating processes in this workspace."""
        with self.writer(), self._native_lease():
            # Even passive AX holds the exclusive writer. Only a read of
            # this exact tab lets Pause sample the current document. Never
            # treat it as the agent inspection required after handback.
            with self._state:
                if isinstance(observe_target, str) and observe_target == self.engine.target:
                    self._inspection_target = observe_target
            yield

    @contextmanager
    def _native_lease(self):
        """The caller holds this task's writer, including during private input."""
        import fcntl

        workspace = self.identity.prepare_workspace()
        try:
            root = os.open(workspace, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
            try:
                fd = os.open('.chrome-focus', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600, dir_fd=root)
            finally:
                os.close(root)
        except OSError:
            raise EngineError('focus_unavailable') from None
        with os.fdopen(fd, 'r+') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            yield

    def _check_target(self, target):
        if target is not None and target != self.engine.target:
            raise SelectionRejected('target_lost')

    def _surviving_opener(self, target):
        chain = self._popup_chain
        if len(chain) > 1 and chain[0] == target:
            owned = self.engine.relay.owned_pages
            if target not in owned:
                return next((t for t in chain[1:] if t in owned), None)

    def _reconcile(self, intent, target=None):
        with self.writer(read=True):
            self._check_target(target)
            if self.phase != 'unconfirmed' or not self.router.can_reconcile(intent):
                raise EngineError('task_unconfirmed')
            old = self.engine
            self.guard()
            if old.aborted.is_set():
                # Retire the timed-out worker. The new process only checks the original receipt.
                old.close()
                fresh = old.replacement(old.target)
                with self._state:
                    if self.phase != 'unconfirmed':
                        raise EngineError('task_cancelled')
                    self.engine = self.router.engine = fresh
            if not self.engine.resumable(self.engine.target):
                raise EngineError('task_unconfirmed')
            if self.engine.proc is None:
                self.engine.__enter__()

            def pending():
                return (
                    self.phase == 'unconfirmed' and not self.engine.relay.dialog_sessions and not self.popup()
                )

            status = self.router.reconcile(intent, pending)
            with self._state:
                if self.phase != 'unconfirmed':
                    raise EngineError('task_cancelled')
                if status == 'verified':
                    self._phase = 'active'
            return dict(
                success=status == 'verified',
                executor='independent',
                route='reconcile',
                status=status,
                submits=0,
            )

    def _active(self, *, selected_child=False):
        return (self.phase == 'active' and not self.engine.relay.dialog_sessions
                and not self.popup(selected_child=selected_child))

    def recovery_addresses(self):
        # A verified link has its own postcondition, not just an address.
        return {t: url for t, url in self._navigation.items() if t not in self._link_proofs}

    def _remember_landing(self, request):
        from .preview import display_origin

        if not self.router.last_landing:
            return
        address, expect, area = self.router.last_landing
        current = self.engine.target
        # Only a fresh public proof on an agent tab can supply
        # a missing recovery address after resume.
        if (current in self._tabs and display_origin(address)
                and (current in self._navigation or not self.engine.relay.manual_window)
                and (request.effect != 'read' or self._navigation.get(current) != address)):
            self._navigation[current] = address
            self._link_proofs[current] = (expect, area)

    def opened(self, target, url):
        from .preview import display_origin

        self.router.opened(target)
        self._tabs.add(target)
        self._origins[target] = display_origin(url)
        self._navigation[target] = url
        self._link_proofs.pop(target, None)

    def resume_pages(self, record):
        """Rebuild recovery addresses only from still-open, previously admitted task pages."""
        from .windows import fingerprint
        from .preview import display_origin

        relay = self.engine.relay
        self._tabs.update(relay.owned_pages.difference(record.get('children', {})))
        for page in relay._inventory():
            if page['targetId'] in self._tabs:
                self._origins[page['targetId']] = display_origin(page.get('url'))
        if record['manual'] or record.get('operation') != 'public' or not record.get('navigation'):
            return
        for page in relay._inventory():
            target, url = page['targetId'], page.get('url')
            if (target in self._tabs and url and page.get('browserContextId') == relay.context
                    and record['navigation'].get(target) == fingerprint(target, url)):
                self._navigation[target] = url
                self._origins[target] = display_origin(url)

    def recover_page(self, target=None):
        """Reacquire a needed page. Do not resubmit a pending site action."""
        old = self.engine
        relay = old.relay
        requested = target or old.target
        checking = self.phase == 'unconfirmed' and relay.disconnected and requested == old.target
        if (not relay.window_key or not requested or self._private_binding or self.pending
                or relay.private_phase or relay.private_residue or (self.phase != 'active' and not checking)):
            return
        # A selected popup can lose its connection just like a regular tab,
        # but it must never be recreated by replaying its opening action.
        popup = requested not in self._tabs
        if popup and not (relay.disconnected and requested == old.target
                          and len(self._popup_chain) > 1 and self._popup_chain[0] == requested):
            return
        retired = relay.kept_target and not relay.ledger.retained(relay)
        if not retired and not relay.disconnected and requested in relay.owned_pages:
            if not relay.manual_window and not relay.dialog_sessions:
                with self.writer(read=True):
                    relay.ledger.return_displaced(relay, self._tabs, self._native_lease, self._active)
            return
        with self.writer(read=True):
            lost_connection = relay.disconnected
            if lost_connection:
                old.close()
            pages = relay.reconnect_active()
            live = {p['targetId'] for p in pages}
            # An expired lease alone does not prove the page was closed.
            if retired and live:
                raise EngineError('window_lease_changed')
            replaced = False
            if requested not in live:
                if checking:
                    raise EngineError('target_lost')
                if popup:
                    # Leave the selection intact for an explicit inspect of its surviving opener.
                    self.engine = self.router.engine = old.replacement(requested)
                    raise SelectionRejected('target_lost')
                if requested not in self._navigation or self.router.outstanding or self.router.decisions.pending:
                    raise EngineError('target_lost')
                if self._admit_navigation:
                    error = self._admit_navigation(dict(action='open', url=self._navigation[requested]))
                    if error:
                        raise EngineError(error)
                old.close()
                with self._state:
                    if self.phase != 'active' or relay.closed:
                        raise EngineError('task_cancelled')
                    if not live:
                        relay.replace_missing_window()
                        new = relay.initial_target
                        replaced = True
                    else:
                        from .windows import window_id
                        anchor = next((t for t in live if window_id(relay.wire, t) == relay.main_window), None)
                        if not anchor:
                            raise EngineError('target_lost')
                        new = relay._open_owned_tab(anchor, 'about:blank')['targetId']
                    if relay.kept_target == requested:
                        relay.kept_target = new
                    self._tabs.discard(requested)
                    self._tabs.add(new)
                    self._navigation[new] = self._navigation.pop(requested)
                    if requested in self._link_proofs:
                        self._link_proofs[new] = self._link_proofs.pop(requested)
                    self._origins[new] = self._origins.pop(requested, '')
            else:
                if not lost_connection:
                    return
                new = requested
            fresh = old.replacement(new)
            if replaced:
                fresh.surface = type(old.surface)(relay)
            self.engine = self.router.engine = fresh
            fresh.__enter__()
            if checking:
                # Let perform inspect or reconcile. Reconnecting is not a receipt.
                return
            if replaced:
                fresh.surface.dismiss_restore_offer(new)
            result = fresh.inspect() if new == requested else fresh.navigate(self._navigation[new])
            if new != requested and new in self._link_proofs and not result['state'].get('interruption'):
                from .preview import display_origin

                expect, area = self._link_proofs[new]
                proof = fresh.ui(dict(mode='proof', effect='navigate', role='link', expect=expect,
                                      area=area, page=dict(origin=display_origin(self._navigation[new]), frame='main')))
                if proof.get('status') != 'verified' or proof.get('landing') != self._navigation[new]:
                    result['state']['interruption'] = 'destination_unconfirmed'
            return dict(success=True, executor='independent', recovered=True, window_replaced=replaced,
                        guidance='Check this current page and account before continuing. No site action replayed.',
                        **result)

    def passkey_prompt(self, target, *, trigger='button'):
        """Open a site's native sign-in chooser once. No learning or credential selection."""
        with self.writer():
            if not target or target != self.engine.target:
                raise SelectionRejected('target_lost')
            origin = self._origins.get(target)
            if not origin:
                raise EngineError('origin_changed')
            self.guard()
            if self.router.decisions.pending:
                raise EngineError('dialog_outcome_pending')
            if self.engine.proc is None:
                self.engine.__enter__()
            spec = dict(mode='passkey_prompt', origin=origin, trigger=trigger)
            deadline = self.clock() + 15
            while True:
                sample = self.engine.ui(spec)
                status = sample['status']
                if status not in ('no_control', 'disabled') or self.clock() >= deadline:
                    break
                time.sleep(0.25)
                self.guard()
            if status != 'ready':
                raise EngineError(status)
            receipt = (target, sample['document'])
            # Site Extensions distinguishes gaining focus from opening the picker.
            # A second field click is never a replay of the sign-in button.
            point = (receipt, sample['x'], sample['y'])
            if trigger == 'focused_email':
                if self._email_click != point:
                    raise EngineError('email_focus_changed')
                receipt = (*receipt, 'focused_email')
            if receipt in self._passkey_launches:
                return dict(success=False, executor='independent', target=target, status='already_dispatched')
            with self._native_lease():
                self.guard()
                self._passkey_launches.add(receipt)
                outcome = self.engine.ui(
                    dict(spec, press=True, document=sample['document'], x=sample['x'], y=sample['y'])
                )
                if outcome['status'] != 'dispatched':
                    self._passkey_launches.remove(receipt)
                    raise EngineError(outcome['status'])
                self._email_click = point if trigger == 'empty_email' else None
            return dict(success=True, executor='independent', target=target, status='dispatched')

    def perform(self, action, *, url=None, target=None, intent=None, catalog=None):
        if self._private_binding:
            if action == 'inspect' and url is None and target in (None, self.engine.target):
                with self.writer(read=True, private=True):
                    return dict(
                        success=True,
                        executor='independent',
                        target=self.engine.target,
                        state=dict(interruption='private_pending'),
                    )
            if action == 'open' and target is None and intent is None and catalog is None:
                from .private_session import leave_private

                return leave_private(self, url)
            raise EngineError('private_pending')
        request = Intent.parse(intent) if action == 'act' else None
        direct = bool(request and request.direct_cli)
        if action == 'act' and self.phase == 'unconfirmed' and not direct and url is None and catalog is None:
            if self.router.outstanding is not None:
                return self._reconcile(request, target)
            # A missing navigation receipt does not hide the current public page.
            # Stay read-only: no CLI helper, workflow, dialog choice or replay.
            if not _public_read(request):
                raise EngineError('task_unconfirmed')
            with self.writer(read=True, inspect_target=None):
                self._check_target(target)

                def current():
                    if self.router.outstanding or self.router.decisions.pending or self._handback:
                        return False
                    self.guard(selected_child=True)
                    return self.phase == 'unconfirmed'

                if not current():
                    raise EngineError('task_unconfirmed')
                page = self.router.page(request.frame, front=not request.frame)
                if page['origin'] != request.origin:
                    raise EngineError('origin_changed')
                label = request.label if request.action == 'read_controls' else None
                self.router.last_landing = None
                result = self.router.read_public(page, self.router._packages(page), current, request.area, label)
                # Fresh text or controls let the agent continue from the observed page.
                # Neither confirms an earlier click or a pending write.
                if result['status'] == 'verified':
                    with self._state:
                        if (self._phase == 'unconfirmed' and self.engine.target
                                and self.engine.target == self._expired_public_wait):
                            self._remember_landing(request)
                            self._phase = 'active'
                            self._expired_public_wait = None
                return dict(success=result['status'] == 'verified', executor='independent',
                            previous='unconfirmed', **result)
        if action in ('act', 'capabilities', 'catalog'):
            # Listing capabilities reads the current tab without navigating. Pause can
            # bind it like inspect, but only inspect acknowledges a prior handback.
            listing = action == 'capabilities'
            with self.writer(read=listing or (direct and not self._handback), inspect_target=None if listing else ...):
                if (direct or listing) and self.engine.proc is None:
                    self.engine.__enter__()
                    if self.engine.target and self.engine.target not in self.engine.relay.children:
                        self._tabs.add(self.engine.target)
                if self.engine.target is None or url is not None or (target is not None and action == 'catalog'):
                    raise EngineError('open_site_first')
                self._check_target(target)
                if not direct and not listing:
                    if not self.engine.relay.dialog_sessions and self._surviving_opener(self.engine.target):
                        raise SelectionRejected('target_lost')
                    self.guard(selected_child=action in ('act', 'capabilities'))
                if self.engine.proc is None:
                    self.engine.__enter__()
                if action == 'act':
                    peer = request.profile_target

                    def active():
                        if peer and (
                            peer == self.engine.target
                            or peer not in self._tabs
                            or self._origins.get(peer) != request.origin
                            or peer not in self.engine.relay.owned_pages
                        ):
                            raise EngineError('profile_target_unavailable')
                        return self._active(selected_child=True)

                    before = self.engine.target
                    try:
                        with self._native_lease() if request.surface == 'chrome' else nullcontext():
                            result = self.router.run(request, active=active)
                    except EngineError as error:
                        # Public page reads use "act", unlike inspect and capabilities.
                        if (str(error) == 'target_lost' and _public_read(request)
                                and not self.router.decisions.pending and not self.router.outstanding
                                and self._surviving_opener(before)):
                            raise SelectionRejected('target_lost') from error
                        raise
                    if request.cli and result.get('route') == 'browser_use':
                        self._sync_cli(request, result)
                        if result['status'] == 'tab_closed':
                            result['target'] = self.engine.target
                            return dict(success=True, executor='independent', **result)
                        if result['status'] == 'dispatched':
                            # A completed CLI invocation is not a website receipt.
                            status = 'unconfirmed' if request.expect else 'executed'
                            result.update(target=self.engine.target, status=status, dispatched=True)
                    interruption = ('dialog_pending' if self.engine.relay.dialog_sessions else
                                    None if direct else self.engine.surface.check(self.engine.target))
                    if interruption:
                        result['interruption'] = interruption
                    # An owned popup is useful context, not a veto on the CLI command.
                    # Only expose the child ID, never the popup URL.
                    children = []
                    if direct:
                        children = [child for child, opener in self.engine.relay.children.copy().items()
                                    if opener == self.engine.target and child in self.engine.relay.owned_pages]
                    elif (request.effect == 'navigate' and self.phase == 'active'
                          and self.engine.target in self.engine.relay.owned_pages and self.popup(selected_child=True)):
                        children = [p['targetId'] for p in self.engine.relay._inventory()
                                    if p['type'] == 'page' and p['targetId'] not in self._tabs
                                    and self._opener(p) == self.engine.target]
                        result['status'] = 'child_pending'
                    if len(children) == 1:
                        result['child_target'] = children[0]
                    elif children:
                        result['child_targets'] = children
                    if not direct and result.get('status') in ('verified', 'executed') and not self._active(selected_child=True):
                        result['status'] = 'unconfirmed'
                        if request.effect == 'read':
                            result.pop('content', None)
                            result.pop('output', None)
                    if result.get('status') == 'verified' and not interruption:
                        self._remember_landing(request)
                elif action == 'capabilities':
                    result = self.router.capabilities()
                elif isinstance(catalog, dict):
                    result = self.router.manage(**catalog)
                else:
                    raise EngineError('invalid_catalog_operation')
                if result.get('status') in ('unconfirmed', 'held') and self.router.outstanding is not None:
                    self._uncertain()
                return dict(
                    success=result['status'] in ('executed', 'verified', 'updated', 'exported', 'available'),
                    executor='independent',
                    **result,
                )
        with self.writer(read=action == 'inspect', inspect_target=target if url is None else ...):
            if action not in {'open', 'new_tab', 'inspect'}:
                raise EngineError('unsupported_action')
            if action != 'inspect' and (not isinstance(url, str) or not url or target is not None):
                raise EngineError('invalid_navigation')
            if action == 'inspect' and (
                url is not None
                or (target is not None and (not isinstance(target, str) or not target.strip()))
            ):
                raise EngineError('invalid_inspection')
            if (
                action == 'inspect'
                and self.phase == 'unconfirmed'
                and self.router.outstanding is not None
                and target is not None
                and target != self.engine.target
            ):
                raise EngineError('task_unconfirmed')
            if action == 'inspect' and target is not None and self.engine.target is None:
                # A supplied target is not a grant. A fresh process has no window to resume.
                raise EngineError('open_site_first')
            if self.router.decisions.pending and target is not None and target != self.engine.target:
                raise EngineError('dialog_outcome_pending')
            previous = self.engine.target
            if self.engine.proc is None:
                self.engine.__enter__()
            decisions = 0
            if action != 'inspect' and (previous or self._tabs or self.engine.relay.kept_target):
                if self.router.decisions.pending:
                    self.router.decisions.reconcile(self.engine, self._active)
                if self.router.dialog_preferences and self._active():
                    state = self.engine.ui({'mode': 'page'})
                    if state['status'] == 'dialog_pending':
                        decisions = self.router.decisions.prioritize(
                            self.engine, self._active, self.router.dialog_preferences, state
                        )
                    if self.phase != 'active':
                        raise EngineError('task_cancelled')
            if action == 'inspect':
                relay = self.engine.relay
                # A closed tab has no surface to inspect. Bind only an explicitly
                # selected task tab, or the nearest live opener for a lost popup.
                peer = previous in self._tabs and target in self._tabs
                opener = self._surviving_opener(previous)
                if opener and target in (None, previous) and not relay.dialog_sessions:
                    raise SelectionRejected('target_lost')
                returning = (target is not None and (peer or target == opener)
                             and previous not in relay.owned_pages and target in relay.owned_pages
                             and not relay.private_phase and not relay.private_residue
                             and not self._handback and not self.pending and self.phase == 'active'
                             and not self.router.outstanding and not self.router.decisions.pending)
                # TargetDestroyed can erase the opener link during this read.
                inspected = target or previous
                links = getattr(relay, 'children', None)
                was_popup = isinstance(links, dict) and inspected in links
                if returning:
                    self.engine.target = target
                try:
                    result = self.engine.inspect(target)
                    children = getattr(relay, 'children', None)
                    children = children.copy() if isinstance(children, dict) else {}
                    if was_popup and inspected not in relay.owned_pages:
                        raise EngineError('target_lost')
                except BaseException as error:
                    lost_popup = (was_popup and isinstance(error, EngineError) and str(error) == 'target_lost'
                                  and inspected not in relay.owned_pages)
                    if returning or lost_popup:
                        self.engine.target = previous
                    if lost_popup and (previous in relay.owned_pages or self._surviving_opener(previous)):
                        # Discard the read. Keep the prior selection and its known chain, never replay.
                        raise SelectionRejected('target_lost') from error
                    raise
                if children:
                    result['child_targets'] = list(children)
                chain = [result['target']]
                while chain[-1] in children:
                    chain.append(children.pop(chain[-1]))
                self._popup_chain = chain
                if self.router.decisions.pending:
                    result['state']['interruption'] = 'dialog_outcome_pending'
            else:
                # The first "new tab" may reuse only our pristine verified seed, never a kept page.
                relay = self.engine.relay
                create = action == 'new_tab'
                if (
                    create
                    and not self._tabs
                    and not relay.kept_target
                    and self.engine.target == relay.initial_target
                ):
                    pages = [p for p in relay._inventory() if p['type'] == 'page']
                    create = not (
                        len(pages) == 1
                        and pages[0]['targetId'] == self.engine.target
                        and pages[0]['url'] == 'about:blank'
                    )
                self._tabs.add(self.engine.target)
                result = self.engine.navigate(url, new=create)
                if not (result['state'].get('download') or result['state'].get('navigation_error')):
                    self.opened(result['target'], url)
                else:
                    self._tabs.add(result['target'])
                    return dict(success=not result['state'].get('navigation_error'), executor='independent', **result)
                interruption = self.engine.surface.check(result['target'])
                if interruption:
                    result['state']['interruption'] = interruption
                elif (
                    result['state'].get('interruption') == 'dialog_pending'
                    and self.router.dialog_preferences and self._active()
                ):
                    # Navigation is complete, but page activity must wait until all choices have proof.
                    try:
                        decisions += self.router.decisions.prioritize(
                            self.engine,
                            self._active,
                            self.router.dialog_preferences,
                            self.engine.ui({'mode': 'page'}),
                        )
                        result = self.engine.inspect()
                    except EngineError as exc:
                        if str(exc) not in ('dialog_pending', 'dialog_outcome_pending'):
                            raise
                        result['state']['interruption'] = str(exc)
            if decisions:
                result['decisions'] = decisions
            if action == 'inspect':
                with self._state:
                    # A fresh inspection can guide the next step after exploration
                    # or a public wait. It is not proof of the previous outcome.
                    tab, state = result['target'], result['state']
                    if (self._phase == 'unconfirmed' and tab and tab == self.engine.target
                            and tab == self._expired_public_wait and state.get('origin')
                            and not state.get('interruption')
                            and not self.router.outstanding and not self.pending):
                        self._phase = 'active'
                        self._expired_public_wait = None
                        result = dict(result, previous='unconfirmed')
                    if (
                        self._handback
                        and self.phase == 'active'
                        and self._inspection_target is not None
                        and result['target'] == self.engine.target == self._inspection_target
                    ):
                        result = dict(result, handback=self._handback)
                        self._handback = None
            # A first task may end here. Use the public landing origin, never the requested URL.
            if self.phase == 'active' and not result['state'].get('interruption'):
                self.router.observe(result['state'].get('origin'))
            if result['state'].get('interruption') != 'private_or_verification':
                result['state'].pop('private_fields', None)
                result['state'].pop('private_form', None)
            return dict(success=True, executor='independent', **result)

    def _sync_cli(self, request, result):
        """Track actual tab changes without translating or repeating the CLI instruction."""
        from .preview import display_origin

        relay = self.engine.relay
        closed = result.get('closed_targets', ())
        for tab in closed:
            self._tabs.discard(tab)
            self._navigation.pop(tab, None)
            self._link_proofs.pop(tab, None)
            self._origins.pop(tab, None)
        self._tabs.update(tab for tab in result.get('opened', ()) if tab not in relay.children)
        current = self.engine.target
        if current and current in relay.owned_pages and current not in relay.children:
            self._tabs.add(current)
        if result.get('status') not in ('dispatched', 'verified'):
            return
        helper = request.cli.get('helper')
        if helper in ('goto_url', 'new_tab') and current in self._tabs:
            args = request.cli.get('args') or ()
            address = args[0] if args else request.cli.get('kwargs', {}).get('url')
            nav = result.get('output')
            if isinstance(nav, dict) and (nav.get('errorText') or nav.get('isDownload')):
                return
            if address and address != 'about:blank':
                self.opened(current, address)
        if 'code' in request.cli or helper in ('new_tab', 'goto_url', 'switch_tab'):
            try:
                pages = relay._inventory()
            except (RuntimeError, OSError):
                return  # Bookkeeping cannot invalidate a completed CLI command.
            for page in pages:
                tab = page['targetId']
                if tab in self._tabs:
                    self._origins[tab] = display_origin(page.get('url') or '')

    def stop(self):
        with self._state:
            self._phase = 'stopped'
            self._pause_identity = None
            self._handoff = None
            self._handback = None
            self._origins.clear()
            self._navigation.clear()
            self._link_proofs.clear()
            self.router.last_landing = None
            request = self.pending
        if request:
            request.receive(request.destination.owner, 'cancel')
        self.engine.close()
