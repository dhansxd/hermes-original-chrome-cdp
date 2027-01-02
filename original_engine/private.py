"""HTTP helpers for the Telegram Live Browser listener."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_INPUT_BYTES = 49152


class _PrivateHTTPServer(ThreadingHTTPServer):
    def handle_error(self, *args):
        # A disconnect must not send request details or tracebacks to host logs.
        return


class _Handler(BaseHTTPRequestHandler):
    _input_keys = {'action', 'value'}

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        # BaseHTTPRequestHandler includes attacker-controlled syntax in error pages.
        self.close_connection = True
        self._reply(code)

    def _input(self):
        def unique(pairs):
            result = dict(pairs)
            if len(pairs) != len(result):
                raise ValueError('duplicate')
            return result

        length = self.headers['Content-Length']
        if not length.isascii() or not length.isdecimal() or not 0 < int(length) <= MAX_INPUT_BYTES:
            raise ValueError('size')
        data = self.rfile.read(int(length))
        if len(data) != int(length):
            raise ValueError('short')
        body = json.loads(data.decode('utf8'), object_pairs_hook=unique)
        if (
            not isinstance(body, dict)
            or set(body) - self._input_keys
            or not isinstance(body.get('action'), str)
        ):
            raise ValueError('envelope')
        return body

    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def _reply(self, status, body='', nonce=None):
        data = body.encode()
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8' if nonce else 'text/plain')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header(
            'Content-Security-Policy',
            "default-src 'none'; frame-ancestors 'none'; form-action 'none'; "
            f"base-uri 'none'; connect-src 'self'; script-src 'nonce-{nonce or 'none'}'; "
            f"style-src 'nonce-{nonce or 'none'}'",
        )
        self.end_headers()
        self.wfile.write(data)
