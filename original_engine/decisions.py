"""Task-scoped handling for explicitly configured, non-private HTTPS page choices."""

import time
from dataclasses import dataclass

from .effects import confirm_existing, effect, key
from .harness import EngineError


@dataclass(frozen=True)
class _Attempt:
    target: str
    spec: dict
    ledger: tuple


class Decisions:
    def __init__(self, identity):
        self.identity = identity
        self.pending = None

    def reconcile(self, engine, active):
        """No click, even when the same button is still present."""
        attempt = self.pending
        if not attempt:
            return True
        for _ in range(2):
            if (
                not active()
                or engine.target != attempt.target
                or engine.ui(attempt.spec)['status'] != 'verified'
            ):
                return False
        if not active() or engine.target != attempt.target or not confirm_existing(*attempt.ledger):
            return False
        self.pending = None
        return True

    def choose(
        self, engine, active, origin, area, label, expect, *, document=None, frame='', heading=False, notice=False
    ):
        if self.pending and not self.reconcile(engine, active):
            return dict(route='dialog', status='dialog_outcome_pending')
        spec = dict(mode='dialog', origin=origin, area=area, label=label, expect=expect)
        if heading:
            spec['heading'] = True
        if notice:
            spec['notice'] = True
        if frame:
            spec['frame'] = frame
        if document:
            spec['document'] = document
        if not active():
            return dict(route='dialog', status='inactive')
        target = engine.target
        first = engine.ui(spec)
        if target != engine.target or not active():
            return dict(route='dialog', status='inactive')
        if first['status'] != 'ready':
            return dict(route='dialog', status=first['status'])
        if document and first.get('document') != document:
            return dict(route='dialog', status='document_changed')
        spec['document'] = first['document']
        ledger = (
            self.identity.prepare_workspace(),
            origin,
            key(self.identity.device, self.identity.profile),
            'dialog',
            # An unresolved choice still blocks the same area after a frame is renamed.
            key(area),
            key(label, expect, spec['document']),
        )
        attempt = _Attempt(engine.target, spec, ledger)

        def current():
            return active() and engine.target == attempt.target

        def check():
            if not current():
                return 'inactive'
            state = engine.ui(spec)['status']
            # A site can replace a dialog before rendering its receipt. Inspect only.
            if self.pending is attempt:
                until = time.monotonic() + 1.25
                while state in ('ready', 'missing_dialog') and time.monotonic() < until and current():
                    time.sleep(0.08)
                    if not current():
                        break
                    state = engine.ui(spec)['status']
            return state if current() else 'inactive'

        def press():
            if current():
                self.pending = attempt
                engine.ui(dict(spec, press=True))

        result = effect(*ledger, active=current, inspect=check, act=press)
        if result['status'] == 'verified' and current():
            final = engine.ui(spec)
            if final['status'] == 'verified' and current():
                self.pending = None
                if final.get('interruption') == 'dialog_pending':
                    result['interruption'] = 'dialog_pending'
                return dict(route='dialog', **result)
        if self.pending or result['status'] == 'verified':
            return dict(route='dialog', status='dialog_outcome_pending')
        return dict(route='dialog', **result)

    def prioritize(self, engine, active, prefs, state, *, required_origin=None):
        """Resolve the unique front layer only. Recheck every surface after each choice."""
        count = 0
        while state['status'] == 'dialog_pending':
            origin = state.get('origin')
            document = state.get('document')
            if (
                not active()
                or not isinstance(document, str)
                or not document
                or not origin
                or not origin.startswith('https://')
                or (required_origin and required_origin != origin)
                or count >= 6
            ):
                break
            rules = prefs.get(origin) if isinstance(prefs, dict) else None
            if not isinstance(rules, dict) or not 1 <= len(rules) <= 64:
                break
            names = [
                area
                for area, rule in rules.items()
                if isinstance(rule, dict)
                and set(rule) - {'title_source'} in ({'button', 'expect'}, {'button', 'expect', 'frame'})
                and ('title_source' not in rule or rule['title_source'] in ('heading', 'notice'))
                and all(
                    isinstance(v, str) and v.isprintable() and v.strip() and len(v) <= 180
                    for v in (area, *rule.values())
                )
            ]
            if not names:
                break
            lookup = dict(mode='preference', origin=origin, document=document, names=names)
            frames = [rules[name].get('frame', '') for name in names]
            headings = [rules[name].get('title_source') == 'heading' for name in names]
            notices = [rules[name].get('title_source') == 'notice' for name in names]
            if any(notices):
                lookup['notices'] = notices
            if any(headings):
                lookup['headings'] = headings
            if any(frames):
                lookup['frames'] = frames
            target = engine.target
            selected = engine.ui(lookup)
            index = selected.get('index')
            if (
                engine.target != target
                or selected.get('status') != 'matched'
                or type(index) is not int
                or not 0 <= index < len(names)
            ):
                break
            area = names[index]
            rule = rules[area]
            frame = frames[index]
            binding = document
            if frame:
                binding = selected.get('document')
                if not isinstance(binding, str):
                    break
                parent, _, child = binding.partition(':')
                if parent != document or not child or ':' in child:
                    break
            result = self.choose(
                engine,
                active,
                origin,
                area,
                rule['button'],
                rule['expect'],
                document=binding,
                frame=frame,
                heading=headings[index],
                notice=notices[index],
            )
            if result['status'] != 'verified':
                break
            count += 1
            if not active():
                raise EngineError('dialog_outcome_pending')
            state = engine.ui({'mode': 'page'})
            if state.get('status') == 'dialog_pending' and (
                state.get('origin') != origin or state.get('document') != document
            ):
                break
        if self.pending:
            raise EngineError('dialog_outcome_pending')
        if state['status'] == 'dialog_pending':
            raise EngineError('dialog_pending')
        return count
