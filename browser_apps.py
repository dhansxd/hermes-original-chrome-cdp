"""Browser actions and the catalog for the task's original Chrome window."""
from contextlib import nullcontext
from functools import cached_property
import fcntl
import hashlib
import json
import os
import sqlite3
import uuid
from pathlib import Path

PUBLIC_BROWSER_ERROR = 'Use browser_exec with a site_control action. Use click with a named UI target.'


if __package__:
    from .catalog_files import PUBLIC_CATALOG, matches_target, origin_name, read_catalog
    from .harness_access import native_request
    from .input_guard import insert_setup
    from .file_controls import UPLOAD_HELP, chooser_upload_code, direct_upload_code, named_upload_code, upload_parameters, upload_result
    from .native_actions import NATIVE_ACTIONS, browser_url, key_target, link_click_code, native_action_code, number, read_dom_code, screenshot_code
    from .site_learning import (LEARNED_ACTIONS, activate_file_picker, cached_action, fallback, replay_control, valid_point,
                                visual_capture_code, visual_dispatch_code)
    from .remote_downloads import DownloadSource, collect as collect_download
    from .site_popups import MARKER, guarded_code, popup_result, scoped_expression
else:
    from catalog_files import PUBLIC_CATALOG, matches_target, origin_name, read_catalog
    from harness_access import native_request
    from input_guard import insert_setup
    from file_controls import UPLOAD_HELP, chooser_upload_code, direct_upload_code, named_upload_code, upload_parameters, upload_result
    from native_actions import NATIVE_ACTIONS, browser_url, key_target, link_click_code, native_action_code, number, read_dom_code, screenshot_code
    from site_learning import (LEARNED_ACTIONS, activate_file_picker, cached_action, fallback, replay_control, valid_point,
                               visual_capture_code, visual_dispatch_code)
    from remote_downloads import DownloadSource, collect as collect_download
    from site_popups import MARKER, guarded_code, popup_result, scoped_expression


class BrowserOutcome(Exception):
    def __init__(self, outcome):
        self.outcome = outcome


BROWSER_ACTIONS = ('navigate', 'type', 'read', 'screenshot', *NATIVE_ACTIONS)
WINDOW_ACTIONS = ('keep_window', 'list_windows', 'close_window')
CONTROL_ACTIONS = ('list', 'describe', 'record_missing_control', 'enable', 'disable', 'remove',
                   'upload', 'download', *BROWSER_ACTIONS, *WINDOW_ACTIONS, *LEARNED_ACTIONS)
CONTROL_FIELDS = {'action', 'app', 'params', 'session'}
CONTROL_SCHEMA = {
    'type': ['string', 'null'],
    'description': 'A JSON request for a browser action, catalog entry or kept Chrome window. '
                   'Use {"action":"navigate","params":{"url":"https://example.com"}} to open a URL and '
                   '{"action":"type","params":{"selector":"#field","text":"Hello"}} to fill one editable field. '
                   'Set clear_first to false in type params to insert without clearing. '
                   'Use {"action":"read"} to read visible text on the open page. '
                   'Read accepts selector, frame (CSS selector), and max_chars. '
                   'For a Windows download use download with target, then its receipt to collect the file. '
                   'Use inspect for element attributes, page_info for page metrics, '
                   'screenshot with optional full, max_dim and path, or events for Chrome event names. '
                   'Use scroll with dx and dy, press_key with key and modifiers, '
                   'wait with mode load, element, network_idle or seconds, and '
                   'tabs with mode list, current, open, switch, close or ensure. '
                   f'{UPLOAD_HELP} '
                   'With a page open, use {"action":"click","params":{"target":"Model picker"}} for a named control. '
                   'When the click returns a screenshot_id, repeat the same target in the same session '
                   'with that ID and point [x,y], each a fraction of the displayed image from 0 to less than 1. '
                   'Use list for catalog sites and describe with a returned origin for its named buttons. '
                   'Window actions are keep_window, list_windows and close_window. '
                   'Use the current browser session for keep_window and the returned session ID for close_window.',
}


def site_request(args):
    if args.get('code') and not args.get('site_control'):
        return native_request(args['code'])
    if args.get('code') or not args.get('site_control'):
        raise ValueError(PUBLIC_BROWSER_ERROR)
    command = args['site_control']
    if isinstance(command, str):
        try:
            command = json.loads(command)
        except ValueError as error:
            raise ValueError('Pass the site request as JSON text in site_control.') from error
    if not isinstance(command, dict) or set(command) - CONTROL_FIELDS:
        raise ValueError('Use a browser action or a catalog origin.')
    command = {key: value for key, value in command.items() if value is not None and value != ''}
    action = command.get('action', 'list')
    if action == 'set_file_input':
        raise ValueError(UPLOAD_HELP)
    if action not in CONTROL_ACTIONS:
        raise ValueError(PUBLIC_BROWSER_ERROR)
    if action in WINDOW_ACTIONS and set(command) - {'action', 'session'}:
        raise ValueError('Window actions accept only action and session.')
    if action in (*BROWSER_ACTIONS, 'upload', 'download'):
        if args.get('code') or set(command) - {'action', 'session', 'params'}:
            raise ValueError('Browser actions accept action, session and params without separate code.')
    if action in LEARNED_ACTIONS and set(command) - {'action', 'session', 'params'}:
        raise ValueError('Learned controls apply to the currently owned page.')
    return {**command, 'action': action}


READ_PAGE = r"""
((selection, limit) => {
    const elements = selection === null ? [document.body] : document.querySelectorAll(selection);
    let found = false;
    let text = '';
    for (const element of elements) {
        if (!element?.checkVisibility({visibilityProperty: true, opacityProperty: true})) continue;
        found = true;
        const visible = element.innerText?.trim();
        if (!visible) continue;
        text += (text ? '\n' : '') + visible;
        if (text.length > limit) break;
    }
    const truncated = text.length > limit;
    if (truncated) text = text.slice(0, limit).replace(/[\uD800-\uDBFF]$/, '');
    return {title: document.title, text, found, truncated};
})(SELECTION, LIMIT)
"""


def browser_action_code(command):
    action = command['action']
    params = command.get('params', {} if action not in {'navigate', 'type'} else None)
    if not isinstance(params, dict):
        raise ValueError('Browser action params must be an object.')
    if action == 'screenshot':
        return screenshot_code(params)
    if action == 'read':
        selection = params.get('selector')
        limit = params.get('max_chars', 4000)
        if (set(params) - {'selector', 'frame', 'max_chars'} or ('selector' in params and
                (not isinstance(selection, str) or not selection.strip()))):
            raise ValueError('Pass an optional CSS selector to read visible page text.')
        if type(limit) is not int or limit <= 0:
            raise ValueError('Pass a positive max_chars.')
        expression = READ_PAGE.replace('SELECTION, LIMIT', f'{json.dumps(selection)}, {limit}')
        return read_dom_code(expression, params.get('frame'))

    if action == 'navigate':
        if set(params) != {'url'}:
            raise ValueError('Pass an absolute HTTP or HTTPS URL to navigate.')
        url = browser_url(params['url'])
        # Keep the literal URL visible to Hermes's native URL policy.
        return (f'navigation = goto_url({url!r})\n'
                "if navigation.get('errorText'):\n"
                "    raise RuntimeError(navigation['errorText'])")

    if action in NATIVE_ACTIONS:
        return native_action_code(action, params)

    selector, text = params.get('selector'), params.get('text')
    clear_first = params.get('clear_first', True)
    timeout = params.get('timeout', 0)
    if (set(params) - {'selector', 'text', 'clear_first', 'timeout'}
            or not number(timeout) or timeout < 0
            or not isinstance(selector, str) or not selector.strip()
            or not isinstance(text, str) or not isinstance(clear_first, bool)):
        raise ValueError('Pass a CSS selector, text and optional boolean clear_first to type.')
    editable = (
        f'(() => {{const fields = document.querySelectorAll({json.dumps(selector)});'
        "const field = fields[0];"
        "return fields.length === 1 && (field.isContentEditable || field.tagName === 'TEXTAREA' || "
        "(field.tagName === 'INPUT' && ['text','search','email','tel','url','password','number']"
        ".includes(field.type)));})()"
    )
    wait = f'wait_for_element({selector!r}, timeout={timeout!r})\n' if timeout else ''
    return (wait + f'if js({editable!r}) is not True:\n'
            "    raise RuntimeError('Select one editable field before typing.')\n"
            f'fill_input({selector!r}, {text!r}, clear_first={clear_first!r})')


class AppHost:
    def __init__(self, provider, prepare_code, data_dir, catalog_file=None):
        self.provider = provider
        self.prepare_code = prepare_code
        self.data_dir = data_dir
        self.controls_enabled = True
        self.catalog_file = catalog_file or Path(__file__).parent / PUBLIC_CATALOG

    @cached_property
    def supplied_sites(self):
        try:
            return read_catalog(self.catalog_file)['sites']
        except (OSError, ValueError):
            return {}

    def site_directory(self, action, origin):
        catalog = self.provider.learning_catalog()
        sites = catalog.sites() if catalog is not None else {}
        bundled = self.supplied_sites
        for site in bundled:
            sites.setdefault(site, 'enabled')
        if action == 'list':
            return {'apps': [{'id': site, 'origin': site, 'name': origin_name(site),
                              'enabled': state == 'enabled', 'available': True}
                             for site, state in sorted(sites.items()) if state != 'removed']}
        origin_name(origin)
        if origin not in sites or (sites[origin] == 'removed' and action != 'enable'):
            raise ValueError('Choose a site from the button catalog.')
        if action == 'describe':
            labels = set(catalog.labels(origin) if catalog is not None else ())
            labels.update(button['target'] for button in bundled.get(origin, ()))
            return {'enabled': sites[origin] == 'enabled',
                    'app': {'id': origin, 'origin': origin, 'name': origin_name(origin),
                            'named_clicks': sorted(labels)}}
        if catalog is None or self.provider.unloading:
            raise RuntimeError('The site catalog is unavailable.')
        catalog.set_site_state(origin, action)
        return {'app': origin, 'enabled': action == 'enable', 'removed': action == 'remove'}

    def record_missing_control(self, command, session, native, context):
        params = command.get('params')
        if not isinstance(params, dict) or set(params) != {'page_or_mode', 'control', 'fallback'}:
            raise ValueError('Provide page_or_mode, control and fallback.')
        if params['fallback'] not in ('dom', 'screenshot') or not all(
                isinstance(params[k], str) and 0 < len(params[k].strip()) <= 200
                for k in ('control', 'page_or_mode')):
            raise ValueError('Provide a short control description and the observed fallback.')
        result = native({'session': session, 'code': 'print(js("location.origin"))'}, **context)
        data = json.loads(result) if isinstance(result, str) else result
        origin = data['output'].strip() if data.get('success') else ''
        origin_name(origin)
        if command.get('app', origin) != origin:
            raise ValueError('The reported site must match the current tab.')
        directory = self.data_dir()
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(directory / 'missing-controls.jsonl', os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, 'a', encoding='utf-8') as stream:
            stream.write(json.dumps({'origin': origin, **params}, ensure_ascii=False) + '\n')
        return {'success': True, 'origin': origin, 'status': 'ok'}

    def prepare_call(self, tool_name, args, task_id, **context):
        if tool_name != 'browser_exec':
            return self.provider.prepare_call(tool_name, args, task_id, **context)
        config = context.get('config')
        if config is None:
            from hermes_cli.config import load_config_readonly
            config = load_config_readonly()
        if config.get('browser', {}).get('cloud_provider') != self.provider.name:
            return None
        if not self.controls_enabled:
            return {'action': 'block', 'message': 'Enable the plugin’s tools.override capability in Hermes to use site controls.'}
        try:
            command = site_request(args)
            for step in command.get('commands', [command]):
                if step['action'] in BROWSER_ACTIONS:
                    browser_action_code(step)
                elif step['action'] == 'upload':
                    upload_parameters(step.get('params'))
            if command['action'] == '_batch':
                command = command['commands'][0]
        except ValueError as error:
            return {'action': 'block', 'message': str(error)}
        if 'session' in command:
            if args.get('session') and args['session'] != command['session']:
                return {'action': 'block', 'message': 'Use one browser session for this control.'}
            args = {**args, 'session': command['session']}
        if command['action'] == '_native_helpers':
            return self.provider.prepare_call(tool_name, {'session': args.get('session'), 'local': args.get('local')},
                                              task_id, **context)
        if command['action'] in BROWSER_ACTIONS:
            route = {'session': args.get('session'), 'local': args.get('local')}
            opens_tab = command['action'] == 'tabs' and command.get('params', {}).get('mode') in ('open', 'ensure')
            if command['action'] in {'read', 'screenshot', *NATIVE_ACTIONS} and not opens_tab:
                context.update(require_existing=True)
            return self.provider.prepare_call(tool_name, route, task_id, **context)
        if command['action'] in (*LEARNED_ACTIONS, 'upload', 'download'):
            return self.provider.prepare_call(tool_name, {'session': args.get('session')}, task_id,
                                              require_existing=True, **context)
        if command['action'] == 'record_missing_control':
            return self.provider.prepare_call(tool_name, {'session': args.get('session')}, task_id,
                                              require_existing=True, **context)
        return {'action': 'modify', 'args': {'session': args.get('session') or 'default'}}

    def execute(self, args, native, **context):
        from hermes_cli.config import load_config_readonly
        config = load_config_readonly()
        if config.get('browser', {}).get('cloud_provider') != self.provider.name:
            return native(args, **context)
        if not self.controls_enabled:
            return json.dumps({'success': False, 'error': 'Site controls require the enabled Original Chrome provider.'})
        if not context.get('task_id') or not context.get('session_id'):
            return json.dumps({'success': False, 'error': 'Site controls require the owning Hermes task and session.'})
        if args.get('local'):
            return json.dumps({'success': False, 'error': 'Site controls use the selected Original Chrome provider.'})
        try:
            command = site_request(args)
        except ValueError as error:
            return json.dumps({'success': False, 'error': str(error)})
        if command['action'] != '_batch':
            return self._execute_command(command, args, native, context)

        output = []
        for index, step in enumerate(command['commands']):
            result = self._execute_command(step, args, native, context)
            data = json.loads(result) if isinstance(result, str) else result
            if not isinstance(data, dict) or not data.get('success') or data.get('_multimodal'):
                if isinstance(data, dict):
                    data = {**data, 'completed_before': index}
                    return data if not isinstance(result, str) else json.dumps(data)
                return result
            if data.get('output'):
                output.append(data['output'])
        return json.dumps({**data, 'completed': len(command['commands']), 'output': ''.join(output)})

    def guarded_native(self, route, code, native, context, *, target='', after=False):
        def run(program):
            raw = native({**route, 'code': program}, **context)
            return json.loads(raw) if isinstance(raw, str) else raw

        original = run(guarded_code(code, target=target, after=after))
        response = original
        document = None
        seen = set()
        while notice := popup_result(response):
            document = document or notice['page']
            key = notice['kind']
            if not notice['label'] or document != notice['page'] or key in seen:
                break
            seen.add(key)
            action = {'action': 'click', 'params': {'target': notice['label']}}
            clicked = self.execute_learned(action, route, native, context, notice=notice)
            clicked = json.loads(clicked) if isinstance(clicked, str) else clicked
            if not clicked.get('success'):
                break
            response = run(guarded_code('pass' if after else code, target=target, after=after))
            if not response.get('success'):
                return json.dumps(response)
        else:
            if after and original is not response:
                original['output'] = '\n'.join(line for line in original.get('output', '').splitlines()
                                               if not line.startswith(MARKER))
                response = original
            return response if response.get('_multimodal') else json.dumps(response)
        blocked = {'success': False, 'status': 'needs_inspection', 'source': 'popup', 'reason': key,
                   'dispatched': after, 'next': 'Inspect the visible popup in this window.'}
        return json.dumps({'success': True, 'output': MARKER + json.dumps(blocked)})

    def _execute_command(self, command, args, native, context):
        try:
            if command['action'] in BROWSER_ACTIONS:
                code = browser_action_code(command)
            elif command['action'] == 'upload':
                files, upload_target = upload_parameters(command.get('params'))
        except ValueError as error:
            return json.dumps({'success': False, 'error': str(error)})
        if command['action'] in (*BROWSER_ACTIONS, '_native_helpers', *LEARNED_ACTIONS, 'upload', 'download'):
            with self.provider.lock:
                if not self.owned_browser_choice(args.get('session'), context):
                    return json.dumps({'success': False, 'error': 'Use the current owned Chrome window.'})
        if command['action'] in (*BROWSER_ACTIONS, '_native_helpers'):
            route = {key: value for key, value in args.items() if key != 'site_control'}
            guarded = False
            if command['action'] == '_native_helpers':
                code = command['code']
                guarded = command['navigates']
            elif command['action'] == 'navigate':
                guarded = True
            else:
                guarded = command['action'] in {'type', 'press_key', 'type_text'}
            code = self.prepare_code(code)
            if guarded:
                result = self.guarded_native(route, code, native, context, after=command['action'] in {'navigate', '_native_helpers'})
            else:
                result = native({**route, 'code': code}, **context)
            if guarded:
                data = json.loads(result) if isinstance(result, str) else result
                if popup := popup_result(data):
                    return json.dumps(popup)
                if command['action'] == 'press_key' and (target := key_target(data)) is not None:
                    if not target:
                        return json.dumps(fallback('Identify the focused control by its visible name.', dispatched=False))
                    return self.execute_learned({'action': 'click', 'params': {'target': target}}, args, native, context)
            return result
        if command['action'] == 'download':
            try:
                return self.download(command.get('params'), args, native, context)
            except (OSError, ValueError, RuntimeError) as error:
                return json.dumps({'success': False, 'error': str(error)})
        if command['action'] == 'upload':
            if upload_target:
                return self.execute_learned({'action': 'click', 'params': {'target': upload_target}},
                                            args, native, context, files=files)
            try:
                paths, expected = self.upload_files(files, args['session'], context)
                route = {key: value for key, value in args.items() if key != 'site_control'}
                code = direct_upload_code(paths, expected, selector=command.get('params', {}).get('selector'))
                result = self.guarded_native(route, code, native, context)
                data = json.loads(result) if isinstance(result, str) else result
                outcome = popup_result(data) or upload_result(data)
                return json.dumps(outcome) if outcome else result
            except (KeyError, OSError, RuntimeError, ValueError) as error:
                return json.dumps({'success': False, 'error': str(error)})
        if command['action'] in LEARNED_ACTIONS:
            return self.execute_learned(command, args, native, context)
        if command['action'] == 'record_missing_control':
            try:
                with self.provider.lock:
                    if not self.owned_browser_choice(args.get('session'), context):
                        raise ValueError('Use the current owned Chrome window.')
                return json.dumps(self.record_missing_control(command, args['session'], native, context))
            except (KeyError, ValueError, OSError) as error:
                return json.dumps({'success': False, 'error': str(error)})
        return self.handle({**command, 'session': args.get('session')}, **context)

    def download(self, params, args, native, context):
        if not isinstance(params, dict) or set(params) not in ({'target'}, {'receipt'}):
            raise ValueError('Provide the download button target or the receipt for an existing download.')
        session = args['session']

        def check_owner():
            with self.provider.lock:
                choice = self.owned_browser_choice(session, context)
                if choice is None:
                    raise RuntimeError('The original Chrome download window is no longer active.')
                self.provider.require_device(choice.device)
                return choice

        choice = check_owner()
        target = params.get('target')
        if 'target' in params and not (isinstance(target, str) and 0 < len(target.strip()) <= 100):
            raise ValueError('Provide a named download button.')
        command = {'action': 'click', 'params': {'target': target}}
        if choice.device == 'local':
            if 'receipt' in params:
                raise ValueError('Local Chrome saves files directly to its download directory.')
            return self.execute_learned(command, args, native, context)

        with self.provider.lock:
            sessions = self.provider._browser_sessions(session)
            if len(sessions) != 1:
                raise RuntimeError('Open the download page in the current Chrome window.')
            browser = sessions[0][1]
        token = params.get('receipt', uuid.uuid4().hex)
        if not isinstance(token, str) or uuid.UUID(hex=token).hex != token:
            raise ValueError('Use the download receipt returned for this window.')
        directory = self.data_dir() / 'downloads' / hashlib.sha256(session.encode()).hexdigest()
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        record = directory / (token + '.json')
        source = DownloadSource(browser.desktop, choice.profile.id, browser, directory, check_owner)

        def execute(code, timeout):
            check_owner()
            result = native({'session': session, 'code': code, 'timeout_s': timeout}, **context)
            data = json.loads(result) if isinstance(result, str) else result
            if not data.get('success'):
                raise RuntimeError(data.get('error') or 'Chrome could not read the download receipt.')

        def dispatch():
            result = self.execute_learned(command, args, native, context, collecting=True)
            return json.loads(result) if isinstance(result, str) else result

        if not target and not record.is_file():
            raise ValueError('This download receipt does not belong to the current task window.')
        with record.with_suffix('.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            outcome = collect_download(source, record, dispatch if target else None, execute, 2)
        outcome['receipt'] = token
        if outcome.get('_multimodal'):
            detail = json.loads(outcome['text_summary'])
            detail['receipt'] = token
            outcome['text_summary'] = json.dumps(detail)
            return outcome
        outcome.setdefault('status', 'pending' if outcome.get('pending') else 'ok')
        outcome.setdefault('success', True)
        return json.dumps(outcome, ensure_ascii=False)

    def upload_files(self, files, session, context):
        provider = self.provider

        def check_owner():
            with provider.lock:
                choice = self.owned_browser_choice(session, context)
                if choice is None:
                    raise RuntimeError('File selection requires the currently owned Chrome session.')
                provider.require_device(choice.device)
                return choice

        choice = check_owner()
        if choice.device == 'local':
            return [str(path) for path in files], [[path.name, path.stat().st_size] for path in files]

        with provider.lock:
            desktop = provider.desktop(choice.device)
            browsers = [browser for _, browser in provider._browser_sessions(session)
                        if browser.ready and not browser.closed and not browser.disconnected
                        and browser.desktop is desktop and browser.profile == choice.profile.id]
        if len(browsers) != 1 or desktop is None:
            raise RuntimeError('File selection requires the active Windows Chrome session.')
        paths = []
        for path in files:
            with path.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            paths.append(browsers[0].stage_upload(path, digest, check_owner))
        return paths, [[path.name, path.stat().st_size] for path in files]

    def execute_learned(self, command, args, native, context, *, files=None, collecting=False, notice=None):
        attempted = False
        selection_receipt = None
        first = True
        params = command.get('params')
        target = params.get('target') if isinstance(params, dict) else None
        target = ' '.join(target.casefold().split()) if isinstance(target, str) else ''

        def run_expression(expression, *, click=False, until=None, navigation_entry=False, download_url=None):
            nonlocal attempted, first, selection_receipt
            if notice and not navigation_entry:
                expression = scoped_expression(expression, notice)
            code = 'import json\n'
            if navigation_entry:
                # Read only the active entry of this task tab. Only the comparison
                # result or entry ID is returned to the caller.
                code += ("def _entry():\n"
                         "    history = cdp('Page.getNavigationHistory')\n"
                         "    return history['entries'][history['currentIndex']]\n")
                read = f'(lambda entry: {expression})(_entry())'
            else:
                read = f'js({expression!r})'
            if until is None:
                code += f'print(json.dumps({read}))'
            else:
                code += (
                    'for _attempt in range(15):\n'
                    '    try:\n'
                    f'        _observed = {read}\n'
                    '    except Exception:\n'
                    '        _observed = None\n'
                    '    if _observed == ' + repr(until) + ':\n'
                    '        break\n'
                    '    wait(.1)\n'
                    'print(json.dumps(_observed))'
                )
            if download_url is not None and not collecting:
                code = link_click_code(expression, download_url)
            if files and click:
                paths, expected = self.upload_files(files, args['session'], context)
                code = named_upload_code(expression, paths, expected)
            before = first or click
            after = not before and attempted and isinstance(until, list) and len(until) == 2
            first = False
            already_attempted = attempted
            attempted |= click
            route = {'session': args['session']}
            if not notice and command['action'] == 'click' and (before or after):
                result = self.guarded_native(route, code, native, context, target=target, after=after)
            else:
                result = native({**route, 'code': code}, **context)
            data = json.loads(result) if isinstance(result, str) else result
            if popup := popup_result(data):
                attempted = already_attempted
                raise BrowserOutcome(popup)
            if files and (selection := upload_result(data)):
                if selection.get('success'):
                    selection_receipt = selection
                    return 'verified'
                raise BrowserOutcome(selection)
            if not isinstance(data, dict) or not data.get('success'):
                raise RuntimeError('Could not verify the current page.')
            return json.loads(data['output'].strip())

        try:
            catalog = self.provider.learning_catalog()
            if command['action'] == 'click' and isinstance(params, dict) and 'screenshot_id' in params:
                return json.dumps(self.continue_visual_click(params, args, native, context), ensure_ascii=False)
            result = cached_action(catalog, command, run_expression,
                                   button_hints=self.bundled_button_hints,
                                   activate=activate_file_picker if files else replay_control)
            if selection_receipt:
                result.update(selection_receipt)
            if (not notice and command['action'] == 'click' and not result.get('dispatched')
                    and result.get('reason') in {'unmatched', 'obscured'}):
                result = self.offer_visual_click(result, params['target'].strip(), args, native, context,
                                                 files=files)
                if result.get('_multimodal'):
                    return result
        except BrowserOutcome as error:
            result = error.outcome
            result['dispatched'] |= attempted
        except (KeyError, TypeError, OSError, sqlite3.Error, ValueError, RuntimeError) as error:
            result = fallback(str(error), dispatched=attempted)
        return json.dumps(result, ensure_ascii=False)

    def owned_browser_choice(self, session, context):
        """Called with the provider lock held."""
        provider = self.provider
        choice = provider.profile_choices.get(provider.profile_routes.get(session))
        if (choice is None or choice.browser_name != session or choice.finished or choice.switching
                or choice.parked or provider.unloading or session in provider.finishing
                or provider.owners.get(session) != choice.owner
                or choice.owner[:2] != (context['task_id'], context['session_id'])):
            return None
        return choice

    def offer_visual_click(self, result, target, args, native, context, *, files=None):
        session = args['session']
        with self.provider.lock:
            choice = self.owned_browser_choice(session, context)
            if choice is None:
                return result
            choice.visual_click = None
            turn = choice.turn_id

        identifier = uuid.uuid4().hex
        shot = native({'session': session, 'code': visual_capture_code(identifier)}, **context)
        shot = json.loads(shot) if isinstance(shot, str) else shot
        if not isinstance(shot, dict):
            return result
        native_result = json.loads(shot['text_summary']) if shot.get('_multimodal') else shot
        if not native_result.get('success'):
            return result
        marker = next((line.removeprefix('VISUAL_CLICK=') for line in native_result['output'].splitlines()
                       if line.startswith('VISUAL_CLICK=')), None)
        if marker is None:
            return result
        capture = json.loads(marker)
        if capture['frame'] is None:
            return result

        with self.provider.lock:
            if self.owned_browser_choice(session, context) is not choice or choice.turn_id != turn:
                return result
            choice.visual_click = {'id': identifier, 'target': target, 'frame': capture['frame'],
                                   'turn': turn}
            if files:
                choice.visual_click['files'] = files
        result.update(source='screenshot', screenshot_path=capture['path'], screenshot_id=identifier,
                      next='Use click with the same target and screenshot_id in this session. '
                           'Pass point [x,y] as fractions of the displayed image.')
        if shot.get('_multimodal'):
            summary = json.dumps(result, ensure_ascii=False)
            images = [item for item in shot.get('content', []) if item.get('type') == 'image_url']
            return {**shot, 'text_summary': summary, 'content': [{'type': 'text', 'text': summary}, *images]}
        return result

    def continue_visual_click(self, params, args, native, context):
        point = params.get('point')
        if (set(params) != {'target', 'screenshot_id', 'point'}
                or not isinstance(params['target'], str)
                or not isinstance(params['screenshot_id'], str)
                or not valid_point(point) or not all(0 <= value < 1 for value in point)):
            raise ValueError('Pass target, screenshot_id and point [x,y] within the displayed image.')
        session = args['session']
        expired = {**fallback('stale_screenshot', dispatched=False), 'source': 'screenshot',
                   'next': 'Request the named click again to get the current page or screenshot.'}
        with self.provider.lock:
            choice = self.owned_browser_choice(session, context)
            saved = choice.visual_click if choice else None
            if (saved is None or saved['id'] != params['screenshot_id']
                    or saved['target'] != params['target'].strip() or saved['turn'] != choice.turn_id):
                return expired
            choice.visual_click = None  # Consume the screenshot before any input can be sent.
        target = ' '.join(saved['target'].casefold().split())
        try:
            wrap = None
            if 'files' in saved:
                paths, expected = self.upload_files(saved['files'], session, context)
                wrap = lambda click: chooser_upload_code(click, paths, expected)
            code = visual_dispatch_code(saved['frame'], point, wrap=wrap)
            with self.provider.lock:
                sessions = self.provider._browser_sessions(session)
                observer = sessions[0][1].learning if len(sessions) == 1 else None
            tracking = (observer.named_pointer(saved['frame'], point, saved['target'])
                        if observer is not None else nullcontext(None))
            with tracking as receipt:
                result = self.guarded_native({'session': session}, code, native, context, target=target)
            result = json.loads(result) if isinstance(result, str) else result
            if popup := popup_result(result):
                return popup
            if 'files' in saved and (selection := upload_result(result)):
                if selection['success'] and receipt and receipt.get('button'):
                    origin, page, label, element = receipt['button']
                    try:
                        observer.catalog.record([(origin, page, (label, element, 'file-picker', ''))],
                                                target=saved['target'])
                    except (OSError, sqlite3.Error):
                        pass  # Chrome's file selection remains valid if the catalog is unavailable.
                return {**selection, 'source': 'screenshot'}
            if isinstance(result, dict) and result.get('success'):
                output = result.get('output')
                if isinstance(output, str) and 'VISUAL_CLICK=stale_screenshot' in output.splitlines():
                    return expired
                if receipt and receipt['verified']:
                    return {'success': True, 'status': 'ok', 'source': 'screenshot', 'dispatched': True}
                if isinstance(output, str) and 'VISUAL_CLICK=dispatched' in output.splitlines():
                    return {'success': True, 'status': 'clicked', 'source': 'screenshot', 'dispatched': True}
        except (KeyError, TypeError, OSError, ValueError, RuntimeError):
            pass  # The native handler may have sent the input before failing.
        return {**fallback('check_visible_result', dispatched=True), 'source': 'screenshot'}

    def bundled_button_hints(self, origin, target):
        hints = [button for button in self.supplied_sites.get(origin, ())
                 if matches_target(button, target.casefold())]
        if hints:
            catalog = self.provider.learning_catalog()
            if catalog is not None and catalog.sites().get(origin, 'enabled') != 'enabled':
                return []
        return hints

    def handle(self, args, task_id='', session_id='', **kwargs):
        try:
            action = args.get('action', 'list')
            if action in WINDOW_ACTIONS:
                return json.dumps(self.provider.window_control(action, args.get('session'), task_id, session_id,
                                                              session_key=kwargs.get('session_key', '')))
            if action not in ('list', 'describe', 'enable', 'disable', 'remove'):
                raise ValueError(PUBLIC_BROWSER_ERROR)
            result = self.site_directory(action, args.get('app'))
            return json.dumps({'success': True, 'status': 'ok', **result}, ensure_ascii=False)
        except (OSError, sqlite3.Error, RuntimeError, ValueError) as error:
            return json.dumps({'success': False, 'error': str(error)})
