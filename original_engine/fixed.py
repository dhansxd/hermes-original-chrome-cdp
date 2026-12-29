"""A single task's bounded data channel to the official Browser Use CLI.

The CLI reads one static program. Later requests are data, not executable text.
No listening socket, global registry, shared workspace, or reconnect-on-error.
"""

import socket
import subprocess
import tempfile
import time

from .dom import DOM


class FixedClient:
    LIMIT = 1024 * 1024

    def __init__(self, argv, root, env):
        self.channel, child = socket.socketpair()
        self.sequence = 0
        self.buffer = bytearray()
        try:
            with child, tempfile.TemporaryFile(dir=root) as program:
                program.write(_PROGRAM.encode())
                program.seek(0)
                self.process = subprocess.Popen(
                    argv,
                    stdin=program,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    pass_fds=(child.fileno(),),
                    cwd=root,
                    env=dict(env, OC_COMMAND_PIPE=str(child.fileno())),
                )
        except BaseException:
            self.channel.close()
            raise

    def wait_ready(self, timeout):
        # The CLI executes our program only after its own connection setup succeeds.
        self.channel.settimeout(timeout)
        return self.channel.recv(1) == b'R'

    def send(self, payload, *, timeout):
        self.sequence += 1
        self.channel.settimeout(timeout)
        self.channel.sendall(str(self.sequence).encode() + b'\t' + payload + b'\n')

    def communicate(self, payload, *, timeout):
        # Same timeout/resume contract as Popen.communicate for BrowserUse._exchange.
        # An interrupted send is terminal: no retries of partially dispatched actions.
        deadline = time.monotonic() + timeout
        if payload is not None:
            self.send(payload, timeout=timeout)
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise subprocess.TimeoutExpired('task', timeout)
            self.channel.settimeout(left)
            try:
                part = self.channel.recv(65536)
            except TimeoutError:
                raise subprocess.TimeoutExpired('task', timeout) from None
            if not part or len(self.buffer) + len(part) > self.LIMIT:
                raise ValueError('invalid_reply')
            self.buffer.extend(part)
            if b'\n' in part:
                line = bytes(self.buffer)
                self.buffer.clear()
                prefix, sep, body = line.partition(b'\t')
                if (
                    not sep
                    or prefix != str(self.sequence).encode()
                    or not line.endswith(b'\n')
                    or line.count(b'\n') != 1
                ):
                    raise ValueError('invalid_reply')
                return body, None

    def close(self):
        self.channel.close()
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()


ACTIONS = (
    '_OC_QUERY = '
    + repr(DOM)
    + '\n'
    + """
_oc_captcha_presence = {}

# Discovery hints only. Explicit labels remain supported by private_input.
_oc_fields = [('password', label) for label in (
    'Password', 'Current password', 'New password', 'Confirm password',
    'Sandi', 'Kata sandi', 'Sandi baru', 'Konfirmasi sandi',
)] + [('otp', label) for label in ('OTP', 'Verification code', 'One-time code', 'Kode verifikasi')]

def _oc_summary(state):
    indices = state.pop('private_fields', None)
    reason = state.pop('private_form', None)
    if state.get('interruption') == 'private_or_verification' and isinstance(indices, list):
        found = {}
        for entry in indices:
            if not isinstance(entry, list) or len(entry) != 2:
                continue
            index, purpose = entry
            if type(index) is not int or not 0 <= index < len(_oc_fields):
                continue
            kind, label = _oc_fields[index]
            if purpose not in (('verification',) if kind == 'otp' else (None, 'login', 'signup')):
                continue
            hint = dict(kind=kind, field=label)
            if purpose:
                hint['purpose'] = purpose
            found[index] = hint
        state['private_fields'] = [found[i] for i in sorted(found)]
        if not found and reason in ('post_required', 'wrong_origin'):
            state['private_form'] = reason
    return state

def _oc_step(request):
    operation = request['operation']
    if operation == 'captcha_status':
        # Inspect the initiating tab in place, never switch to a supplied ID.
        import sys
        sys.path.insert(0, request['module_root'])
        try:
            from original_engine.verification import observe_captcha
        finally:
            sys.path.pop(0)
        target = request['target']
        try:
            state = observe_captcha(js, current_tab, target, wait_for_change=request['wait_for_change'],
                                    history=_oc_captcha_presence)
        except (ValueError, RuntimeError, TypeError, KeyError):
            _oc_captcha_presence.pop(target, None)
            # A stale read must not terminate the sole writer or imply a clear page.
            state = {'error': 'captcha_observation_incomplete'}
        return dict(target=target, state=state)
    if operation not in ('open','new','inspect','ui'):
        raise ValueError('invalid operation')
    target = request['target']
    switch_tab(target)
    if current_tab()['targetId'] != target:
        raise RuntimeError('wrong task')
    if operation == 'new':
        target = new_tab()
    if operation in ('new', 'open'):
        nav = goto_url(request['url'])
        if nav.get('errorText') or nav.get('isDownload'):
            raise RuntimeError('navigation not confirmed')
        wait_for_load()
    if current_tab()['targetId'] != target:
        raise RuntimeError('target changed')
    if operation == 'ui' and request['spec'].get('mode') == 'act':
        spec = request['spec']
        if spec.get('role') == 'button' and spec.get('effect') == 'navigate' and not spec.get('frame'):
            # Same CLI evaluation and final DOM checks as js(), with activation
            # for the actual navigation click only. Never replay on an exception.
            reply = cdp('Runtime.evaluate', expression=_OC_QUERY + '(' + json.dumps(spec) + ')',
                        returnByValue=True, awaitPromise=True, userGesture=True)
            if 'exceptionDetails' in reply or not isinstance(reply.get('result', {}).get('value'), dict):
                raise RuntimeError('navigation outcome unknown')
            return dict(target=target, state=reply['result']['value'])
    if operation == 'ui':
        state = js(_OC_QUERY + '(' + json.dumps(request['spec']) + ')')
        spec = request['spec']
        if spec.get('mode') == 'passkey_prompt' and spec.get('press') and state.get('status') == 'ready':
            if (current_tab()['targetId'] != target or
                    any(state[k] != spec[k] for k in ('document', 'x', 'y'))):
                return dict(target=target, state={'status': 'state_changed'})
            click_at_xy(state['x'], state['y'])
            state = {'status': 'dispatched'}
    else:
        state = _oc_summary(js(_OC_QUERY + "({mode:'summary',labels:" + json.dumps(_oc_fields) + "})"))
    return dict(target=target, state=state)

def _oc_public_helper(name):
    # Include CLI overrides and agent_helpers.py, regardless of their defining module.
    helper=globals().get(name)
    return not name.startswith('_') and callable(helper) and getattr(helper, '__module__', None)!='builtins'

def _oc_signature(helper):
    import inspect
    try:
        return inspect.signature(helper)
    except (TypeError, ValueError):
        return None

def _oc_helper_info():
    names=sorted(name for name in globals() if _oc_public_helper(name))
    parameters={}
    for name in names:
        sig=_oc_signature(globals()[name])
        if sig is not None and sig.parameters:
            parameters[name]=str(sig)
    return dict(cli_helpers=names,cli_parameters=parameters)
"""
)

_PROGRAM = (
    ACTIONS
    + r"""
import json, os, socket
def _oc_loop():
    with socket.socket(fileno=int(os.environ.pop('OC_COMMAND_PIPE'))) as channel:
        channel.set_inheritable(False)
        if not any(b['current'] and b['name']==os.environ['BU_NAME'] and b['kind']=='cdp'
                   for b in list_browsers()):
            return
        channel.sendall(b'R')
        with channel.makefile('rb') as pipe:
            sequence = 0
            while True:
                line=pipe.readline(65600)
                if not line:
                    return
                seq,sep,data=line.partition(b'\t')
                sequence+=1
                if not sep or not line.endswith(b'\n') or seq!=str(sequence).encode() or len(data)>65537:
                    return
                # Emptying the stack between calls also avoids retaining prior page results.
                request=json.loads(data)
                reply=_oc_step(request)
                if request['operation']=='ui' and request['spec'].get('cli_helpers'):
                    reply['state'].update(_oc_helper_info())
                channel.sendall(seq+b'\t'+json.dumps(reply,allow_nan=False).encode()+b'\n')
                del line, data, request, reply
_oc_loop()
"""
)
