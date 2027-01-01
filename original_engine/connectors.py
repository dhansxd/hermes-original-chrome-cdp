"""Private adapters selected by the Hermes profile, never by page or tool code."""

from dataclasses import dataclass
from importlib.metadata import entry_points
import json
from math import isfinite
import os
import subprocess
import time

from .continuity import observe_attached, page_status, validate_proof
from .effects import NOT_DISPATCHED, effect
from .harness import EngineError
from .private_session import _protect, private_page, prompt


def private_access(args):
    """Select stores only. The existing private flow decides whether to read or save."""
    if not isinstance(args, dict):
        return
    action = args.get('action')
    if action == 'private_input':
        spec = args.get('private')
        if isinstance(spec, dict):
            if 'source' not in spec and 'fields' not in spec and 'label' in spec:
                yield spec.get('provider'), 'write'
            fields = spec.get('fields', [spec])
            if isinstance(fields, list):
                for field in fields:
                    if isinstance(field, dict) and field.get('source') == 'stored':
                        yield field.get('provider'), 'read'
    elif action == 'private_result':
        spec = args.get('result')
        if isinstance(spec, dict) and spec.get('operation') == 'save':
            yield spec.get('provider'), 'write'
    elif action == 'credential':
        spec = args.get('credential')
        if isinstance(spec, dict):
            op = spec.get('operation')
            if op == 'copy':
                yield spec.get('source_provider'), 'read'
            if op in ('save', 'copy', 'view'):
                yield spec.get('provider'), 'read' if op == 'view' else 'write'


def hermes_callbacks(ctx, binding, origin):
    """Bind a profile-selected private endpoint. No general tool dispatch or shell."""
    if not isinstance(binding, dict) or set(binding) - {'mcp', 'cli', 'read', 'write'}:
        raise ValueError()
    server, cli = binding.get('mcp'), binding.get('cli')
    if (('mcp' in binding) == ('cli' in binding)
            or not all(type(v) is str and v.strip() and v.isprintable() for v in binding.values())
            or cli and not (os.path.isabs(cli) and os.path.isfile(cli) and os.access(cli, os.X_OK))):
        raise ValueError()

    def invoke(operation, kind, label, value=None):
        payload = dict(kind=kind, label=label)
        if origin:
            payload['origin'] = origin
        if value is not None:
            payload['secret'] = value
        if server:
            # The SDK enforces the profile's mcp_allowlist and keeps the result in-process.
            reply = ctx.call_mcp(server, binding[operation], payload)
            if reply.get('ok') is not True or reply.get('truncated'):
                raise ValueError()
            data = reply.get('structuredContent', reply.get('result'))
        else:
            # Neither argv nor the child environment contains the transferred value.
            env = {k: os.environ[k] for k in ('HOME', 'PATH', 'LANG') if k in os.environ}
            proc = subprocess.run([cli, binding[operation]], input=json.dumps(payload).encode(),
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, timeout=30)
            if proc.returncode:
                raise ValueError()
            data = proc.stdout
        if isinstance(data, (str, bytes)):
            data = json.loads(data)
        if not isinstance(data, dict) or 'error' in data:
            raise ValueError()
        return data

    def read(kind, label):
        try:
            data = invoke('read', kind, label)
            if data == {'status': 'not_found'}:
                return None
            if set(data) == {'secret'} and type(data['secret']) is str and 0 < len(data['secret']) <= 8192:
                return data['secret']
        except Exception:
            pass
        raise EngineError('provider_unavailable')

    def write(kind, label, value):
        data = invoke('write', kind, label, value)
        if data == {'status': 'label_exists'}:
            return 'label_exists'
        return data == {'status': 'saved'}

    return read if 'read' in binding else None, write if 'write' in binding else None


def connect(channels, config, workspace):
    """Load only uniquely named, explicitly enabled installed integrations."""
    contracts = {
        'stores': ('perform',),
        'sites': ('authorized', 'state', 'create_once'),
        'verification': ('authorized', 'resolve'),
        'channels': ('present',),
    }
    for role, methods in contracts.items():
        bindings = config.get(role)
        if not isinstance(bindings, dict) or not bindings:
            continue
        for alias, name in bindings.items():
            if not all(type(x) is str and x.strip() and x.isprintable() for x in (alias, name)):
                continue
            try:
                if role == 'sites':
                    validate_proof(dict(origin=alias, expect='site'))
                entry, = entry_points(group='original_chrome.' + role, name=name)
                adapter = entry.load()(workspace)
                if not all(callable(getattr(adapter, m, None)) for m in methods):
                    continue
                if role == 'stores':
                    channels.stores.register(alias, adapter)
                elif role == 'channels':
                    channels.presenters[alias] = adapter
                elif role == 'verification':
                    channels.verification[alias] = adapter
                else:
                    channels.sites[alias] = adapter
            except Exception:
                # Selection of this alias will fail closed. Never forward loader diagnostics.
                continue


@dataclass(frozen=True)
class Challenge:
    owner: str
    task: str
    target: str
    origin: str
    account: str
    event: str
    source: str
    label: str = ''


def _resolve(adapter, challenge, identity):
    """The connected authenticator/mailbox must match one owner-authorized challenge."""
    try:
        if adapter.authorized(challenge, identity) is True:
            reply = adapter.resolve(challenge)
            if type(reply) is dict and type(reply.get('challenge')) is Challenge and reply['challenge'] == challenge:
                expires = reply['expires_at']
                if type(expires) in (int, float) and isfinite(expires) and expires > time.time():
                    if challenge.source == 'magic_link':
                        if callable(reply.get('confirm')):
                            return expires, reply['confirm']
                    elif type(reply.get('code')) is str and reply['code'].strip():
                        return expires, reply['code']
    except Exception:
        pass
    raise EngineError('verification_unavailable')


def verify_step(task, owner, spec, proof, expected_target, adapters):
    """Use the existing private field or confirm through an already connected mailbox."""
    fields = {'source', 'provider', 'event', 'origin', 'account', 'field', 'kind', 'purpose'}
    link = spec['source'] == 'magic_link'
    if (set(spec) - {'label'} != fields or spec['purpose'] != 'verification'
            or spec['kind'] != ('magic_link' if link else 'otp')
            or not all(type(v) is str and v.strip() and v.isprintable() and len(v) <= 160 for v in spec.values())):
        raise EngineError('invalid_private_request')
    validate_proof(proof)
    if (proof['origin'] != spec['origin'] or proof.get('account') != spec['account']
            or (link and spec['field'] == proof['expect'])):
        raise EngineError('private_proof_mismatch')
    adapter = adapters.get(spec['provider'])
    if adapter is None:
        raise EngineError('provider_unavailable')
    form = {k: spec[k] for k in ('origin', 'account', 'purpose', 'kind', 'field')}

    def once(target, active, consume):
        challenge = Challenge(owner, task.identity.task, target, spec['origin'], spec['account'],
                              spec['event'], spec['source'], spec.get('label', ''))
        outcome = None

        def dispatch():
            nonlocal outcome
            try:
                expires, answer = _resolve(adapter, challenge, task.identity)
            except EngineError:
                return NOT_DISPATCHED
            if not active() or expires <= time.time():
                return NOT_DISPATCHED
            outcome = consume(expires, answer)

        # This receipt covers dispatch only. The original site must still prove the result.
        receipt = effect(task.identity.prepare_workspace(), challenge.origin, challenge.account,
                         'private_verification', challenge.event, challenge.event,
                         active=lambda: outcome is not None or active(),
                         inspect=lambda: 'verified' if outcome is not None else 'ready', act=dispatch)
        if receipt['status'] == 'not_dispatched':
            raise EngineError('verification_unavailable')
        if outcome is None:
            raise EngineError('verification_unconfirmed')
        return outcome

    if not link:
        def present(request):
            epoch = task.pause_epoch

            def active():
                return (task.phase == 'active' and task.pause_epoch == epoch and task.pending is request
                        and task.engine.target == request.destination.target and request.status == 'waiting')

            def deliver(expires, code):
                request.poll_site()
                request.deadline = min(request.deadline, request._clock() + (expires - time.time()))
                return request.receive(owner, 'use', code)

            try:
                return once(request.destination.target, active, deliver)
            except EngineError:
                if request.status in ('cancelled', 'expired', 'site_changed'):
                    return request.status
                raise

        return prompt(task, owner, form, present, proof=proof, expected_target=expected_target)

    with private_page(task, destination=form, expected_target=expected_target) as (relay, sid, target):
        task.guard()
        epoch = task.pause_epoch
        state, _ = page_status(task, relay, sid, proof)
        if state in ('wrong_origin', 'account_mismatch', 'ambiguous'):
            raise EngineError('private_destination_changed')
        if state != 'verified':
            pending = dict(origin=spec['origin'], account=spec['account'], expect=spec['field'])
            status, document = page_status(task, relay, sid, pending)
            if status != 'verified' or not document:
                raise EngineError('private_destination_changed')

            def active():
                return task.phase == 'active' and task.pause_epoch == epoch and task.engine.target == target

            def confirm(expires, approve):
                if page_status(task, relay, sid, proof)[0] == 'verified':
                    return True
                if page_status(task, relay, sid, pending) != (status, document) or not active():
                    raise EngineError('private_destination_changed')
                _protect(task, relay, target, form)
                if not active() or time.time() >= expires:
                    raise EngineError('verification_unavailable')
                try:
                    approve()  # The trusted mailbox handles the link. No URL enters Chrome or the tool.
                except Exception:
                    pass  # The request may already have reached the site. Observe, never resend.
                return True

            once(target, active, confirm)
        return observe_attached(task, relay, sid, proof)
