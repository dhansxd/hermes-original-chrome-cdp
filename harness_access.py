"""Recognize native browser helpers while keeping input and windows owned by the plugin."""
import ast
import inspect
from pathlib import Path

if __package__:
    from .input_guard import insert_setup
    from .native_actions import browser_url
else:
    from input_guard import insert_setup
    from native_actions import browser_url


GUIDANCE = ('Use native browser helpers in browser_exec. For a UI click name the target with '
            'click("visible name"). Use the same click for catalog lookup, DOM and visual continuation.')


def click(target, *, screenshot_id=None, point=None):
    params = {'target': target}
    if screenshot_id is not None or point is not None:
        params.update(screenshot_id=screenshot_id, point=point)
    return {'action': 'click', 'params': params}


def upload_file(selector, path):
    key = 'paths' if isinstance(path, list) else 'path'
    return {'action': 'upload', 'params': {key: path, 'selector': selector}}


def new_tab(url='about:blank'):
    params = {'mode': 'open'}
    if url != 'about:blank':
        params['url'] = url
    return {'action': 'tabs', 'params': params}


def fill_input(selector, text, clear_first=True, timeout=0.0):
    return {'action': 'type', 'params': {'selector': selector, 'text': text,
                                         'clear_first': clear_first, 'timeout': timeout}}


def press_key(key, modifiers=0):
    return {'action': 'press_key', 'params': {'key': key, 'modifiers': modifiers}}


def capture_screenshot(path=None, full=False, max_dim=None):
    params = {'full': full, 'max_dim': max_dim}
    if path is not None:
        params['path'] = path
    return {'action': 'screenshot', 'params': params}


def drain_events():
    return {'action': 'events'}


def type_text(text):
    return {'action': 'type_text', 'params': {'text': text}}


def close_tab(target=None):
    return {'action': 'tabs', 'params': {'mode': 'close', **({'target_id': target} if target else {})}}


def switch_tab(target):
    return {'action': 'tabs', 'params': {'mode': 'switch', 'target_id': target}}


def ensure_real_tab():
    return {'action': 'tabs', 'params': {'mode': 'ensure'}}


# Calls that select a file, activate UI, or open a window share the very same
# implementation as a site request, including remote path staging and receipts.
INTERACTIONS = {fn.__name__: fn for fn in (click, upload_file, new_tab, fill_input, press_key,
                                          capture_screenshot, close_tab, switch_tab, ensure_real_tab, drain_events, type_text)}


def _interaction(statement):
    if not isinstance(statement, ast.Expr):
        return None
    call = statement.value
    if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == 'print'
            and len(call.args) == 1 and not call.keywords):
        call = call.args[0]
    if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
        return None
    handler = INTERACTIONS.get(call.func.id)
    if handler is None:
        return None
    try:
        args = [ast.literal_eval(node) for node in call.args]
        kwargs = {kw.arg: ast.literal_eval(kw.value) for kw in call.keywords}
        if len(kwargs) != len(call.keywords):
            raise ValueError('Repeated helper argument.')
        return handler(*args, **kwargs)
    except (TypeError, ValueError) as error:
        raise ValueError(f'Pass literal arguments to {call.func.id}{inspect.signature(handler)}.') from error


def native_request(code):
    if not isinstance(code, str):
        raise ValueError(GUIDANCE)
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as error:
        raise ValueError(GUIDANCE) from error
    commands = []
    pending = []
    for statement in tree.body:
        action = _interaction(statement)
        if action is None:
            pending.append(statement)
        else:
            if pending:
                commands.append(_native_helpers(pending))
                pending = []
            commands.append(action)
    if pending:
        commands.append(_native_helpers(pending))
    if not commands:
        raise ValueError(GUIDANCE)
    return commands[0] if len(commands) == 1 else {'action': '_batch', 'commands': commands}


def _native_helpers(statements):
    tree = ast.Module(body=statements, type_ignores=[])
    navigations = set()
    guarded_reads = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = [node.module] if isinstance(node, ast.ImportFrom) else [item.name for item in node.names]
            if any(module and module.split('.', 1)[0] == 'browser_harness' for module in modules):
                raise ValueError(GUIDANCE)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'goto_url':
            url = node.args[0] if len(node.args) == 1 and not node.keywords else None
            if not isinstance(url, ast.Constant):
                raise ValueError('Pass the literal HTTP or HTTPS URL to goto_url.')
            browser_url(url.value)
            navigations.add(node.func)
        if not isinstance(node, ast.Name) or not isinstance(node.ctx, ast.Load):
            continue
        if node.id in INTERACTIONS:
            raise ValueError(f'Run {node.id} in its own browser_exec call so its outcome is visible before continuing.')
        if node.id in {'start_remote_daemon', 'stop_remote_daemon'}:
            raise ValueError('Use the selected Original Chrome device for this browser session.')
        if node.id in {'click_at_xy', 'dispatch_key'} or (node.id == 'goto_url' and node not in navigations):
            raise ValueError(GUIDANCE)
        if node.id in {'js', 'cdp'}:
            node.id = '_original_chrome_inspect_' + node.id
            guarded_reads = True
    code = ast.unparse(tree)
    if guarded_reads:
        path = Path(__file__).with_name('input_guard.py').resolve()
        load = f"__import__('runpy').run_path({str(path)!r})['install_inspection'](globals())"
        code = insert_setup(code, load)
    return {'action': '_native_helpers', 'code': code, 'navigates': bool(navigations)}
