"""One decision per site intent. A miss is the only reason to widen a search."""

from contextlib import nullcontext
from dataclasses import dataclass, replace
import json
import os
import re
import secrets
import sqlite3
import time

from .catalog import CHROME, Catalog, safe_action, scope
from .decisions import Decisions
from .effects import NOT_DISPATCHED, confirm_existing, effect, key
from .harness import EngineError, chrome_page
from .jobs import reviewed, workflow

if '.' in __package__:
    from ..site_packages import PackageView, disable_site, install_site, list_sites, remove_site, restore_site
    from ..site_runner import bind_monitor, list_automation_profiles, set_automation_profiles
else:
    from site_packages import PackageView, disable_site, install_site, list_sites, remove_site, restore_site
    from site_runner import bind_monitor, list_automation_profiles, set_automation_profiles


def _recipe_name(plan):
    return ' > '.join(s['action'] for s in plan)


_COLUMN_TYPES = {'string': (str,), 'integer': (int,), 'number': (int, float),
                 'boolean': (bool,), 'array': (list,), 'object': (dict,), 'null': (type(None),)}


def _project(reply, columns):
    """Project only verified public results. A successful read can still be incomplete."""
    result = reply.copy()
    if result['status'] != 'verified':
        result.pop('output', None)
        result.pop('content', None)
        return result
    if result.get('route') == 'automation':
        source = {k: result.pop(k) for k in ('new', 'own', 'duplicates', 'pages', 'count') if k in result}
    else:
        source = result.pop('output', result.pop('content', None))
    if isinstance(source, str):
        try:
            source = json.loads(source)
        except ValueError:
            # Free text is not a record. Never guess a field from its position.
            source = None
    rows, issues = [], []
    for index, row in enumerate(source if isinstance(source, list) else [source]):
        selected, missing, wrong = {}, [], []
        for name, kind in columns.items():
            if not isinstance(row, dict) or name not in row:
                missing.append(name)
            elif (type(row[name]) in _COLUMN_TYPES[kind.removesuffix('?')]
                  or (row[name] is None and kind.endswith('?'))):
                selected[name] = row[name]
            else:
                wrong.append(name)
        rows.append(selected)
        if missing or wrong:
            issues.append(dict(row=index, missing=missing, wrong_type=wrong))
    return dict(result, complete=not issues, issues=issues,
                content=rows if isinstance(source, list) else rows[0])


@dataclass(frozen=True)
class Intent:
    origin: str
    action: str
    label: str
    expect: str
    role: str = 'button'
    area: str = ''
    effect: str = 'navigate'
    account: str = ''
    object: str = ''
    event: str = ''
    frame: str = ''
    name: str = ''
    profile_target: str = ''
    parameters: dict | None = None
    cli: dict | None = None
    recipe: str = ''
    steps: list | None = None
    expect_role: str = ''
    surface: str = 'page'
    package: str = ''
    compact: bool = False
    since: str = ''
    ref: str = ''
    columns: dict | None = None

    @classmethod
    def parse(cls, values):
        if isinstance(values, dict) and values.get('recipe') and 'steps' not in values:
            chrome = values.get('surface') == 'chrome'
            site = CHROME if chrome else values.get('origin')
            params = values.get('parameters', {})
            if (set(values) - {'recipe', 'parameters', 'surface', 'origin'}
                    or values.get('surface', 'page') not in ('chrome', 'page')
                    or (chrome and 'origin' in values) or not isinstance(params, dict)
                    or not all(isinstance(v, str) and v.strip() and v.isprintable() for v in (site, values['recipe']))):
                raise EngineError('invalid_intent')
            return cls(site, 'recipe', '', '', recipe=values['recipe'], parameters=params,
                       surface='chrome' if chrome else 'page', effect='interact' if chrome else 'navigate')
        if isinstance(values, dict) and values.get('steps') and 'recipe' not in values:
            if not isinstance(values['steps'], list):
                raise EngineError('invalid_intent')
            if set(values) == {'origin', 'steps'} and isinstance(values['origin'], str) and values['origin']:
                return cls(values['origin'], 'recipe', '', '', steps=values['steps'])
            if set(values) == {'surface', 'steps'} and values['surface'] == 'chrome':
                return cls(CHROME, 'recipe', '', '', surface='chrome', effect='interact', steps=values['steps'])
        if isinstance(values, dict) and values.get('surface') == 'chrome' and values.get('recipe'):
            if (set(values) != {'surface', 'recipe', 'steps'} or not isinstance(values['recipe'], str)
                    or not isinstance(values['steps'], list) or not values['steps']):
                raise EngineError('invalid_intent')
            return cls(CHROME, 'recipe', '', '', surface='chrome', effect='interact',
                       recipe=values['recipe'], steps=values['steps'])
        if isinstance(values, dict) and values.get('surface', 'page') != 'page':
            action = values.get('action')
            reading = action == 'read_controls'
            label = values.get('label', '')
            name = values.get('name', '')
            expect = values.get('expect', '')
            effect = 'read' if reading else 'interact'
            params = values.get('parameters', {})
            if not isinstance(params, dict):
                raise EngineError('invalid_intent')
            if action == 'fill':
                if (set(params) != {'value'} or not isinstance(params['value'], str)
                        or '\x00' in params['value']):
                    raise EngineError('invalid_intent')
            elif action == 'scroll':
                amount = params.get('amount', 1)
                if (set(params) - {'direction', 'amount'} or type(amount) is not int or amount < 1
                        or params.get('direction') not in ('up', 'down', 'left', 'right')):
                    raise EngineError('invalid_intent')
            elif action not in ('read_controls', 'press', 'menu') or 'parameters' in values:
                raise EngineError('invalid_intent')
            if (values['surface'] != 'chrome'
                    or set(values) - {'surface', 'action', 'label', 'effect', 'name', 'expect', 'parameters'}
                    or not isinstance(label, str) or (label and not label.isprintable())
                    or not isinstance(expect, str) or (expect and (reading or not expect.isprintable()))
                    or not isinstance(name, str) or (name and (reading or not safe_action(action + '.' + name)))
                    or (not reading and not (label.strip() or name))
                    or values.get('effect', effect) != effect):
                raise EngineError('invalid_intent')
            return cls('', action, label.strip(), expect.strip(), surface='chrome', effect=effect,
                       name=name, parameters=params or None)
        public = isinstance(values, dict) and not any(
            values.get(k) for k in ('account', 'object', 'recipe', 'parameters', 'package')
        )
        frame_read = (public and values.get('effect') == 'read' and not values.get('cli')
                      and values.get('action') in ('read_controls', 'read_page'))
        reading = frame_read or (isinstance(values, dict) and values.get('effect') == 'read'
                                 and (values.get('action') == 'read_site' or values.get('cli') or values.get('package')))
        cli = values.get('cli') if isinstance(values, dict) else None
        if cli is not None:
            if not isinstance(cli, dict):
                raise EngineError('invalid_intent')
            if 'code' in cli:
                if len(cli) != 1 or not isinstance(cli['code'], str) or not cli['code'].strip():
                    raise EngineError('invalid_intent')
            elif (set(cli) - {'helper', 'args', 'kwargs'}
                  or not isinstance(cli.get('helper'), str)
                  or not cli['helper'].isidentifier() or cli['helper'].startswith('_')
                  or not isinstance(cli.get('args', []), list)
                  or not isinstance(cli.get('kwargs', {}), dict)):
                raise EngineError('invalid_intent')
            values = {'origin': '', 'action': '', 'label': '', **values}
        exploratory = (public and values.get('action') != 'dialog.choose'
                       and not any(values.get(k) for k in ('frame', 'expect_role', 'event')))
        explore = exploratory and not reading and (cli is not None or values.get('effect', 'navigate') == 'navigate')
        if explore:
            values = {'expect': '', **values}
        if isinstance(values, dict) and values.get('ref'):
            values = {'label': '', **values}
        if reading:
            values = {'expect': 'ready', 'label': '', **values}
        if isinstance(values, dict) and values.get('recipe'):
            # The controls and their proofs belong to the individual steps.
            values = {'action': 'recipe', 'label': '', 'expect': '', **values}
        try:
            item = cls(**values)
        except TypeError:
            raise EngineError('invalid_intent') from None
        if item.columns is not None and (
            not reading or not (item.cli or item.package or item.action == 'read_page')
            or not isinstance(item.columns, dict) or not item.columns
            or any(not isinstance(k, str) or not k.strip() or not isinstance(v, str)
                   or v.removesuffix('?') not in _COLUMN_TYPES for k, v in item.columns.items())
        ):
            raise EngineError('invalid_intent')
        if (
            not all(
                isinstance(v, str) and len(v) <= 512 and (not v or v.isprintable())
                for k, v in vars(item).items() if k not in ('parameters', 'cli', 'steps', 'compact', 'columns')
            )
            or type(item.compact) is not bool
            or ((item.compact or item.since) and not (frame_read and item.action == 'read_controls'))
            or (item.ref and (not public or item.cli or item.effect != 'navigate'
                              or item.action == 'dialog.choose' or item.steps or item.event))
            or (bool(item.recipe) != (item.steps is not None))
            or (item.package and (item.recipe or item.frame or item.cli or item.action == 'dialog.choose'))
            or (item.recipe and (not isinstance(item.steps, list) or not item.steps or item.cli))
            or (item.parameters is not None and (
                not isinstance(item.parameters, dict) or
                any(not isinstance(k, str) or k in ('cdp', 'account', 'target', 'profile_target')
                    for k in item.parameters)))
            or (not cli and (not item.action.strip() or not item.origin.strip()))
            or (not (explore or item.recipe) and not item.expect.strip())
            or (not (reading or cli or item.recipe or item.ref) and not item.label.strip())
            or (
                item.frame
                and (not item.frame.strip() or (item.effect != 'navigate' and not frame_read)
                     or item.account or item.object)
            )
            or (
                (item.profile_target or item.name)
                and (
                    item.effect not in ('read', 'draft')
                    or not all(v.strip() for v in (item.profile_target, item.name, item.account))
                )
            )
            or (not item.cli and item.role not in ('button', 'link'))
            or (item.expect_role and (item.expect_role not in ('button', 'link')
                or item.effect not in ('navigate', 'interact') or item.account or item.object))
            or item.effect not in ('navigate', 'draft', 'submit', 'read', 'interact', 'transfer')
            or (item.effect == 'interact' and not item.cli)
            or (item.effect == 'read' and item.expect not in ('ready', 'verified'))
        ):
            raise EngineError('invalid_intent')
        if item.effect in ('draft', 'submit', 'transfer') and not (cli and public and not item.event) and not all(
            v.strip() for v in (item.account, item.object, item.event)
        ):
            raise EngineError('missing_effect_scope')
        return item


class Router:
    def __init__(self, identity, engine, *, clock=time.monotonic, admit_navigation=None):
        self.identity = identity
        self.engine = engine
        self.view = PackageView(identity.workspace)
        self.profile_list = None
        self.catalog = Catalog(identity.workspace)
        self.clock = clock
        self.admit_navigation = admit_navigation
        self.automations = {}
        self.dialog_preferences = {}
        self.decisions = Decisions(identity)
        self._sequence = {}
        self._progress = {}
        self._visited = set()
        self._unconfirmed_press = {}
        self._snapshots = {}
        self._salt = secrets.token_hex(16)
        self.outstanding = None
        self.last_landing = None

    def opened(self, target):
        self._snapshots.pop(target, None)
        for entry in list(self._progress):
            if entry[0] == target:
                del self._progress[entry]
        self._unconfirmed_press.pop(target, None)
        # Explicit URL navigation is not a replayable control in a recipe.
        for _, tabs in self._sequence.values():
            tabs.pop(target, None)

    def page(self, frame='', *, front=False, browse=False):
        query = {'mode': 'page', 'frame': frame} if frame else {'mode': 'page'}
        if browse:
            query['browse'] = True
        if front:
            query['front'] = True
        return self._checked_page(self.engine.ui(query), frame)

    @staticmethod
    def _checked_page(state, frame=''):
        if state.get('status') != 'page':
            raise EngineError(state['status'])
        page = state['page']
        if page['frame'] != ('same:' + frame if frame else 'main') or not (
            page['origin'].startswith(('https://', 'http://')) or chrome_page(page['origin'])
            or page['origin'] in ('file://', 'about:')
        ):
            raise EngineError('unsupported_page')
        return page

    def observe(self, origin):
        if isinstance(origin, str) and origin not in self._visited:
            self.visit(origin)

    def visit(self, origin):
        """Only the browser-observed public origin can start a local site extension."""
        if not isinstance(origin, str) or not origin.startswith(('https://', 'http://')):
            return None
        try:
            manual = self.view.covers_origin(origin)
            extension = self.catalog.extension(origin, create=not manual)
            if extension:
                self._visited.add(origin)
            return extension
        except (OSError, ValueError, TypeError, sqlite3.Error):
            # A learning failure is not a navigation failure or permission to replay a click.
            return None

    def capabilities(self):
        state = self.engine.ui(dict(mode='page', cli_helpers=True))
        if state.get('status') != 'page' and state.get('cli_helpers'):
            return dict(status='available', interruption=state['status'], packages=[],
                        cli_helpers=state['cli_helpers'], cli_parameters=state['cli_parameters'])
        page = self._checked_page(state)
        entries = self._packages(page)

        def interactive_effects(package):
            # A declaration (or a scheduled grant) is not an interactive contract.
            effects = {}
            for job in package.get('automations', ()):
                pin = (package['id'], package['version'], job)
                scopes = {effect for name, version, action, effect in self.automations
                          if (name, version, action) == pin}
                try:
                    rule = reviewed(self.view, page['origin'], page['path'], *pin)
                except EngineError as error:
                    if str(error) != 'automation_needs_review':
                        raise
                    rule = None
                if rule:
                    scopes.add(rule['effect'])
                if scopes:
                    effects[job] = sorted(scopes)
            return effects

        return dict(
            status='available',
            origin=page['origin'],
            cli_helpers=state.get('cli_helpers', []),
            cli_parameters=state.get('cli_parameters', {}),
            packages=[
                dict(
                    id=p['id'],
                    version=p['version'],
                    format=p['format'],
                    controls=list(p.get('controls', {})),
                    requires={'read_site': ['account', 'target']} if p['format'] == 1 else {
                        name: [field for field in ('account', 'target') if field in control]
                        for name, control in p.get('controls', {}).items()
                    },
                    automations=p.get('automations', []),
                    interactive_effects=interactive_effects(p),
                )
                for p in entries
            ],
            site_extension=self.visit(page['origin']) if not page.get('front') else None,
            learned=self.catalog.list(page['origin']),
            chrome_controls=self.catalog.list(CHROME),
            chrome_recipes=[dict(id=code, name=_recipe_name(steps), steps=[s['action'] for s in steps])
                            for code, steps in self.catalog.recipes(CHROME).items()],
            drafts=self.catalog.drafts(page['origin']),
            recipes=[dict(id=code, name=_recipe_name(steps), steps=[s['action'] for s in steps])
                     for code, steps in self.catalog.recipes(page['origin']).items()],
        )

    def manage(self, operation, origin, identifier=None, suggestions=None, *, recipes=None, path=None, package=None,
               version=None, origins=None, job=None, url=None, inputs=None, profiles=None, accounts=None, account=None):
        page = None if origin == CHROME else self.page()
        if page and page['origin'] != origin:
            raise EngineError('origin_changed')
        if operation in ('bind_monitor', 'list_automation_profiles', 'set_automation_profiles'):
            if not page or not package or not job or not os.environ.get('HERMES_HOME'):
                raise EngineError('invalid_catalog_operation')
            url = url or origin + page['path']
            if url != origin and not url.startswith(origin + '/'):
                raise EngineError('origin_changed')
            device = self.identity.device
            # Keep the existing binding files in plugin data and the launchers in this Hermes home.
            with PackageView(self.identity.workspace, binding_home=os.environ['HERMES_HOME']).activate():
                if operation == 'bind_monitor':
                    script = bind_monitor(package, job, url=url, account=account, device=device,
                                          profile=self.identity.profile)
                    return dict(status='updated', script=script)
                if operation == 'list_automation_profiles':
                    rows = list_automation_profiles(package, job, url=url, device=device, inputs=inputs)
                    return dict(status='available', profiles=rows)
                if self.profile_list is None:
                    raise EngineError('profile_list_unavailable')
                inventory = dict(success=True, device=device, profiles=[dict(id=p.id) for p in self.profile_list(device)])
                result = set_automation_profiles(package, job, url=url, inventory=inventory,
                                                 profiles=profiles, accounts=accounts, inputs=inputs)
                return dict(status='updated', **result)
        if operation in ('list_sites', 'install_site', 'restore_site', 'disable_site', 'remove_site'):
            if not page:
                raise EngineError('invalid_catalog_operation')

            def js(expression):
                return self.engine.upstream(page, dict(helper='js', args=[expression])).get('output')

            with self.view.activate():
                if operation == 'list_sites':
                    return dict(status='available', packages=list_sites(),
                                site_extension=self.catalog.extension(origin))
                if operation == 'install_site' and path:
                    change = install_site(js, path)
                elif operation == 'restore_site' and package and version:
                    change = restore_site(js, package, version, origins=origins)
                elif operation == 'disable_site' and package:
                    change = disable_site(package)
                elif operation == 'remove_site' and package:
                    change = remove_site(package)
                else:
                    raise EngineError('invalid_catalog_operation')
            return dict(status='updated', **change)
        if operation in ('pause', 'resume', 'forget'):
            self.catalog.configure(origin, operation, identifier)
            self._sequence.pop(origin, None)
            self._visited.discard(origin)
        elif operation == 'export':
            return dict(status='exported', **self.catalog.export_bundle(origin))
        elif operation in ('import', 'correction'):
            self.catalog.suggest(origin, suggestions, source=operation, recipes=recipes)
        elif operation == 'restore':
            if package or version:
                if not (package and version) or identifier is not None:
                    raise EngineError('invalid_catalog_operation')
                self.catalog.restore_extension(origin, package, version)
                self._sequence.pop(origin, None)
                return dict(status='updated', site_extension=self.catalog.extension(origin))
            self.catalog.restore(origin, identifier)
        elif operation == 'disable':
            self.catalog.mark(origin, identifier, 'disabled')
        else:
            raise EngineError('unknown_catalog_operation')
        return dict(status='updated')

    def _packages(self, page):
        if not page['origin'].startswith(('https://', 'http://')):
            return []
        try:
            return self.view.packages(page['origin'], page['path'])
        except (KeyError, OSError, ValueError, TypeError):
            raise EngineError('package_inactive_or_changed') from None

    def dialog(self, intent, active):
        # A policy comes only from plugin settings. No inferred permission from page content.
        prefs = self.dialog_preferences
        site = prefs.get(intent.origin) if isinstance(prefs, dict) else None
        rule = site.get(intent.area) if isinstance(site, dict) else None
        expected = {'button': intent.label, 'expect': intent.expect}
        source = rule.get('title_source') if isinstance(rule, dict) else None
        if source in ('heading', 'notice'):
            expected['title_source'] = source
        if intent.frame:
            expected['frame'] = intent.frame
        if (
            rule != expected
            or not intent.area
            or intent.role != 'button'
            or intent.effect != 'navigate'
            or intent.event
            or intent.account
            or intent.object
        ):
            return {'status': 'dialog_needs_decision'}
        return self.decisions.choose(
            self.engine,
            active,
            intent.origin,
            intent.area,
            intent.label,
            intent.expect,
            frame=intent.frame,
            heading=source == 'heading',
            notice=source == 'notice',
        )

    def _effect_scope(self, intent, page):
        if intent.event:
            return intent.account, intent.effect, intent.object, intent.event
        # A public CLI call without an event can identify only a retry in this task.
        # Never store its arguments or claim the identity of a scheduled operation.
        task = key('public-cli', self.identity.conversation, self.identity.task)
        named = intent.expect and (intent.action or intent.label)
        step = key(page['path'], intent.area, intent.action, intent.label, intent.expect, None if named else intent.cli)
        return task, intent.effect, step, task

    def _receipt_key(self, intent, page):
        # A strategy change may check the original receipt, not issue a new write.
        return key(self.engine.target, intent.origin, self._effect_scope(intent, page),
                   intent.frame, intent.area, intent.expect)

    def can_reconcile(self, intent):
        if not isinstance(self.outstanding, tuple) or len(self.outstanding) != 4:
            return False
        fingerprint, page, _, _ = self.outstanding
        # run() binds a plain CLI request to the observed origin. Use the
        # original binding for retries, never the page we happen to be on now.
        if intent.cli and not intent.origin:
            intent = replace(intent, origin=page['origin'])
        return fingerprint == self._receipt_key(intent, page) or fingerprint == key(self.engine.target, vars(intent))

    def reconcile(self, intent, active):
        # A failed write admits *only* its original read-only predicate. Never go through workflow/resolve.
        if not self.can_reconcile(intent):
            raise EngineError('task_unconfirmed')
        _, page, packages, spec = self.outstanding
        if not active():
            return 'held'
        observed = self.page()
        if (observed['origin'], observed['path']) != (page['origin'], page['path']):
            return 'held'

        def current():
            if not active() or not self.can_reconcile(intent):
                return False
            return self.page() == observed and self._packages(observed) == packages

        if not current():
            return 'held'
        state = self.engine.ui(spec)['status']
        if state != 'verified':
            return 'held' if state == 'ready' else state
        if not current() or self.engine.ui(spec)['status'] != 'verified' or not current():
            return 'held'
        if not confirm_existing(self.identity.workspace, page['origin'], *self._effect_scope(intent, page)):
            return 'held'
        self.outstanding = None
        return 'verified'

    def run(self, intent, *, active=lambda: True):
        self.last_landing = None
        if not active():
            return {'status': 'inactive'}
        if intent.steps or intent.recipe:
            return self._recipe(intent, active)
        if intent.action == 'dialog.choose':
            return self.dialog(intent, active)
        if not self.decisions.reconcile(self.engine, active):
            raise EngineError('dialog_outcome_pending')
        if intent.surface == 'chrome':
            from .chrome_ui import operate

            return operate(self.identity, self.engine, intent, active, self.catalog, self._record_step)
        if intent.cli and not intent.origin and not intent.action:
            # The CLI can inspect task tabs even when there is no readable document.
            helper = intent.cli.get('helper')
            tab_info = helper in ('current_tab', 'list_tabs')
            read = (tab_info and intent.effect == 'read'
                    and not (intent.account or intent.object or intent.parameters or intent.event))
            tab_action = helper in ('new_tab', 'switch_tab', 'close_tab', 'activate_tab')
            if read or (not intent.expect and (tab_info or tab_action)):
                target = self.engine.target
                result = self.engine.upstream(None, intent.cli)
                if read and result['status'] == 'dispatched':
                    if not active() or self.engine.target != target:
                        return dict(route='browser_use', status='inactive')
                    reply = dict(result, route='browser_use', status='verified', target=target)
                    return _project(reply, intent.columns) if intent.columns else reply
                return dict(route='browser_use', **result)
        count = 0
        # A menu can be a dialog. Inspect its own controls or follow a public
        # link in it, without opening the underlying page to other operations.
        inspector = (intent.effect == 'read' and intent.action not in ('read_controls', 'read_page')
                     and not (intent.cli or intent.frame or intent.profile_target)
                     and intent.origin not in self.dialog_preferences)
        front = not (intent.frame or intent.cli or intent.account or intent.object) and (
            (intent.effect == 'read' and intent.action == 'read_controls') or
            (intent.effect == 'navigate' and intent.role == 'link' and intent.origin not in self.dialog_preferences)
        )
        # Browsing a form isn't a claim that a verified workflow has finished.
        browse = bool(intent.cli or intent.action in ('read_controls', 'read_page')
                      or (intent.effect == 'navigate' and not intent.expect))
        try:
            page = self.page(intent.frame, front=front or inspector, browse=browse)
        except EngineError as exc:
            if str(exc) != 'dialog_pending' or not self.dialog_preferences:
                raise
            # Only preflight may resolve a preference. Execute the site action once.
            count = self.decisions.prioritize(
                self.engine,
                active,
                self.dialog_preferences,
                self.engine.ui({'mode': 'page'}),
                required_origin=intent.origin,
            )
            if not count or not active():
                raise EngineError('dialog_pending') from None
            page = self.page(intent.frame, browse=browse)
        if intent.cli and not intent.origin:
            intent = replace(intent, origin=page['origin'])
        result = self._run_site(intent, active, page)
        if intent.ref and result['status'] in ('stale_reference', 'no_control', 'stale'):
            # The guarded lookup failed before dispatch. Return choices, never
            # substitute a new target or repeat the operation.
            fresh = self.read_public(page, self._packages(page), active, intent.area, '', compact=True)
            if fresh['status'] == 'verified':
                result = dict(fresh, status='stale_reference')
        if count:
            result['decisions'] = result.get('decisions', 0) + count
        return _project(result, intent.columns) if intent.columns else result

    def _record_step(self, site, action, variant, generation):
        # Another task may have forgotten the site since our last step.
        previous, tabs = self._sequence.get(site, (None, None))
        if previous != generation:
            tabs = {}
            self._sequence[site] = (generation, tabs)
        sequence = tabs.setdefault(self.engine.target, [])
        sequence.append((action, variant))
        self.catalog.sequence(site, self.identity.task, [n for n, v in sequence],
                              variants=[v for n, v in sequence], generation=generation)

    @staticmethod
    def _bind_steps(intent, plan):
        params = intent.parameters or {}
        if set(params) - {'step_' + str(i) for i in range(len(plan))}:
            raise EngineError('invalid_intent')
        steps = []
        for i, saved in enumerate(plan):
            arg = params.get('step_' + str(i))
            if intent.surface == 'chrome':
                action, _, name = saved['action'].partition('.')
                values = dict(surface='chrome', action=action, name=name)
                if arg is not None:
                    values['parameters'] = arg
                if not name or (action in ('fill', 'scroll') and arg is None):
                    return None
                steps.append(Intent.parse(values))
            else:
                # Public receipts are supplied anew. Never persist the site's
                # heading, a form value, account or an earlier task's arguments.
                if isinstance(arg, str):
                    arg = dict(expect=arg)
                if not isinstance(arg, dict) or not arg.get('expect'):
                    return None
                if (set(arg) - {'expect', 'expect_role', 'frame', 'area'}
                        or arg.get('expect_role', '') not in ('', 'link', 'button')
                        or any(not isinstance(v, str) or not v.strip() or not v.isprintable()
                               or len(v) > 512 for v in arg.values())):
                    raise EngineError('invalid_intent')
                steps.append(Intent(intent.origin, saved['action'], '', **arg))
        return steps

    def _recipe(self, intent, active):
        site = intent.origin
        available = self.catalog.recipes(site)
        steps = [Intent.parse(values) for values in intent.steps or ()]
        code = intent.recipe
        if code not in available:
            name = code or ' > '.join(s.action + '.' + s.name if s.surface == 'chrome' else s.action for s in steps)
            matches = [k for k, plan in available.items() if _recipe_name(plan) == name]
            if len(matches) != 1:
                return {'status': 'conflict' if matches else 'inactive' if code else 'no_recipe'}
            code = matches[0]
        plan = available[code]
        if intent.steps is None:
            steps = self._bind_steps(intent, plan)
            if not steps:
                return {'status': 'recipe_steps_required'}
        if len(plan) != len(steps):
            return {'status': 'inactive'}
        if intent.surface == 'chrome':
            if any(step.surface != 'chrome' or not step.name or step.label
                   or step.action + '.' + step.name != saved['action']
                   or key(saved['action'], '') != saved['variant'] for step, saved in zip(steps, plan)):
                return {'status': 'recipe_mismatch'}
        elif any(step.origin != site or step.action != saved['action'] or step.steps or step.recipe or step.cli or step.ref
                 or step.profile_target for step, saved in zip(steps, plan)):
            return {'status': 'recipe_mismatch'}
        target = self.engine.target
        run = target, site, code
        generation = self.catalog.policy(site)[1]
        # The recipe ID already pins actions and variants. A caller may supply
        # full steps after a compact lookup misses, but not change prior effects.
        signatures = [key(generation, s.effect, s.account, s.object, s.event, s.frame,
                          s.area, s.expect, s.expect_role, s.package, s.parameters) for s in steps]
        previous = self._progress.get(run, [])
        done = len(previous)
        if signatures[:done] != previous:
            return dict(status='recipe_mismatch', completed=done)
        for step, saved in zip(steps[done:], plan[done:]):
            if (not active() or self.engine.target != target or self.catalog.policy(site)[1] != generation
                    or self.catalog.recipes(site).get(code) != plan):
                return dict(status='inactive', completed=done)
            if intent.surface == 'chrome':
                result = self.run(step, active=active)
                if not result.get('verified'):
                    return dict(result, status='unconfirmed', completed=done)
            else:
                if not self.decisions.reconcile(self.engine, active):
                    return dict(status='dialog_outcome_pending', completed=done)
                page = self.page(step.frame)
                if page['origin'] != site:
                    return dict(status='origin_changed', completed=done)
                if not step.label:
                    # Reconstruct only public navigation with the exact saved
                    # fingerprint. A missing label never becomes a guessed click.
                    view = self.read_public(page, self._packages(page), active, step.area, '')
                    if view['status'] != 'verified':
                        return dict(status=view['status'], completed=done)
                    choices = [r for r in view['content'] if r['role'] in ('button', 'link')
                               and scope(page, step.action, r['role'], r['label'], step.area) == saved['variant']]
                    if len(choices) != 1:
                        return dict(status='conflict' if choices else 'recipe_steps_required', completed=done)
                    step = replace(step, role=choices[0]['role'], label=choices[0]['label'])
                result = self._run_site(step, active, page, expected=saved['variant'])
                if result['status'] != 'verified':
                    return dict(result, completed=done)
            done += 1
            self._progress[run] = signatures[:done]
        del self._progress[run]
        return dict(status='verified', completed=done, route='recipe')

    def _catalog_click(self, intent, page, packages):
        # Only a plain left click has the same meaning as a navigation button.
        # Do not infer intent from scripts, other gestures or private form fields.
        def single_click(x, y, button='left', clicks=1):
            if button == 'left' and clicks == 1 and all(type(v) in (int, float) for v in (x, y)):
                return [x, y]

        try:
            point = single_click(*intent.cli.get('args', []), **intent.cli.get('kwargs', {}))
        except TypeError:
            return intent  # Let the installed CLI handle a different signature.
        if not point:
            return intent
        controls = [dict(action=name, selectors=c['selectors']) for p in packages
                    for name, c in p.get('controls', {}).items() if not ('account' in c or 'target' in c)]
        choices = self.catalog.navigation_choices(page['origin'])
        if not controls and not choices:
            return intent
        hit = self.engine.ui(dict(mode='point_control', page=page, point=point, area=intent.area, controls=controls))
        if hit['status'] == 'no_control':
            return intent
        if hit['status'] != 'matched':
            raise EngineError(hit['status'])
        names = set(hit['actions']) or {
            name for name, variant in choices
            if scope(page, name, hit['role'], hit['label'], intent.area) == variant
        }
        if not names:
            return intent
        if len(names) != 1 or (intent.label and intent.label != hit['label']):
            raise EngineError('ambiguous_control')
        return replace(intent, action=names.pop(), role=hit['role'], label=hit['label'])

    def _run_site(self, intent, active, page, *, expected=None):
        self.last_landing = None
        if intent.origin != page['origin']:
            return {'status': 'origin_changed'}
        if not page.get('front') and not page.get('form') and not intent.frame:
            self.observe(page['origin'])
        click = (intent.cli and not intent.action and intent.effect == 'navigate'
                 and not (intent.frame or intent.account or intent.object) and intent.cli.get('helper') == 'click_at_xy')
        if (intent.cli and not click and not intent.action and not intent.expect
                and intent.effect not in ('draft', 'submit', 'transfer')):
            return dict(route='browser_use', **self.engine.upstream(page, intent.cli))
        packages = self._packages(page)
        node = None
        repair = None
        if intent.ref:
            snapshot = self._snapshots.get(self.engine.target)
            if not snapshot or snapshot['page'] != page or snapshot['area'] != intent.area:
                return {'status': 'stale_reference'}
            bound = snapshot['refs'].get(intent.ref)
            if not bound or (intent.label and intent.label != bound['label']):
                return {'status': 'stale_reference'}
            node = bound['node']
            intent = replace(intent, role=bound['role'], label=bound['label'])
            repair = snapshot.get('repair')
        if click:
            intent = self._catalog_click(intent, page, packages)
        # Existing package contracts describe top-level routes, not embedded documents.
        if intent.frame and intent.effect == 'read':
            label = intent.label if intent.action == 'read_controls' else None
            return self.read_public(page, packages, active, intent.area, label,
                                    compact=intent.compact, since=intent.since)
        if intent.frame and packages:
            return {'status': 'frame_contract_required'}
        controls = [
            (p, p['controls'][intent.action]) for p in packages if intent.action in p.get('controls', {})
        ]
        if len(controls) > 1:
            return {'status': 'conflict'}
        package, control = controls[0] if controls else (None, {})
        # An explicit Site Extensions call names the installed package and job.
        # It must never fall through to a similarly named button.
        # Without a stated outcome a point identifies a button, not a whole workflow.
        workflows = packages if not click or intent.expect else ()
        flows = [
            (p, self.automations[(p['id'], p['version'], intent.action, intent.effect)])
            for p in workflows
            if intent.action in p.get('automations', ())
            and (p['id'], p['version'], intent.action, intent.effect) in self.automations
        ]
        if page.get('front') and (flows or control):
            return {'status': 'dialog_pending'}
        for item in workflows:
            if intent.action in item.get('automations', ()) and not any(entry[0] == item for entry in flows):
                run = workflow(self, page, item, intent)
                if run is not None:
                    flows.append((item, run))
        if len(flows) > 1 or (flows and package and flows[0][0] != package):
            return {'status': 'conflict'}
        if flows and node:
            return {'status': 'conflict'}
        if intent.package and (not flows or flows[0][0]['id'] != intent.package):
            return {'status': 'inactive'}
        if not intent.expect and (expected or flows):
            return {'status': 'invalid_intent'}
        reading = intent.effect == 'read'
        if page.get('front'):
            # Keep public controls and links separate from reviewed dialog reads.
            if flows and (not reading or intent.action == 'read_controls'):
                return {'status': 'dialog_pending'}
            if reading and not flows and intent.action != 'read_controls':
                return {'status': 'dialog_pending'}
        if expected and (reading or flows):
            return {'status': 'recipe_mismatch'}
        if intent.parameters and not flows:
            return {'status': 'read_contract_required' if reading else 'automation_parameters_unmatched'}
        if not flows and (intent.profile_target or (intent.effect == 'transfer' and not intent.cli)):
            return {'status': 'read_contract_required' if reading else 'automation_parameters_unmatched'}
        if reading and not flows and intent.action == 'read_site':
            matches = [p for p in packages if p['format'] == 1]
            if len(matches) != 1:
                return {'status': 'conflict' if matches else 'no_package'}
            for field, value in (('account', intent.account), ('target', intent.object)):
                if not value.strip():
                    return {'status': field + '_required'}
            package = matches[0]
            catalog = package['catalog']
            control = dict(account=catalog['account'], target=catalog['item'], selectors=[catalog['control']])
            if not active():
                return {'status': 'inactive'}
            target = self.engine.target
            match = self.engine.ui(dict(mode='match', page=page, control=control,
                                        account=intent.account, object=intent.object))
            if match['status'] != 'matched':
                return match
            status = self._read_status(active, target, page, packages)
            if status != 'verified':
                return {'status': status}
            return dict(route='control', package=package['id'], version=package['version'],
                        status=status, evidence='matched')
        if intent.cli and not flows and not control:
            # A learned navigation cannot substitute a read, editor operation or transfer.
            if intent.effect != 'navigate' or self.catalog.lookup(
                    page['origin'], scope(page, intent.action, intent.role, intent.label, intent.area)) is None:
                return self._cli(intent, page, packages, active)
        if control or not (flows or reading):
            for field, value in (('account', intent.account), ('target', intent.object)):
                if bool(value.strip()) != (field in control):
                    return {'status': field + '_scope_mismatch'}
        if control and not flows and intent.cli and intent.effect != 'navigate':
            if 'code' in intent.cli:
                # A script supplies its own action, not its own proof of the account or item.
                scope_only = {k: control[k] for k in ('account', 'target') if k in control}
                return self._cli(intent, page, packages, active, control=scope_only or None)
            reply = self._cli(intent, page, packages, active, control=control)
            return dict(reply, package=package['id'], version=package['version'], control=intent.action)
        if reading and not flows:
            # A public content read must never turn a missing inspector into
            # a click, an account assertion or a claim of editor readiness.
            if (intent.account or intent.object or intent.parameters
                    or any(intent.action in p.get('automations', ()) for p in packages)):
                return {'status': 'read_contract_required'}
            label = intent.label if intent.action == 'read_controls' else None
            return self.read_public(page, packages, active, intent.area, label,
                                    compact=intent.compact, since=intent.since)
        if not flows and intent.effect in ('draft', 'submit') and not ('account' in control and 'target' in control):
            return {'status': 'unverified_scope'}
        site = page['origin']
        variant = scope(page, intent.action, intent.role, intent.label, intent.area)
        learn = not flows and not page.get('form')
        if control or intent.effect != 'navigate':
            variant = key(variant, intent.effect, bool(intent.account), bool(intent.object),
                          package['id'] if package else None, package['version'] if package else None)
        if expected and variant != expected:
            return {'status': 'recipe_mismatch'}
        paused, generation = self.catalog.policy(site)
        candidate = self.catalog.lookup(site, variant) if learn and not control else None
        if candidate is None and learn and self.catalog.blocked(site, variant):
            learn = False
        spec = dict(
            page=page,
            frame=intent.frame,
            control=control,
            role=intent.role,
            label=intent.label,
            area=intent.area,
            effect=intent.effect,
            account=intent.account,
            object=intent.object,
            expect=intent.expect,
        )
        if intent.expect_role:
            spec['expect_role'] = intent.expect_role
        if node:
            spec['node'] = node
        route = 'automation' if flows else 'control' if control else 'learned' if candidate else 'dom'
        result = {'route': route}
        if package or flows:
            source = package or flows[0][0]
            result.update(package=source['id'], version=source['version'])

        def valid():
            if not active() or self._packages(page) != packages:
                return False
            if candidate or (expected and spec.get('discover')):
                if self.catalog.policy(site)[1] != generation:
                    return False
                if not spec.get('discover'):
                    return self.catalog.lookup(site, variant) == candidate
                if expected and self.catalog.blocked(site, variant, spec.get('resolved')):
                    return False
            return True

        def proof():
            receipt = self.engine.ui(dict(spec, mode='proof'))
            if (receipt['status'] == 'origin_changed' and 'destination' in spec and receipt.get('origin')
                    and self.engine.target == target and active()):
                result['origin'] = receipt['origin']
            if receipt['status'] == 'verified' and receipt.get('landing') and not flows:
                self.last_landing = (receipt['landing'], intent.expect, intent.area)
            return receipt

        def resolve():
            match = self.engine.ui(dict(spec, mode='resolve'))
            if match['status'] in ('no_control', 'stale') and control:
                spec['discover'] = True
                prior = self.catalog.lookup(site, variant) if learn else None
                if prior:
                    spec['locator'] = prior['locator']
                    match = self.engine.ui(dict(spec, mode='resolve'))
                    if match['status'] in ('no_control', 'stale'):
                        del spec['locator']
                result['route'] = 'learned' if 'locator' in spec else 'dom_repair'
            if match['status'] in ('no_control', 'stale') and spec.get('discover') and 'locator' not in spec:
                match = self.engine.ui(dict(spec, mode='resolve'))
            if match['status'] == 'matched':
                spec['resolved'] = match['locator']
            return match['status']

        if reading:
            # A reviewed read step checks the account and live state itself, without
            # requiring a namesake button. A matching heading alone is not evidence.
            item, read = flows[0]
            target = self.engine.target

            def current():
                return (valid() and self.engine.target == target
                        and self.page(front=bool(page.get('front'))) == page and active())

            if control:
                state = proof()['status']
                if state not in ('ready', 'verified'):
                    return dict(result, status=state)
            identity, source = self.view.step(site, page['path'], item['id'], intent.action)
            outcome = read(identity, source, intent, current)
            if isinstance(outcome, dict):
                for field in ('new', 'own', 'duplicates', 'pages', 'count'):
                    if type(outcome.get(field)) is int:
                        result[field] = outcome[field]
                outcome = outcome['status']
            if outcome == intent.expect and outcome in ('ready', 'verified'):
                return dict(result, status='verified', evidence=outcome)
            if outcome in ('ready', 'verified', 'completed', 'dispatched'):
                outcome = 'evidence_mismatch'
            return dict(result, status=outcome)

        target = self.engine.target
        public = intent.effect == 'navigate' and not (
            flows or intent.frame or intent.account or intent.object
        )
        press = (site, page['document'], page['path'], intent.area, intent.role, intent.label)
        if public and self._unconfirmed_press.get(target) == press:
            # Renaming a request is not permission to repeat a click.
            status = proof()['status']
            if status == 'verified':
                del self._unconfirmed_press[target]
            return dict(result, status='already_dispatched' if status == 'ready' else status)
        if candidate:
            # Only a local, package-free navigation can have a candidate. Its
            # proof and resolution run inside the guarded act, not as two reads.
            spec.update(locator=candidate['locator'], resolved=candidate['locator'])
            before = 'pending'
        else:
            before = proof()['status']
            if before not in ('ready', 'verified'):
                return dict(result, status=before)
            if not valid():
                return dict(result, status='inactive')
            if before != 'verified' and not flows:
                state = resolve()
                if state != 'matched':
                    return dict(result, status=state)

        dispatched = False
        last = None

        def act():
            nonlocal dispatched, last
            if not valid():
                last = 'inactive'
                return NOT_DISPATCHED
            if intent.effect != 'navigate':
                # This callback is entered only after effect() has durably recorded the intent.
                self.outstanding = (
                    self._receipt_key(intent, page),
                    page,
                    packages,
                    dict(spec, mode='proof'),
                )
            if flows:
                p, flow = flows[0]
                identity, source = self.view.step(site, page['path'], p['id'], intent.action)
                last = flow(identity, source, intent, valid)
                if isinstance(last, dict):
                    result['evidence'] = last['status']
                    if 'count' in last:
                        result['count'] = last['count']
                    last = 'dispatched'
            else:
                step = dict(spec, mode='act')
                if learn and intent.role == 'link' and not intent.frame:
                    step['reveal'] = secrets.token_hex(16)
                reply = self.engine.ui(step)
                last = reply['status']
                if last == 'link_destination':
                    href = reply['href']
                    self.engine.validate_navigation(href)
                    if self.admit_navigation:
                        error = self.admit_navigation(dict(action='open', url=href))
                        if error:
                            last = error
                            return
                    if self.engine.target != target or not valid():
                        last = 'inactive'
                        return
                    step = dict(step, destination=href)
                    spec['destination'] = href
                    reply = self.engine.ui(step)
                    last = reply['status']
                    if last in ('stale', 'no_control'):
                        last = 'state_changed'
                if last == 'revealed':
                    # The first call scrolled but didn't click. Reacquire all
                    # authority before the single follow-up; no repair or retry.
                    mark = reply.get('mark')
                    if (
                        'reveal' not in step
                        or not isinstance(mark, str)
                        or not re.fullmatch('[0-9a-f]{64}', mark)
                        or self.engine.target != target
                        or not valid()
                        or self.catalog.policy(site)[1] != generation
                    ):
                        last = 'inactive'
                        return
                    last = self.engine.ui(dict(step, afterReveal=mark))['status']
                    if last in ('revealed', 'verified', 'stale', 'no_control'):
                        last = 'state_changed'
            dispatched = last == 'dispatched'

        def inspect():
            if dispatched and result.get('evidence') == intent.expect:
                return 'verified' if self.engine.target == target and valid() else 'inactive'
            if dispatched and intent.effect == 'navigate' and not active():
                # A child may already be in front. Do not probe underneath
                # it or treat the opener's heading as a completed login.
                return 'inactive'
            receipt = proof()
            status = receipt['status']
            if dispatched:
                # Render a stalled background transition without activating the tab or clicking again.
                focus = nullcontext()
                if (status == 'ready' and receipt.get('hidden') and intent.effect == 'navigate'
                        and self.engine.target == target and active()):
                    focus = self.engine.relay.temporary_focus(lambda: {'targetId': self.engine.target})
                with focus:
                    until = self.clock() + 1.5
                    while intent.expect and status == 'ready' and self.clock() < until and active():
                        time.sleep(0.08)
                        status = proof()['status']
                # A site step can bring up a decision before it renders its receipt.
                # Resolve configured choices, then inspect, never call act() again.
                if status == 'dialog_pending' and self.dialog_preferences and active() and not intent.frame:
                    try:
                        count = self.decisions.prioritize(
                            self.engine,
                            active,
                            self.dialog_preferences,
                            self.engine.ui({'mode': 'page'}),
                            required_origin=intent.origin,
                        )
                    except EngineError as error:
                        if str(error) not in ('dialog_pending', 'dialog_outcome_pending'):
                            raise
                        return str(error)
                    if count:
                        result['decisions'] = count
                    status = proof()['status'] if active() else 'inactive'
            return status

        if intent.effect != 'navigate':
            self.outstanding = None
            try:
                status = effect(
                    self.identity.workspace,
                    site,
                    *self._effect_scope(intent, page),
                    active=valid,
                    inspect=inspect,
                    act=act,
                )['status']
            except Exception:
                if self.outstanding is not None:
                    raise EngineError('outcome_unknown') from None
                raise
            # A late receipt after dispatch needs the same proof as a lost reply.
            # A hold already in the ledger did not dispatch this task's action.
            if status == 'not_dispatched':
                status = last
            if status != 'held' or not dispatched:
                self.outstanding = None
        elif before == 'verified':
            status = 'verified'
        else:
            act()
            # Only these two synchronous locator misses occur before click.
            # Never repair a failed receipt, a conflict or an uncertain dispatch.
            if candidate and last in ('no_control', 'stale'):
                if not valid():
                    return dict(result, status='inactive')
                del spec['locator'], spec['resolved']
                spec['discover'] = True
                result['route'] = 'dom_repair'
                state = resolve()
                if (state == 'no_control' and intent.expect and not paused and not node
                        and candidate['state'] == 'active' and intent.effect == 'navigate'):
                    # Only a proven miss *before* dispatch can invite a new choice.
                    choices = self.read_public(page, packages, valid, intent.area, '', compact=True)
                    if choices['status'] == 'verified':
                        rows = [r for r in choices['content'] if r['role'] == intent.role and 'ref' in r]
                        if rows:
                            self._snapshots[target]['repair'] = (
                                variant, generation, intent.action, intent.role, intent.expect, intent.expect_role
                            )
                            return dict(result, status=state, content=rows)
                if state != 'matched':
                    return dict(result, status=state)
                act()
            status = inspect() if dispatched else last
            if dispatched:
                self._unconfirmed_press.pop(target, None)
            if dispatched and (status == 'missing_area' or (status == 'origin_changed' and 'destination' in spec)):
                # A replaced form or a redirect is not a receipt or permission to click again.
                result['dispatched'] = True
            if status == 'ready':
                status = 'unconfirmed'
                if dispatched and public:
                    self._unconfirmed_press[target] = press
                    result['dispatched'] = True
                # A menu can show a different caption or role. Report only
                # matching controls, never count a partial match as a receipt.
                if (dispatched and intent.expect_role and not (flows or control or intent.frame)
                        and valid() and self.engine.target == target):
                    observed = self.read_public(page, packages, valid, intent.area, intent.expect)
                    if observed['status'] == 'verified':
                        result['content'] = observed['content']
        if dispatched and status == 'verified' and valid() and learn and not paused:
            learned = self.catalog.record(
                site, variant, intent.action, spec['resolved'], page['document'], generation
            )
            if learned:
                result['learning'] = learned
                if (repair and repair[0] != variant and not control
                        and repair[1:] == (generation, intent.action, intent.role, intent.expect, intent.expect_role)):
                    self._snapshots[target].pop('repair', None)
                    self.catalog.repair_recipes(site, repair[0], variant, generation)
                self._record_step(site, intent.action, variant, generation)
        return dict(result, status=status)

    def _compact(self, target, page, area, label, reply, since):
        previous = self._snapshots.get(target)
        rows, refs = reply['content'], {}
        context = (page, area, label, reply.pop('viewport', None))
        for row in rows:
            node = row.pop('node', None)
            if node:
                ref = key(self._salt, target, context, node, row)[:12]
                refs[ref] = dict(node=node, label=row['label'], role=row['role'])
                row['ref'] = ref
        snapshot = secrets.token_hex(6)
        self._snapshots[target] = dict(id=snapshot, context=context, page=page, area=area,
                                       rows=rows, refs=refs)
        reply.update(snapshot=snapshot, delta=False)
        if previous and since == previous['id'] and previous['context'] == context:
            old = previous['rows']
            # A diff by position is reliable only for the same visible list.
            if [(r['role'], r['label']) for r in old] == [(r['role'], r['label']) for r in rows]:
                changed = [dict(row, index=i) for i, row in enumerate(rows) if row != old[i]]
                if not changed or len(json.dumps(changed)) < len(json.dumps(rows)):
                    reply.update(delta=True, content=changed)

    def read_public(self, page, packages, active, area, label, *, compact=False, since=''):
        if not active():
            return {'status': 'inactive'}
        target = self.engine.target
        if label is None:
            reply = self.engine.read_page(page, area)
        else:
            query = dict(mode='controls', page=page, area=area, label=label)
            if compact or since:
                query['compact'] = True
            if page['frame'] != 'main':
                query['frame'] = page['frame'].removeprefix('same:')
            reply = dict(self.engine.ui(query), route='dom')
        if reply['status'] == 'verified':
            status = self._read_status(active, target, page, packages)
            if status != 'verified':
                return dict(route='dom', status=status)
            if compact or since:
                self._compact(target, page, area, label, reply, since)
            heading = reply.pop('heading', None)
            if heading:
                self.last_landing = (page['origin'] + page['path'], heading, '')
        return reply

    def _read_status(self, active, target, page, packages):
        # A read may finish after a tab switch, including during the final page probe.
        if not active() or self.engine.target != target:
            return 'inactive'
        observed = self.page(page['frame'].partition(':')[2], front=bool(page.get('front')),
                             browse=page.get('form', False))
        if not active() or self.engine.target != target or self._packages(page) != packages:
            return 'inactive'
        return 'verified' if observed == page else 'unconfirmed'

    def _cli(self, intent, page, packages, active, *, control=None):
        """Call the upstream helper directly or with the package's live target."""
        target = self.engine.target
        spec = dict(mode='proof', page=page, area=intent.area, expect=intent.expect)
        external = intent.effect in ('draft', 'submit', 'transfer')
        if control:
            spec.update(control=control, account=intent.account, object=intent.object)
        elif external and intent.event:
            spec.update(account=intent.account, object=intent.object)
        if intent.effect in ('navigate', 'interact') and not (intent.account or intent.object):
            spec['effect'] = intent.effect
            if intent.expect_role:
                spec['expect_role'] = intent.expect_role

        def valid():
            return active() and self.engine.target == target and self._packages(page) == packages

        def proof():
            return self.engine.ui(spec)['status'] if valid() else 'inactive'

        reply = {}

        def receipt():
            # Public CLI preflight already checks the result inside the worker
            # immediately before dispatch. A bare command has no site receipt.
            if not intent.expect or (not intent.event and not reply):
                return 'ready'
            return proof()

        def dispatch():
            if not valid() or self.page(browse=page.get('form', False)) != page:
                if external:
                    reply['status'] = 'document_changed'
                    return NOT_DISPATCHED
                raise EngineError('document_changed')
            if intent.expect and intent.effect in ('interact', 'navigate'):
                # A user may have completed this step during model latency.
                # A changed document is not permission to repeat the action.
                before = proof()
                if before != 'ready':
                    reply['status'] = before
                    return
            if external:
                self.outstanding = self._receipt_key(intent, page), page, packages, spec
            if not control and (intent.effect == 'read' or not intent.expect):
                reply.update(self.engine.upstream(page, intent.cli))
            else:
                check = dict(spec, mode='preflight')
                if control and intent.cli.get('helper') == 'click_at_xy':
                    check['point'] = True
                if intent.effect == 'read':
                    check['expect'] = ''
                reply.update(self.engine.upstream(page, intent.cli, preflight=check))
            if (reply.pop('not_dispatched', False)
                    or reply.get('status') in ('helper_unavailable', 'helper_arguments_mismatch')):
                return NOT_DISPATCHED

        if external:
            scope = self._effect_scope(intent, page)
            try:
                status = effect(self.identity.workspace, intent.origin, *scope,
                                active=valid, inspect=receipt, act=dispatch)['status']
                if status == 'not_dispatched':
                    status = reply['status']
                elif status == 'held' and not intent.event:
                    if not intent.expect and reply.get('status') == 'dispatched':
                        # Keep the unconfirmed reservation. A CLI acknowledgement
                        # alone cannot confirm a submission or permit a retry.
                        status = 'dispatched'
                    elif intent.expect and not reply:
                        self.outstanding = self._receipt_key(intent, page), page, packages, spec
                        status = self.reconcile(intent, active)
            except Exception:
                if self.outstanding is not None:
                    if not intent.expect:
                        self.outstanding = None  # No read predicate; the durable reservation remains.
                    raise EngineError('outcome_unknown') from None
                raise
            if status != 'held' or reply.get('status') != 'dispatched':
                self.outstanding = None
        else:
            dispatch()
            status = reply['status']
            if status == 'tab_closed' or (status == 'dispatched' and not intent.expect):
                return dict(route='browser_use', **reply)
            if status == 'dispatched' and intent.effect == 'read':
                status = self._read_status(active, target, page, packages)
                if status != 'verified':
                    return dict(route='browser_use', status=status)
            elif status == 'dispatched' and valid():
                after = proof()
                # A new origin is not proof of success. As with a named press,
                # let a fresh read of the same tab guide the next step.
                if after in ('ready', 'origin_changed') and 'effect' in spec:
                    return dict(route='browser_use', status='unconfirmed', dispatched=True,
                                output=reply.get('output', ''))
                status = 'verified' if after == 'verified' else 'unconfirmed'
        return dict(reply, route='browser_use', status=status, output=reply.get('output', ''))
