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
    def __init__(self, argv, root, env):
        self.channel, child = socket.socketpair()
        self.sequence = 0
        self.pending = False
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
            if not part:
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
def _oc_step(request):
    operation = request['operation']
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
        if nav.get('isDownload'):
            return dict(target=target,state=dict(download=True))
        if nav.get('errorText'):
            return dict(target=target,state=dict(navigation_error=nav['errorText']))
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
    else:
        state = js(_OC_QUERY + "({mode:'summary'})")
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
                line=pipe.readline()
                if not line:
                    return
                seq,sep,data=line.partition(b'\t')
                sequence+=1
                if not sep or not line.endswith(b'\n') or seq!=str(sequence).encode():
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
