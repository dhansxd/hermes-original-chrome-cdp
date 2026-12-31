"""Private adapters selected by the Hermes profile, never by page or tool code."""

from dataclasses import dataclass
from importlib.metadata import entry_points
from math import isfinite
import time

from .continuity import observe_attached, page_status, validate_proof
from .effects import NOT_DISPATCHED, effect
from .harness import EngineError
from .private_session import _protect, private_page, prompt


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
