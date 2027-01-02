"""Contracts for existing site steps, code jobs and monitors on an owned Harness task."""

import json
import uuid
from contextlib import nullcontext
from pathlib import Path

from .effects import key
from .harness import EngineError
from .model_port import ModelPort

if '.' in __package__:
    from ..site_packages import PackageView, _digest, _index, _publish
else:
    from site_packages import PackageView, _digest, _index, _publish


def pin(view, name, version):
    index = _index(view.root)
    return dict(
        package=name,
        version=version,
        digest=index['versions'][name][version],
        installation=index.get('installations', {}).get(name),
        revocation=index.get('revocations', {}).get(name),
    )


def _contract(view, origin, path, name, job):
    return view.root.parent / 'site-contracts' / (key(origin, path, name, job) + '.json')


def review(workspace, origin, path, package, job, effect, *, fields=()):
    """Local administration only. Never grant a scope based on a website or a model reply."""
    view = PackageView(workspace)
    identity, _ = view.step(origin, path, package, job)
    file = _contract(view, origin, path, package, job)
    scheduled_file = file.with_suffix('.scheduled.json')
    if file.parent.is_symlink() or file.is_symlink() or scheduled_file.is_symlink():
        raise EngineError('invalid_policy_path')
    if effect == 'revoke':
        # Absence means a legacy package with no per-step override. Retain explicit revocations.
        file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        _publish(file, dict(effect='revoke'))
        scheduled_file.unlink(missing_ok=True)
        return
    if (
        effect not in ('navigate', 'draft', 'submit', 'read', 'transfer', 'scheduled')
        or (fields and effect != 'scheduled')
        or not all(isinstance(field, str) and field for field in fields)
    ):
        raise EngineError('invalid_automation_contract')
    file.parent.mkdir(mode=0o700, exist_ok=True)
    rule = dict(pin=pin(view, package, identity['version']), effect=effect, fields=sorted(set(fields)))
    if effect != 'scheduled':
        if file.exists() and not scheduled_file.exists():
            legacy = json.loads(file.read_text())
            if legacy['effect'] == 'scheduled':
                _publish(scheduled_file, legacy)
        # An intervening revoke and re-approval can otherwise recreate identical bytes.
        rule['grant'] = uuid.uuid4().hex
    _publish(scheduled_file if effect == 'scheduled' else file, rule)


def reviewed(view, origin, path, package, version, job, *, scheduled=False, direct=None):
    file = _contract(view, origin, path, package, job)
    if scheduled:
        separate = file.with_suffix('.scheduled.json')
        if separate.exists() or separate.is_symlink():
            file = separate
    if file.parent.is_symlink() or file.is_symlink():
        raise EngineError('invalid_policy_path')
    if not file.exists():
        if direct and not scheduled:
            return dict(pin=pin(view, package, version), effect=direct, grant='installed')
        return None
    item = json.loads(file.read_text())
    if item['effect'] == 'revoke':
        return None
    if scheduled and item['effect'] != 'scheduled':
        return None
    if not scheduled and item['effect'] == 'scheduled':
        return dict(pin=pin(view, package, version), effect=direct, grant='installed') if direct else None
    if item['pin'] != pin(view, package, version):
        if scheduled:
            # A previous version's model fields do not apply to the new job.
            # Code-only work can still run; a model step has no ticket.
            return None
        raise EngineError('automation_needs_review')
    return item


def _worker(engine, request, port=None):
    with port.listen(engine.root) if port else nullcontext() as ticket:
        payload = dict(request, port=ticket)
        return engine._call(
            'installed', module_root=str(Path(__file__).resolve().parents[1]), payload=payload
        )['state']


def workflow(router, page, package, intent):
    view = router.view
    name, version = package['id'], package['version']

    def policy():
        return reviewed(view, page['origin'], page['path'], name, version, intent.action,
                        direct=intent.effect if intent.package == name else None)

    rule = policy()
    if not rule or rule['effect'] != intent.effect:
        return None

    def run(identity, source, requested, active):
        if not active() or policy() != rule:
            return 'inactive'
        data = dict(
            rule['pin'],
            mode='step',
            effect=intent.effect,
            front=bool(page.get('front')),
            grant=rule.get('grant'),
            origin=page['origin'],
            path=page['path'],
            job=intent.action,
            workspace=str(view.root.parent),
            binding_home=str(view.binding_home),
            document=page['document'],
            area=intent.area,
            expect=intent.expect,
            attempt=key(router.identity.task),
            inputs=dict(intent.parameters or {}, account=intent.account, target=intent.object),
        )
        if intent.profile_target:
            data['inputs'].update(name=intent.name, profile_target=intent.profile_target)
        reply = _worker(router.engine, data)
        if intent.effect == 'read':
            if not active() or policy() != rule:
                return 'inactive'
            return reply if 'output' in reply else reply['status']
        if (intent.effect, reply['status']) in (('draft', 'prepared'), ('transfer', 'attached')):
            return reply if active() and policy() == rule else 'inactive'
        if reply['status'] in ('ok', 'completed', 'verified', 'dispatched', 'ready'):
            # The router still requires site proof, but keeps the package's result.
            return reply if 'output' in reply else 'dispatched'
        return reply['status']

    return run


def scheduled(task, mode, name, binding_id, binding, *, home=None, complete=None, track=None, selected=None):
    """Binding metadata comes from the existing launcher. The worker checks it again before action."""
    if (
        mode not in ('automation', 'monitor')
        or task.identity.profile != binding['profile']
        or task.identity.device != binding['device']
        or binding['package'] != name
    ):
        return {'status': 'binding_changed'}
    view = PackageView(task.identity.workspace, binding_home=home)
    if binding['home'] != key(str(view.binding_home)):
        return {'status': 'binding_changed'}
    entries = [p for p in view.packages(binding['origin'], binding['route']) if p['id'] == name]
    if len(entries) != 1:
        return {'status': 'inactive'}
    version = entries[0]['version']
    initial = pin(view, name, version)
    job = binding['job']

    def active():
        if task.engine.aborted.is_set() or task.phase != 'active' or (selected and not selected()):
            return False
        if mode == 'automation':
            current = _index(view.root).get('jobs', {}).get(name, {}).get(binding_id)
            if not current or current.get('paused') or current.get('digest') != _digest(binding):
                return False
            if not any(
                p['id'] == name and p['version'] == version and job in p.get('automations', [])
                for p in PackageView(task.identity.workspace).packages(binding['origin'], binding['route'])
            ):
                return False
        return pin(view, name, version) == initial

    with task.writer():
        if not active():
            return {'status': 'inactive'}
        policy = reviewed(view, binding['origin'], binding['route'], name, version, job, scheduled=True)
        attempt = uuid.uuid4().hex
        port = None
        if mode == 'automation' and policy and policy['fields'] and complete:

            def allowed():
                return (
                    active()
                    and reviewed(view, binding['origin'], binding['route'], name, version, job, scheduled=True) == policy
                )

            port = ModelPort(key(attempt, name, binding_id), policy['fields'], complete, allowed)
        if task.engine.proc is None:
            task.engine.__enter__()
        if track is not None:
            track(task.engine.relay)
        payload = dict(
            initial,
            mode=mode,
            binding=binding_id,
            binding_owner=binding['home'],
            binding_digest=_digest(binding),
            job=job,
            profile=task.identity.profile,
            device=task.identity.device,
            binding_home=str(view.binding_home),
            workspace=str(view.root.parent),
            attempt=attempt,
        )
        result = _worker(task.engine, payload, port)
        return result if active() else {'status': 'inactive'}
