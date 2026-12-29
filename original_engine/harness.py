"""Official Browser Use CLI process boundary, scoped to one Site Extensions relay."""

import json
import os
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import time
from contextlib import nullcontext
from pathlib import Path

from .fixed import ACTIONS, FixedClient
from .native_surface import NativeSurface


def chrome_page(url):
    """Chrome WebUI or an installed extension, not an HTTP site package."""
    return bool(re.fullmatch(r'(?:chrome://[a-z0-9-]+|chrome-extension://[a-p]{32})(?:[/?#][^\s\\]*)?', url))


class EngineError(RuntimeError):
    """Errors crossing the adapter carry a status only, never page or process output."""


class SelectionRejected(EngineError):
    """No command dispatched; the prior tab is still in the owned inventory."""


class DispatchRefused(EngineError):
    """A hold won the race with the first IPC write. The payload was never sent."""


def _environment(root, endpoint, owner):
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
        BH_AGENT_WORKSPACE=str(root),
        BH_REQUIRE_EXISTING_DAEMON='1',
        BH_RECORD='0',
        BH_UPDATE_CHECK='0',
        BH_TELEMETRY='0',
        BH_TAB_MARKER='0',
        ANONYMIZED_TELEMETRY='false',
        DO_NOT_TRACK='1',
        NO_PROXY='127.0.0.1,localhost',
    )


class BrowserUse:
    """One upstream CLI and its CDP transport per task. No global daemon registry."""

    _entry = 'from browser_use.cli import main; raise SystemExit(main())'

    def __init__(self, python, relay, *, timeout=30, dialog_wait=600):
        self.python = Path(python)
        if not self.python.is_absolute() or not self.python.is_file():
            raise EngineError('engine_not_installed')
        self.relay = relay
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
        self._transport = None
        self._tmp = None
        self.name = 'oc-' + secrets.token_hex(10)
        self.target = None

    def replacement(self, target):
        fresh = type(self)(self.python, self.relay, timeout=self.timeout, dialog_wait=self.dialog_wait)
        fresh.target = target
        fresh.surface = self.surface
        fresh.dispatch = self.dispatch
        return fresh

    def __enter__(self):
        with self.lock:
            if getattr(self.relay, 'private_residue', False) is True:
                raise EngineError('private_pending')
            if self.aborted.is_set() or self.proc is not None:
                raise EngineError('invalid_engine_lifecycle')
            self.relay._start()
            self.target = self.target or self.relay.initial_target or self.relay.kept_target
            if not self.target:
                raise EngineError('no_verified_target')
            # A long workspace path exceeds the macOS Unix socket limit.
            self._tmp = tempfile.TemporaryDirectory(prefix='oc-', dir='/tmp')
            self.root = Path(self._tmp.name).resolve()
            try:
                self.env = _environment(self.root, self.relay.url, self.name)
                # Only the initial CLI process may start its own transport. The explicit
                # WebSocket selects CDP; all later CLI invocations require this daemon.
                boot = ("import os; os.environ['BH_OWNER_PID']=str(os.getpid()); "
                        "os.environ.pop('BH_REQUIRE_EXISTING_DAEMON'); " + self._entry)
                self.fixed = FixedClient([self.python, '-I', '-B', '-c', boot], self.root, self.env)
                self.proc = self.fixed.process
                until = time.monotonic() + self.timeout
                while not self._owns_socket():
                    if self.aborted.is_set() or self.proc.poll() is not None or time.monotonic() >= until:
                        raise EngineError('engine_not_ready')
                    time.sleep(0.03)
                return self
            except BaseException:
                self.close()
                raise

    def _owns_socket(self):
        if self.proc.poll() is not None:
            return False
        try:
            with socket.socket(socket.AF_UNIX) as channel:
                channel.settimeout(0.5)
                channel.connect(str(self.root / f'bu-{self.name}.sock'))
                channel.sendall((json.dumps(dict(meta='ping', owner=self.name)) + '\n').encode())
                with channel.makefile('rb') as msg:
                    reply = json.loads(msg.readline(8192))
            pid = reply.get('pid')
            if (reply.get('pong') is not True or type(pid) is not int or pid <= 1
                    or reply.get('browser_kind') != 'cdp' or reply.get('active')):
                return False
            if self._transport is None:
                import psutil
                try:
                    child = psutil.Process(pid)
                    if child.ppid() != self.proc.pid:
                        return False
                    self._transport = child
                except psutil.Error:
                    return False
            return self._transport.pid == pid and self._transport.is_running()
        except (OSError, ValueError, AttributeError):
            return False

    def _check(self, target, *, selecting=False):
        # A detached task may still validate its owned target after a private step.
        if (
            self.aborted.is_set()
            or (self.fixed is not None and self.fixed.process.poll() is not None)
            or (self.proc is not None and not self._owns_socket())
        ):
            raise EngineError('engine_lost')
        if self.relay.closed or self.relay.disconnected:
            raise EngineError('relay_lost')
        self.relay.check_device()
        try:
            pages = self.relay._inventory()
        except Exception:
            raise EngineError('relay_lost') from None
        if not any(page['targetId'] == target and page['type'] == 'page' for page in pages):
            if selecting and any(p['type'] == 'page' and p['targetId'] == self.target for p in pages):
                # Same public refusal for missing and out-of-scope IDs. No fallback to another tab.
                raise SelectionRejected('target_lost')
            raise EngineError('target_lost')

    def resumable(self, target, *, reconnect=None):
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
                    before['url'].startswith(('https://', 'http://')) or chrome_page(before['url'])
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
                        self===top && location.origin!=='null' && (document.wasDiscarded?'discarded':true)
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

    def _exchange(self, client, payload, budget):
        """Continue the same IPC exchange during a task-owned JavaScript dialog.

        Never restart a command, extend a form lifetime, or supply a dialog answer.
        The underlying browser or host can still end a pending operation sooner.
        """
        start = time.monotonic()
        deadline = start + budget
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
                start = now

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
        # Only internal verbs. No Python or JS supplied by the host/user.
        with self.lock:
            if self.proc is None:
                raise EngineError('engine_lost')
            if self.relay.dialog_sessions:
                # JavaScript is suspended. A read is not harmless: it can exhaust the
                # command timeout and incorrectly poison the only writer.
                raise EngineError('dialog_pending')
            target = target or self.target
            self._check(target, selecting=operation == 'inspect' and target != self.target)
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
                output = self._exchange(
                    client, source.encode(), 180 if operation == 'installed' else self.timeout
                )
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
            try:
                self._check(result['target'])
            except EngineError as exc:
                # Only close_tab expects the selected target to disappear.
                if not (str(exc) == 'target_lost' and operation == 'cli'
                        and params['call']['helper'] == 'close_tab' and result['target'] == target
                        and result.get('state') == dict(status='dispatched', output=target)
                        and target not in self.relay.owned_pages):
                    raise
                result['state']['status'] = 'tab_closed'
            self.target = result['target']
            return result

    @staticmethod
    def validate_navigation(url):
        from urllib.parse import urlsplit

        if not isinstance(url, str):
            raise EngineError('invalid_navigation')
        parsed = urlsplit(url)
        if (
            (parsed.scheme not in ('http', 'https') and not chrome_page(url))
            or not parsed.hostname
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
        return self._call('inspect', target=target)

    def read_page(self, page, area):
        return dict(self.ui(dict(mode='read', page=page, frame='', area=area)), route='dom')

    def upstream(self, page, call, *, preflight=None):
        return self._call('cli', page=page, call=call, preflight=preflight)['state']

    def captcha_status(self, target, *, wait_for_change):
        return self._call(
            'captcha_status',
            target=target,
            module_root=str(Path(__file__).resolve().parents[1]),
            wait_for_change=wait_for_change,
        )

    def close(self):
        self.aborted.set()
        with self._state:
            if self._client and self._client.poll() is None:
                self._client.terminate()
        with self.lock:
            if self.fixed is not None:
                self.fixed.close()
                self.fixed = None
            if self._transport is not None:
                import psutil
                try:
                    # Verified CLI child only. Never signal a PID read from a file.
                    self._transport.terminate()
                    try:
                        self._transport.wait(3)
                    except psutil.TimeoutExpired:
                        self._transport.kill()
                        self._transport.wait(3)
                except psutil.NoSuchProcess:
                    pass
                self._transport = None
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
    # Use the public functions provided by this CLI version. The request is
    # JSON data, never Python source, an import path or a model-built script.
    target=request['target']
    switch_tab(target)
    if current_tab()['targetId'] != target:
        raise RuntimeError('wrong task')
    # The page may have changed while this CLI process started, even without a navigation.
    preflight=request.get('preflight')
    check=js(_OC_QUERY + '(' + json.dumps(preflight or {'mode':'page'}) + ')')
    if preflight and check.get('status') != 'page':
        reply=dict(target=target,state=check)
    elif check.get('status') != 'page' or check['page'] != request['page']:
        reply=dict(target=target,state={'status':'document_changed'})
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
