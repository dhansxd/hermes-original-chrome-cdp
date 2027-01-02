"""Official Browser Use CLI process boundary, scoped to one Site Extensions relay."""

import json
import os
import re
import secrets
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path

from .fixed import ACTIONS, FixedClient
from .native_surface import NativeSurface


def chrome_page(url):
    """Chrome WebUI or an installed extension, not an HTTP site package."""
    return bool(re.fullmatch(r'(?:chrome://[a-z0-9-]+|chrome-extension://[a-p]{32})(?:[/?#][^\s\\]*)?', url))


def local_page(url):
    return chrome_page(url) or url.startswith(('file:///', 'about:'))


class EngineError(RuntimeError):
    """Errors crossing the adapter carry a status only, never page or process output."""


class SelectionRejected(EngineError):
    """No command dispatched; the prior tab is still in the owned inventory."""


class DispatchRefused(EngineError):
    """A hold won the race with the first IPC write. The payload was never sent."""


def _environment(root, endpoint, owner, workspace=None):
    if not re.fullmatch(r'ws://127\.0\.0\.1:[0-9]{1,5}/devtools/browser/[A-Za-z0-9_-]{32,64}', endpoint):
        raise EngineError('invalid_task_relay')
    return dict(
        HOME=str(root),
        TMPDIR=str(root),
        PATH=os.defpath,
        LANG='en_US.UTF-8',
        BU_NAME=owner,
        BU_CDP_WS=endpoint,
        PYTHONDONTWRITEBYTECODE='1',
        BH_OWNER=owner,
        BH_OWNER_PID=str(os.getpid()),
        BH_HOME=str(root),
        BH_RUNTIME_DIR=str(root),
        BH_TMP_DIR=str(root),
        BH_AGENT_WORKSPACE=str(workspace or root),
        BH_REQUIRE_EXISTING_DAEMON='1',
        BH_UPDATE_CHECK='0',
        BH_TELEMETRY='0',
        BH_TAB_MARKER=os.environ.get('BH_TAB_MARKER', '0'),
        ANONYMIZED_TELEMETRY='false',
        DO_NOT_TRACK='1',
        NO_PROXY='127.0.0.1,localhost',
        **{k: os.environ[k] for k in ('BH_RECORD', 'BH_DOMAIN_SKILLS') if k in os.environ},
    )


class BrowserUse:
    """One upstream CLI and its CDP transport per task. No global daemon registry."""

    _entry = 'from browser_use.cli import main; raise SystemExit(main())'

    def __init__(self, python, relay, *, workspace=None, timeout=30, dialog_wait=600):
        self.python = Path(python)
        if not self.python.is_absolute() or not self.python.is_file():
            raise EngineError('engine_not_installed')
        self.relay = relay
        self.workspace = workspace
        self.surface = NativeSurface(relay)
        self.dispatch = nullcontext
        self.timeout = timeout
        self.dialog_wait = dialog_wait
        self.lock = threading.RLock()
        self.aborted = threading.Event()
        self._state = threading.Lock()
        self._client = None
        self.fixed = None
        self.proc = None
        self._tmp = None
        self.name = 'oc-' + secrets.token_hex(10)
        self.target = None

    def replacement(self, target):
        fresh = type(self)(self.python, self.relay, workspace=self.workspace,
                           timeout=self.timeout, dialog_wait=self.dialog_wait)
        fresh.target = target
        fresh.surface = self.surface
        fresh.dispatch = self.dispatch
        return fresh

    @contextmanager
    def _window_access(self, *, opening):
        # Starting a local task can change Chrome focus midway through another
        # task's inspection. Queue before dispatch, never retry a failed check.
        root = getattr(getattr(self.relay, 'ledger', None), 'root', None)
        if not isinstance(root, Path) or (opening and self.relay.wire is not None):
            yield
            return
        import fcntl

        mode = fcntl.LOCK_EX if opening else fcntl.LOCK_SH
        deadline = time.monotonic() + self.timeout
        try:
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(root / '.window-start', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        except OSError:
            raise EngineError('focus_unavailable') from None
        with os.fdopen(fd, 'r+') as lock:
            while not self.aborted.is_set():
                try:
                    fcntl.flock(lock, mode | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise EngineError('focus_busy') from None
                    self.aborted.wait(min(remaining, .05))
                except OSError:
                    raise EngineError('focus_unavailable') from None
            if self.aborted.is_set():
                raise EngineError('task_cancelled')
            yield

    def __enter__(self):
        with self.lock:
            if getattr(self.relay, 'private_residue', False) is True:
                raise EngineError('private_pending')
            if self.aborted.is_set() or self.proc is not None:
                raise EngineError('invalid_engine_lifecycle')
            with self._window_access(opening=True):
                self.relay._start()
            self.target = self.target or self.relay.initial_target or self.relay.kept_target
            if not self.target:
                raise EngineError('no_verified_target')
            # A long workspace path exceeds the macOS Unix socket limit.
            self._tmp = tempfile.TemporaryDirectory(prefix='oc-', dir='/tmp')
            self.root = Path(self._tmp.name).resolve()
            try:
                if self.workspace:
                    self.workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
                self.env = _environment(self.root, self.relay.url, self.name, self.workspace)
                # Only the initial CLI process may start its own transport. The explicit
                # WebSocket selects CDP; all later CLI invocations require this daemon.
                boot = ("import os; os.environ['BH_OWNER_PID']=str(os.getpid()); "
                        "os.environ.pop('BH_REQUIRE_EXISTING_DAEMON'); " + self._entry)
                self.fixed = FixedClient([self.python, '-I', '-B', '-c', boot], self.root, self.env)
                self.proc = self.fixed.process
                try:
                    ready = self.fixed.wait_ready(self.timeout)
                except OSError:
                    ready = False
                if not ready or self.aborted.is_set() or self.proc.poll() is not None:
                    raise EngineError('engine_not_ready')
                return self
            except BaseException:
                self.close()
                raise

    def _check(self, target, *, selecting=False, closing=()):
        # A detached task may still validate its owned target after a private step.
        if (
            self.aborted.is_set()
            or (self.fixed is not None and self.fixed.process.poll() is not None)
        ):
            raise EngineError('engine_lost')
        if self.relay.closed or self.relay.disconnected:
            raise EngineError('relay_lost')
        self.relay.check_device()
        try:
            pages = self.relay._inventory()
        except Exception:
            raise EngineError('relay_lost') from None
        live = {p['targetId'] for p in pages if p['type'] == 'page'}
        if target not in live and target not in closing:
            if selecting and self.target in live:
                # Same public refusal for missing and out-of-scope IDs. No fallback to another tab.
                raise SelectionRejected('target_lost')
            raise EngineError('target_lost')
        return live

    def resumable(self, target, *, reconnect=None, job=None):
        """Require a live browser task queue, not just a matching ID in the inventory."""
        self._check(target)
        relay = self.relay
        if (
            self.aborted.is_set()
            or relay.dialog_sessions
            or relay.private_phase
            or self.surface.check(target)
        ):
            return False
        wire = relay.wire
        try:
            sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True), timeout=2)[
                'sessionId'
            ]
            try:

                def frame():
                    return wire.call('Page.getFrameTree', {}, sid, timeout=2)['frameTree']['frame']

                before = frame()
                if before.get('unreachableUrl') or not (
                    before['url'].startswith(('https://', 'http://')) or local_page(before['url'])
                ):
                    return False
                # A startup frame can be ready while Chrome's tab is navigating elsewhere.
                # Keep a real blank tab resumable when both views agree.
                if before['url'] == 'about:blank' and not any(
                    p['targetId'] == target and p.get('url') == before['url'] for p in relay._inventory()
                ):
                    return False
                world = wire.call(
                    'Page.createIsolatedWorld',
                    dict(frameId=before['id'], worldName='original-chrome-ready'),
                    sid,
                    timeout=2,
                )

                def retained_public():
                    return (getattr(relay, 'window_key', None) and target == relay.kept_target
                            and target in relay.owned_pages and not relay.private_residue
                            and not self.aborted.is_set() and not relay.closed and not relay.disconnected
                            and not relay.dialog_sessions and not relay.private_phase
                            and relay.ledger.retained(relay, public_checkpoint=True))

                # A synchronous evaluation can succeed on a frozen page. Require a
                # browser-scheduled callback in the same document. Never replay a site action.
                def tick():
                    return wire.call(
                        'Runtime.evaluate',
                        dict(expression="""new Promise(done=>setTimeout(()=>done(
                        document.readyState==='complete' && !document.prerendering &&
                        self===top && (location.origin!=='null'||location.protocol==='about:') &&
                        (document.wasDiscarded?'discarded':true)
                    ),0))""",
                             contextId=world['executionContextId'], returnByValue=True, awaitPromise=True),
                        sid, timeout=1.8)

                try:
                    probe = tick()
                except TimeoutError:
                    if not getattr(relay, 'window_key', None) or relay.dialog_sessions or relay.private_phase:
                        return False
                    state = wire.call('Browser.getWindowForTarget', {'targetId': target}, timeout=1)
                    if state['windowId'] != relay.main_window:
                        return False
                    if state['bounds']['windowState'] == 'minimized':
                        if job is not None and (job.poll() is not None or self.aborted.is_set()
                                                or self.target != target or frame() != before):
                            return False
                        from .windows import visibility
                        visibility(relay, target, 'normal')
                        if frame() != before or self.aborted.is_set() or relay.closed or relay.disconnected:
                            return False
                    else:
                        # Wake the same retained page without switching the user's active tab.
                        if not retained_public() or self.surface.check(target):
                            return False
                        self._check(target)
                        if frame() != before or not retained_public():
                            return False
                        wire.call('Page.setWebLifecycleState', {'state': 'active'}, sid, timeout=2)
                    probe = tick()
                after = frame()
                if any(before[k] != after[k] for k in ('id', 'loaderId', 'url')):
                    return False
                ready = probe['result'].get('value')
                if ready == 'discarded' and reconnect and retained_public():
                    # Only a fresh inspection, never an outstanding action or an old document handle.
                    from .windows import fingerprint
                    ready = reconnect.get('navigation', {}).get(target) == fingerprint(target, after['url'])
                if ready is not True:
                    return False
            finally:
                wire.call('Target.detachFromTarget', dict(sessionId=sid), timeout=2)
        except (KeyError, OSError, RuntimeError, ValueError, TypeError):
            return False
        self._check(target)
        return not relay.dialog_sessions and not relay.private_phase

    def _exchange(self, client, payload, budget, *, job_target=None):
        """Continue the same IPC exchange during a task-owned JavaScript dialog.

        Never restart a command, extend a form lifetime, or supply a dialog answer.
        The underlying browser or host can still end a pending operation sooner.
        """
        start = time.monotonic()
        deadline = start + budget
        next_probe = start + 2
        remaining = self.dialog_wait
        if isinstance(client, FixedClient):
            # Serialize only the bounded send with Pause/Stop, not the page's reply.
            with self.dispatch():
                client.send(payload, timeout=min(0.25, budget))
            payload = None
        while True:
            try:
                # A one-shot CLI starts its pipe exchange under the same gate.
                # Subsequent polls can only finish the original, already-started request.
                with self.dispatch() if payload is not None else nullcontext():
                    return client.communicate(payload, timeout=min(0.25, deadline - start))[0]
            except subprocess.TimeoutExpired:
                # communicate resumes its original pipe I/O. Never pass input twice.
                payload = None
                now = time.monotonic()
                if self.relay.dialog_sessions and not self.aborted.is_set():
                    extra = min(remaining, now - start)
                    deadline += extra
                    remaining -= extra
                if now >= deadline or self.aborted.is_set():
                    raise
                if job_target and now >= next_probe and not self.relay.dialog_sessions:
                    # Keep the original package call in flight. A slow job or model
                    # alone is not evidence that Chrome needs a visible window.
                    self._probe_job_window(client, job_target)
                    now = time.monotonic()
                    next_probe = now + 2
                start = now

    def _probe_job_window(self, client, target):
        relay = self.relay
        if (client.poll() is not None or target != self.target or not relay.window_key or relay.closed or relay.disconnected
                or relay.private_phase or relay.private_residue or target not in relay.owned_pages):
            return
        try:
            info = relay.wire.call('Browser.getWindowForTarget', {'targetId': target}, timeout=1)
            if info['windowId'] == relay.main_window and info['bounds']['windowState'] == 'minimized':
                self.resumable(target, job=client)
        except (OSError, RuntimeError, KeyError):
            # Only the in-flight CLI can report the outcome of this operation.
            return

    def _fixed_call(self, request, target, new):
        with self._state:
            if self.aborted.is_set():
                raise EngineError('engine_lost')
            if self.fixed is None:
                raise EngineError('engine_lost')
            self._client = self.fixed.process
        try:
            response = self._exchange(self.fixed, request.encode(), self.timeout)
            reply = json.loads(response)
            if (
                not isinstance(reply, dict)
                or not isinstance(reply.get('target'), str)
                or not isinstance(reply.get('state'), dict)
                or (not new and reply['target'] != target)
            ):
                raise ValueError('invalid_reply')
        except DispatchRefused:
            raise
        except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired):
            self.aborted.set()
            self.fixed.close()
            raise EngineError('outcome_unknown') from None
        except BaseException:
            self.aborted.set()
            self.fixed.close()
            raise
        finally:
            with self._state:
                self._client = None
        self._check(reply['target'])
        self.target = reply['target']
        return reply

    def _call(self, operation, *, target=None, **params):
        # Only the one-shot CLI receives user scripts, not the persistent worker.
        with self.lock:
            if self.proc is None:
                raise EngineError('engine_lost')
            if self.relay.dialog_sessions:
                # JavaScript is suspended. A read is not harmless: it can exhaust the
                # command timeout and incorrectly poison the only writer.
                raise EngineError('dialog_pending')
            target = target or self.target
            before = self._check(target, selecting=operation == 'inspect' and target != self.target)
            spec = params.get('spec') or {}
            if operation != 'ui' or spec.get('mode') in ('act', 'proof', 'dialog') or spec.get('press'):
                # Guard again at dispatch: the browser may have opened a native
                # choice since a DOM locator was resolved. Never select around it.
                interruption = self.surface.check(self.target)
                if not interruption and target != self.target:
                    # A refused selection must not bind a hold to a tab we never selected.
                    interruption = NativeSurface(self.relay).check(target)
                if interruption:
                    raise EngineError(interruption)
                if self.relay.dialog_sessions:
                    raise EngineError('dialog_pending')
            request = json.dumps(dict(operation=operation, target=target, **params), allow_nan=False)
            if operation != 'cli' and len(request) > 65536:
                raise EngineError('request_too_large')
            if operation not in ('installed', 'cli'):
                return self._fixed_call(request, target, operation == 'new')
            # Installed programs run in a short-lived CLI on the same verified socket.
            if operation == 'cli':
                self.relay.cli_closed.clear()
            source = 'import json\nrequest = json.loads(' + repr(request) + ')\n' + _CLIENT
            with self._state:
                if self.aborted.is_set():
                    raise EngineError('engine_lost')
                client = self._client = subprocess.Popen(
                    [self.python, '-I', '-B', '-c', self._entry],
                    env=self.env,
                    cwd=self.root,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                )
            try:
                if operation == 'installed' and params['payload']['mode'] in ('monitor', 'automation'):
                    output = self._exchange(client, source.encode(), 180, job_target=target)
                else:
                    output = self._exchange(client, source.encode(), 180 if operation == 'installed' else self.timeout)
            except DispatchRefused:
                if client.poll() is None:
                    client.kill()
                client.communicate()
                raise
            except subprocess.TimeoutExpired:
                client.kill()
                client.communicate()
                self.aborted.set()
                raise EngineError('outcome_unknown') from None
            except BaseException:
                self.aborted.set()
                if client.poll() is None:
                    client.kill()
                client.communicate()
                raise
            finally:
                with self._state:
                    self._client = None
            if self.aborted.is_set() or client.returncode or (operation != 'cli' and len(output) > 1024 * 1024):
                raise EngineError('outcome_unknown')
            try:
                result = json.loads(output.rsplit(b'OC_RESULT:', 1)[1])
                if not isinstance(result, dict) or 'target' not in result:
                    raise ValueError
            except (ValueError, IndexError):
                raise EngineError('invalid_engine_reply') from None
            state = result['state']
            call = params.get('call', {})
            closing = set()
            if call.get('helper') == 'close_tab' and state.get('status') == 'dispatched':
                args = call.get('args', [])
                requested = args[0] if args else call.get('kwargs', {}).get('target')
                if isinstance(requested, dict):
                    requested = requested.get('targetId') or requested.get('target_id')
                if state.get('output') == (requested or target) and state['output'] in before:
                    closing.add(state['output'])
            elif 'code' in call:
                # A script has arbitrary stdout. Only the relay knows which closes Chrome accepted.
                closing = before.intersection(self.relay.cli_closed)
            live = self._check(result['target'], closing=closing)
            closed = closing - live
            if 'code' in call:
                # A script can create more than one tab. Only claim tabs attached by the CLI.
                state['opened'] = list((live - before).intersection(state.pop('attached', ())))
                if closed:
                    state['closed_targets'] = sorted(closed)
            if closed and (call.get('helper') == 'close_tab' or result['target'] in closed):
                state['status'] = 'tab_closed'
            elif call.get('helper') == 'close_tab' and state.get('status') == 'dispatched':
                state['status'] = 'unconfirmed'
            self.target = result['target']
            return result

    @staticmethod
    def validate_navigation(url):
        from urllib.parse import urlsplit

        if not isinstance(url, str):
            raise EngineError('invalid_navigation')
        parsed = urlsplit(url)
        if (
            (not local_page(url) and (parsed.scheme not in ('http', 'https') or not parsed.hostname))
            or parsed.username is not None
            or any(ord(ch) <= 32 or ch == '\\' for ch in url)
        ):
            raise EngineError('invalid_navigation')

    def navigate(self, url, *, new=False):
        self.validate_navigation(url)
        return self._call('new' if new else 'open', url=url)

    def ui(self, spec):
        if self.relay.dialog_sessions:
            return {'status': 'dialog_pending'}
        return self._call('ui', spec=spec)['state']

    def inspect(self, target=None):
        with self._window_access(opening=False):
            return self._call('inspect', target=target)

    def read_page(self, page, area):
        frame = page['frame'].partition(':')[2]
        return dict(self.ui(dict(mode='read', page=page, frame=frame, area=area)), route='dom')

    def upstream(self, page, call, *, preflight=None):
        return self._call('cli', page=page, call=call, preflight=preflight)['state']

    def close(self):
        self.aborted.set()
        with self._state:
            if self._client and self._client.poll() is None:
                self._client.terminate()
        with self.lock:
            if self.fixed is not None:
                self.fixed.close()
                self.fixed = None
            # BH_OWNER_PID binds transport lifetime to that CLI, including on crash.
            if self._tmp:
                self._tmp.cleanup()
                self._tmp = None

    def __exit__(self, *exc):
        self.close()


# Existing import name for consumers of the process boundary, not a second executor.
Harness = BrowserUse

_CLIENT = (
    ACTIONS
    + """
if request['operation']=='cli':
    target=request['target']
    switch_tab(target)
    if current_tab()['targetId'] != target:
        raise RuntimeError('wrong task')
    # The page may have changed while this CLI process started, even without a navigation.
    preflight=request.get('preflight')
    check=dict(status='page',page=None)
    if request['page'] is not None:
        query=preflight or {'mode':'page'}
        if request['page'].get('form'):
            query=dict(query,browse=True)
        check=js(_OC_QUERY + '(' + json.dumps(query) + ')')
    if preflight and check.get('status') != 'page':
        reply=dict(target=target,state=dict(check,not_dispatched=True))
    elif check.get('status') != 'page' or check['page'] != request['page']:
        reply=dict(target=target,state={'status':'document_changed','not_dispatched':True})
    elif 'code' in request['call']:
        # This executes inside the upstream CLI, on its existing tab and helper namespace.
        # A parse failure cannot have sent any action. A runtime error can.
        try:
            program=compile(request['call']['code'], '<browser-use>', 'exec')
        except SyntaxError as error:
            reply=dict(target=target,state=dict(status='cli_syntax_error',line=error.lineno,
                                                offset=error.offset,not_dispatched=True))
        else:
            import contextlib, io
            stream=io.StringIO()
            with contextlib.redirect_stdout(stream):
                exec(program, globals().copy())
            attached=[t['targetId'] for t in list_tabs() if t['owner']=='you']
            if attached:
                try:
                    target=current_tab()['targetId']
                except RuntimeError:
                    # A script may have closed the tab it switched to. Do not request a new one.
                    pass
            reply=dict(target=target,state=dict(status='dispatched',output=stream.getvalue(),attached=attached))
    else:
        call=request['call']
        helper=globals().get(call['helper'])
        if not _oc_public_helper(call['helper']):
            reply=dict(target=target,state={'status':'helper_unavailable'})
        else:
            # Only a binding failure proves the CLI helper never started.
            args,kwargs=call.get('args',[]),call.get('kwargs',{})
            signature=_oc_signature(helper)
            try:
                if preflight and preflight.get('control'):
                    # Bind a named package control in this dispatch only, never from a prior snapshot.
                    first=next(iter(signature.parameters),None) if signature else None
                    if call['helper']=='click_at_xy' and check.get('point'):
                        args=[*check['point'],*args]
                    elif check.get('selector') and (first=='selector' or
                            (first=='target' and call['helper']=='upload_file')):
                        args=[check['selector'],*args]
                    else:
                        raise TypeError
                if signature is not None:
                    signature.bind(*args,**kwargs)
            except TypeError:
                reply=dict(target=target,state={'status':'helper_arguments_mismatch',
                                                'output':call['helper']+str(signature)})
            else:
                value=helper(*args,**kwargs)
                if call['helper']=='new_tab':
                    target=value
                elif call['helper']=='switch_tab':
                    target=current_tab()['targetId']
                if isinstance(value,(bytes,bytearray,memoryview)):
                    import base64 as _oc_base64
                    value=dict(encoding='base64',data=_oc_base64.b64encode(value).decode('ascii'))
                elif hasattr(value,'__fspath__'):
                    value=str(value)
                reply=dict(target=target,state={'status':'dispatched','output':value})
elif request['operation']=='installed':
    import sys
    target=request['target']
    switch_tab(target)
    if current_tab()['targetId'] != target:
        raise RuntimeError('wrong task')
    sys.path.insert(0,request['module_root'])
    from original_engine.job_worker import run as installed
    reply=dict(target=target,state=installed(request['payload'],globals()))
else:
    reply=_oc_step(request)
print('OC_RESULT:' + json.dumps(reply))
"""
)
