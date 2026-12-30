"""Inside Harness only. Load installed, digest-checked code, never a program from a tool argument."""

import json
import os
import sys
import time
from functools import partial
from pathlib import Path
from types import SimpleNamespace

from site_packages import PackageView, _step_active, _index
from site_reader import list_controls, resolve_control
import site_runner as jobs
from original_engine import installed_steps
from original_engine.dom import DOM
from original_engine.jobs import reviewed
from original_engine.model_port import complete
from original_engine.surfaces import with_surfaces


def _visit(helpers, url):
    helpers['goto_url'](url)
    helpers['wait_for_load']()
    if not helpers['js']('location.href===new URL(' + json.dumps(url) + ').href'):
        raise RuntimeError('binding_changed')


class BoundJob(jobs._Context):
    """One trusted package, with no evaluator for runtime browser strings."""

    def __init__(self, identity, helpers, request):
        super().__init__(None, *identity)
        self.helpers = {
            name: value
            for name, value in helpers.items()
            if not name.startswith('_') and name not in ('request', 'reply', 'installed')
        }
        # Match the imports in site_runner's native _PRELUDE and _JOB for installed fragments.
        self.helpers.update(json=json, os=os, sys=sys, time=time, Path=Path, partial=partial)
        self.request = request

    def check(self):
        active = jobs._automation(*self.identity)
        if not active or jobs._digest(active[0]) != self.request['binding_digest']:
            raise jobs._Inactive()
        _check(self.request)
        return active[0]

    def _after_reveal(self):
        # The DOM may have scrolled while Chrome still hit-tests the previous frame.
        frame = """new Promise(done => {
            const id = requestAnimationFrame(() => { clearTimeout(timer); done(true) });
            const timer = setTimeout(() => { cancelAnimationFrame(id); done(false) }, 800);
        })"""
        js = self.helpers['js']
        if js(frame):
            return True
        cdp = self.helpers['cdp']
        target = self.helpers['current_tab']()['targetId']
        window = cdp('Browser.getWindowForTarget', targetId=target)
        if window['bounds']['windowState'] != 'minimized':
            return False
        self.check()
        cdp('Browser.setWindowBounds', windowId=window['windowId'], bounds={'windowState': 'normal'})
        return js(frame)

    def invoke(self, source, job, inputs):
        package, key, version = self.identity
        fields = set(self.helpers) | {
            'package',
            'key',
            'version',
            'binding',
            'account',
            'inputs',
            'visit',
            'list_controls',
            'resolve_control',
            'effect',
        }
        prepared = installed_steps.link(source, fields)
        self.check()
        return jobs._invoke(prepared, package, version, job, self, inputs)

    def browser(self, program, *, _steps=()):
        original = self.check()
        function, params = installed_steps.resolve(program, _steps)
        package, key, version = self.identity
        visit = partial(_visit, self.helpers)
        if self.first:
            visit(original['url'])
        binding = jobs._page_binding(self.helpers['js'], None, *self.identity)
        if (
            not binding
            or binding['home'] != self.request['binding_owner']
            or jobs._digest(binding) != self.request['binding_digest']
        ):
            raise jobs._Inactive()
        self.check()
        self.first = False
        namespace = dict(self.helpers, **params)
        namespace.update(
            package=package,
            key=key,
            version=version,
            binding=binding,
            account=binding['account'],
            inputs=binding['inputs'],
            visit=visit,
            list_controls=list_controls,
            resolve_control=partial(resolve_control, after_reveal=self._after_reveal),
            effect=partial(jobs._effect, *self.identity),
        )
        result = function(namespace)
        self.check()
        return result

    def complete(self, instructions, data):
        self.check()
        try:
            text = complete(self.request.get('port'), instructions, data)
        except (OSError, json.JSONDecodeError):
            raise RuntimeError('model_unavailable') from None
        self.check()
        return text


def _check(request):
    root = Path(request['workspace']) / 'sites'
    index = _index(root)
    name = request['package']
    if (
        index.get('installations', {}).get(name) != request['installation']
        or index.get('revocations', {}).get(name) != request['revocation']
        or index['versions'].get(name, {}).get(request['version']) != request['digest']
    ):
        raise jobs._Inactive()


def _step_query(view, request):
    """Recheck the router's scope on arrival, before importing any site code."""
    packages = view.packages(request['origin'], request['path'])
    package = next(item for item in packages if item['id'] == request['package'])
    control = package.get('controls', {}).get(request['job'])
    reading = request['effect'] == 'read'
    if request.get('front'):
        # The reviewed inspector must still have a package control in the
        # foreground dialog when the CLI worker receives the request.
        selectors = [s for item in package.get('controls', {}).values() for s in item['selectors']]
        if not reading or control or not selectors:
            return 'null'
        return with_surfaces("""(() => {
            const layers = __SURFACES__(document), top = layers.front();
            if (!top || layers.privateControls()) return null;
            const hit = layers.parts(top, %s).some(n =>
                layers.visible(n) && layers.encloses(n, layers.center(n, true)));
            return hit ? [location.origin, location.pathname, String(performance.timeOrigin)] : null;
        })()""") % json.dumps(','.join(selectors))
    # Like Router._run_site, a read without a namesake control relies on its
    # approved inspector for site evidence, never on a matching page heading.
    if reading and not control:
        spec = {'mode': 'page'}
        allowed = ['page']
    else:
        spec = {
            'mode': 'proof',
            'page': {'origin': request['origin'], 'frame': 'main'},
            'control': {k: v for k, v in (control or {}).items() if k in ('account', 'target')},
            'account': request['inputs']['account'],
            'object': request['inputs']['target'],
            'area': request['area'],
            'expect': request['expect'],
        }
        # A receipt that arrived during IPC is for reconciliation, not another click.
        allowed = ['ready', 'verified'] if reading else ['ready']
    return f"""(() => {{
        const state = {DOM}({json.dumps(spec)});
        if (!{json.dumps(allowed)}.includes(state.status)) return null;
        return [location.origin, location.pathname, String(performance.timeOrigin)];
    }})()"""


class _ProfileCheck:
    """A reviewed secondary-tab predicate; do not switch the writer or retain the profile URL."""

    def __init__(self, js, request):
        self.js = js
        self.target = request['inputs']['profile_target']
        self.confirmed = False
        origin = json.dumps(request['origin'])
        account = json.dumps(request['inputs']['account'])
        self.query = f"""(() => {{
            if (location.origin !== {origin}) return null;
            const state = {DOM}({{mode: 'page'}});
            if (state.status !== 'page') return null;
            return [state.page.document, location.pathname + location.search === {account}];
        }})()"""
        self.initial = js(self.query, target_id=self.target)

    def current(self):
        return (isinstance(self.initial, list) and len(self.initial) == 2 and self.initial[1] is True
                and self.js(self.query, target_id=self.target) == self.initial)

    def __call__(self, expression, target_id=None):
        if target_id is None:
            return self.js(expression)
        if target_id != self.target or not self.current():
            raise jobs._Inactive()
        value = self.js(expression, target_id=self.target)
        self.confirmed = value is True
        return value


def _execute(request, helpers, view):
    _check(request)
    name = request['package']
    version = request['version']
    job = request['job']
    mode = request['mode']
    js = helpers['js']
    if mode == 'step':
        identity, source = view.step(request['origin'], request['path'], name, job)
        expected = [request['origin'], request['path'], request['document']]
        query = _step_query(view, request)
        if identity['version'] != version or js(query) != expected:
            raise jobs._Inactive()

        profile = None

        def authorized():
            _check(request)
            # Selection in the adapter precedes IPC. Verify the same grant in
            # the browser worker, before loading code and on each activity check.
            rule = reviewed(view, request['origin'], request['path'], name, version, job,
                            direct=request['effect'] if request['grant'] == 'installed' else None)
            return (
                rule is not None
                and rule['effect'] == request['effect']
                and rule.get('grant') == request['grant']
                and _step_active(view.root, identity)
            )

        def active():
            return authorized() and (profile is None or profile.current())

        inputs = dict(request['inputs'], cdp=helpers['cdp'])
        if not active():
            raise jobs._Inactive()
        if inputs.get('profile_target'):
            if request['effect'] not in ('read', 'draft'):
                raise jobs._Inactive()
            profile = _ProfileCheck(js, request)
            # Reconsult the editor after the profile and the grant after both browser reads.
            if not active() or js(query) != expected or not authorized():
                raise jobs._Inactive()
        capabilities = {k: v for k, v in helpers.items() if not k.startswith('_') and callable(v)}
        capabilities.update(js=profile or js, active=active, identity=identity, session=request['attempt'])
        context = SimpleNamespace(**capabilities)
        result = jobs._invoke(source, name, version, job, context, inputs)
        if not active():
            raise jobs._Inactive()
        if (
            profile and not profile.confirmed and isinstance(result, dict)
            and result.get('status') in ('ready', 'verified', 'prepared')
        ):
            raise jobs._Inactive()
        return result
    key = request['binding']
    if mode == 'monitor':
        binding = jobs._active(name, key)
    elif mode == 'automation':
        active = jobs._automation(name, key, version)
        binding = active[0] if active else None
    else:
        raise jobs._Inactive()
    if (
        not binding
        or binding['device'] != request['device']
        or binding['profile'] != request['profile']
        or binding['home'] != request['binding_owner']
        or binding['job'] != job
        or jobs._digest(binding) != request['binding_digest']
    ):
        raise jobs._Inactive()
    if mode == 'monitor':
        return jobs.scan_monitor(js, partial(_visit, helpers), name, key, request['attempt'])
    ctx = BoundJob((name, key, version), helpers, request)
    ctx.check()
    result = ctx.invoke(active[2], job, binding['inputs'])
    ctx.check()
    return result


def run(request, helpers):
    view = PackageView(request['workspace'], binding_home=request['binding_home'])
    try:
        with view.activate():
            value = _execute(request, helpers, view)
    except jobs._Inactive:
        return {'status': 'inactive'}
    except RuntimeError as error:
        if str(error) in ('model_unavailable', 'unsupported_browser_step'):
            return {'status': str(error)}
        return {'status': 'unconfirmed'}
    # Never surface arbitrary module output, drafts, page content or exceptions.
    if not isinstance(value, dict):
        return {'status': 'unconfirmed'}
    status = value.get('status')
    if request['mode'] == 'step' and (request.get('effect'), status) in (
        ('draft', 'prepared'), ('transfer', 'attached')
    ):
        receipt = {'status': status}
        if type(value.get('count')) is int and value['count'] >= 0:
            receipt['count'] = value['count']
        return receipt
    if request.get('effect') == 'read' and request['mode'] == 'step' and type(status) is str and status in (
        'account_required',
        'channel_required',
        'channel_mismatch',
        'studio_required',
        'no_dialog',
        'upload_limit',
        'upload_error',
        'no_editor',
        'ambiguous_editor',
        'editor_occupied',
        'picker_unconfirmed',
        'extra_destination',
    ):
        # These are outcomes of an inspection, not an uncertain change to the site.
        return {'status': status}
    job_states = (
        'ok', 'partial', 'interrupted', 'unconfirmed', 'blocked', 'obscured', 'disabled', 'no_control',
        'ambiguous_control', 'offscreen', 'no_package', 'account_required', 'account_mismatch',
        'account_ambiguous', 'account_unconfirmed', 'document_changed', 'origin_changed', 'route_changed',
    ) if request['mode'] == 'automation' else ()
    if status not in (
        'verified',
        'completed',
        'ready',
        'held',
        'inactive',
        'skipped',
        'dispatched',
        'account_mismatch',
        'model_unavailable',
        'unconfirmed',
        'binding_changed',
        'no_change',
        'ok',
        'baseline',
        'partial',
        'missing_state',
    ) + job_states:
        status = 'reported' if 'new' in value else 'unconfirmed'

    def counters(data, names):
        return {k: data[k] for k in names if type(data.get(k)) is int and 0 <= data[k] < 10**8}

    report = dict(status=status, **counters(value, ('new', 'own', 'duplicates', 'pages', 'count')))
    if job_states:
        # A partial scan can still have committed progress for one list.
        # Keep the package's counters, never its event IDs, messages or drafts.
        report.update(counters(value, ('accepted', 'held', 'unresolved')))
        for section in ('inbox', 'requests', 'hidden', 'conversations', 'drafts', 'replies'):
            part = value.get(section)
            if not isinstance(part, dict):
                continue
            counts = counters(part, (
                'observed', 'changed', 'incoming_last', 'outgoing_last', 'reply_candidates',
                'unresolved', 'created', 'skipped', 'failed', 'stale', 'held', 'manual_draft', 'sent',
            ))
            if type(part.get('baseline')) is bool:
                counts['baseline'] = part['baseline']
            if type(part.get('status')) is str and part['status'] in job_states:
                counts['status'] = part['status']
            if counts:
                report[section] = counts
    return report
