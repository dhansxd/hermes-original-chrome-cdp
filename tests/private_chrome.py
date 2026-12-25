"""Synthetic markers only, single-use TLS certificate on a disposable loopback site."""

import base64
import datetime
import hashlib
import ipaddress
import json
import secrets
import ssl
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed

from isolated_chrome import Handler, browser, server
from original_engine.task import Identity, Task
from original_engine.distribution import Distribution
from original_engine.private_session import prompt
from original_engine.harness import EngineError


@contextmanager
def local_tls(*, export=None):
    with TemporaryDirectory() as tmp:
        secret = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'localhost')])
        now = datetime.datetime.now(datetime.UTC)
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(secret.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(minutes=1))
            .not_valid_after(now + datetime.timedelta(hours=1))
            .add_extension(
                x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),
                critical=False,
            )
            .sign(secret, hashes.SHA256())
        )
        pem = Path(tmp) / 'ephemeral.pem'
        pem.write_bytes(
            cert.public_bytes(serialization.Encoding.PEM)
            + secret.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
        )
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(pem)
        if export is not None:
            export.write_bytes(pem.read_bytes())
            export.chmod(0o600)
        pem.unlink()
        public = secret.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        yield ctx, base64.b64encode(hashlib.sha256(public).digest()).decode()


class Page(Handler):
    def do_GET(self):
        body = b"""<!doctype html><title>Private lab</title>
        <form method=post>
        <input type=password aria-label="Document passphrase">
        <input type=password aria-label="New" autocomplete="new-password">
        <input type=password aria-label="Confirm" autocomplete="new-password">
        <input type=text aria-label="Code" autocomplete="one-time-code">
        <input type=password aria-label="Duplicate"><input type=password aria-label="Duplicate">
        </form>"""
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as data,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Page, tls=tls) as url,
    ):
        root = Path(data).resolve()
        with lab.task() as relay:
            task = Task(Identity(root, 'owner', 'private', 'local', 'Default'), python, relay)
            marker = secrets.token_urlsafe(21)

            def present(request):
                assert (
                    relay.private_phase
                    and (task.engine.proc is None or task.engine.proc.poll() is not None)
                    and not relay.clients
                )
                try:
                    with connect(relay.url, proxy=None) as ws:
                        ws.recv(timeout=1)
                except ConnectionClosed:
                    pass
                else:
                    raise AssertionError('Relay accepted a public client')
                assert request.receive('other', 'use', marker) == 'not_authorized'
                assert request.receive('owner', 'use', marker) == 'used'
                assert request.receive('owner', 'use', marker) == 'inactive'

            def verify(count):
                # No content is read back, only how many fields the page considers populated.
                sid = lab.control.call(
                    'Target.attachToTarget', dict(targetId=task.engine.target, flatten=True)
                )['sessionId']
                try:
                    value = lab.control.call(
                        'Runtime.evaluate',
                        dict(
                            expression="Array.from(document.querySelectorAll('input')).filter(i=>i.value.length>0).length",
                            returnByValue=True,
                        ),
                        sid,
                    )['result']['value']
                    assert value == count
                finally:
                    lab.control.call('Target.detachFromTarget', dict(sessionId=sid))

            try:
                base = dict(origin=url, purpose='document', kind='passphrase', field='Document passphrase')
                for spec, n in [
                    (base, 1),
                    (dict(origin=url, purpose='verification', kind='otp', field='Code'), 1),
                    (
                        dict(
                            origin=url, purpose='signup', kind='password', field='New', confirmation='Confirm'
                        ),
                        2,
                    ),
                ]:
                    task.perform('open', url=url)
                    result = prompt(task, 'owner', spec, present)
                    assert result['status'] == 'filled' and result['site_result'] == 'not_verified'
                    assert marker not in json.dumps(result)
                    verify(n)
                    if spec == base:
                        result = prompt(
                            task,
                            'owner',
                            dict(origin=url, purpose='verification', kind='otp', field='Code'),
                            present,
                        )
                        assert result['status'] == 'filled'
                        verify(2)
                for kind, purpose in [
                    ('pin', 'document'),
                    ('password', 'document'),
                    ('api_key', 'settings'),
                    ('token', 'settings'),
                ]:
                    task.perform('open', url=url)
                    marker = secrets.token_urlsafe(21)
                    outcome = prompt(task, 'owner', dict(base, kind=kind, purpose=purpose), present)
                    assert outcome['status'] == 'filled' and marker not in json.dumps(outcome)
                    verify(1)
                    assert not any(marker.encode() in f.read_bytes() for f in root.rglob('*') if f.is_file())
                for bad in [dict(base, field='Duplicate'), dict(base, origin='https://other.example')]:
                    task.perform('open', url=url)
                    try:
                        prompt(task, 'owner', bad, present)
                    except EngineError as exc:
                        assert str(exc) == 'private_field_unavailable'
                    else:
                        raise AssertionError('Unexpected field fallback')
                    verify(0)
                task.perform('open', url=url)

                def stale(request):
                    lab.control.call('Target.closeTarget', dict(targetId=task.engine.target))
                    assert request.receive('owner', 'use', marker) in ('destination_changed', 'unconfirmed')

                assert not prompt(task, 'owner', base, stale)['success']
                assert all(marker.encode() not in p.read_bytes() for p in root.rglob('*') if p.is_file())
            finally:
                task.stop()
        with lab.task() as relay:
            cancelled = Task(Identity(root, 'owner', 'cancelled', 'local', 'Default'), python, relay)
            try:
                cancelled.perform('open', url=url)
                callbacks = []

                def cancel(request):
                    callbacks.append(request)
                    return request.receive('owner', 'cancel')

                assert prompt(cancelled, 'owner', base, cancel)['status'] == 'cancelled'
                assert callbacks[0].receive('owner', 'use', marker) == 'inactive'
                assert cancelled.phase == 'unconfirmed'
                try:
                    cancelled.perform('open', url=url)
                except EngineError as e:
                    assert str(e) == 'task_unconfirmed'
                else:
                    raise AssertionError('action after cancellation')
            finally:
                cancelled.stop()
        print(
            json.dumps(
                dict(
                    https=True,
                    private_relay=True,
                    document=True,
                    code=True,
                    signup_confirmed_fields=2,
                    ambiguous_denied=True,
                    origin_denied=True,
                    closed_target_denied=True,
                    workspace_markers=0,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
