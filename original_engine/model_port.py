"""Transient, task-specific auxiliary model port. Never serialized into launcher files."""

import json
import secrets
import socket
import threading
import time
from contextlib import contextmanager


class ModelPort:
    def __init__(self, owner, fields, complete, active, *, ttl=120, clock=time.monotonic):
        self.owner = owner
        self.fields = frozenset(fields)
        self.complete = complete
        self.active = active
        self.clock = clock
        self.deadline = clock() + min(ttl, 120)
        self.nonce = secrets.token_hex(24)
        self.closed = threading.Event()
        self.lock = threading.Lock()

    def valid(self):
        return not self.closed.is_set() and self.deadline > self.clock() and self.active()

    def process(self, item):
        with self.lock:
            if (
                not self.valid()
                or not isinstance(item, dict)
                or item.get('owner') != self.owner
                or item.get('nonce') != self.nonce
            ):
                return {'status': 'invalid_ticket'}
            self.nonce = secrets.token_hex(24)
            data = item.get('data')
            instructions = item.get('instructions')
            if (
                not isinstance(data, dict)
                or not data
                or not data.keys() <= self.fields
                or not isinstance(instructions, str)
                or not instructions.strip()
                or len(instructions) > 8192
                or not all(isinstance(v, (str, int, float, bool))
                           or (isinstance(v, list) and all(isinstance(text, str) for text in v))
                           for v in data.values())
            ):
                return {'status': 'invalid_step'}
            try:
                answer = self.complete(
                    [
                        dict(role='system', content=instructions),
                        dict(role='user', content=json.dumps(data, allow_nan=False)),
                    ]
                )
            except Exception:
                return {'status': 'model_unavailable'}
            if not self.valid() or not isinstance(answer, str) or not answer.strip() or len(answer) > 16384:
                return {'status': 'model_unavailable'}
            return {'status': 'completed', 'text': answer, 'next': self.nonce}

    @contextmanager
    def listen(self, root):
        address = str(root / 'model.sock')
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(address)
            listener.listen(1)
            listener.settimeout(0.1)

            def serve():
                while not self.closed.is_set():
                    try:
                        conn, _ = listener.accept()
                        with conn, conn.makefile('rb') as reader:
                            conn.settimeout(2)
                            result = self.process(json.loads(reader.readline(65536)))
                            conn.sendall(json.dumps(result).encode() + b'\n')
                    except (TimeoutError, ValueError, OSError, RuntimeError):
                        continue

            thread = threading.Thread(target=serve, daemon=True)
            thread.start()
            try:
                yield dict(address=address, owner=self.owner, nonce=self.nonce)
            finally:
                self.closed.set()
                thread.join(0.3)
                import os

                os.unlink(address)


def complete(port, instructions, data):
    if not port:
        raise RuntimeError('model_unavailable')
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(120)
        conn.connect(port['address'])
        wire = dict(owner=port['owner'], nonce=port.pop('nonce', None), instructions=instructions, data=data)
        request = json.dumps(wire, allow_nan=False).encode()
        if len(request) >= 65535:
            raise RuntimeError('model_input_too_large')
        conn.sendall(request + b'\n')
        with conn.makefile('rb') as reader:
            response = json.loads(reader.readline(131072))
    if response.get('status') != 'completed':
        raise RuntimeError('model_unavailable')
    port['nonce'] = response['next']
    return response['text']
