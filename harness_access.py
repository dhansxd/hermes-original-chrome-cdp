"""Recognize native browser helpers while keeping input and windows owned by the plugin."""
import ast
import inspect

if __package__:
    from .native_actions import browser_url
else:
    from native_actions import browser_url


# These helpers observe the current task tab, wait, or scroll. They execute in the
# native Harness interpreter. Python values can be reused within the same call.
READ_HELPERS = frozenset({
    'page_info', 'list_tabs', 'current_tab', 'iframe_target', 'wait', 'wait_for_load',
    'wait_for_element', 'wait_for_network_idle', 'scroll',
})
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
    names = set()
    helpers = set()

    def check(expr):
        if isinstance(expr, ast.Constant):
            return
        if isinstance(expr, ast.Name) and expr.id in names:
            return
        if isinstance(expr, ast.Subscript):
            check(expr.value)
            check(expr.slice)
            return
        if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, (ast.UAdd, ast.USub)):
            check(expr.operand)
            return
        if isinstance(expr, (ast.List, ast.Tuple)):
            for item in expr.elts:
                check(item)
            return
        if not isinstance(expr, ast.Call) or not isinstance(expr.func, ast.Name):
            raise ValueError(GUIDANCE)
        name = expr.func.id
        if name in INTERACTIONS:
            raise ValueError(f'Run {name} in its own browser_exec call so its outcome is visible before continuing.')
        if name not in READ_HELPERS | {'print', 'goto_url', 'js'} or any(
                not kw.arg or kw.arg.startswith('_') for kw in expr.keywords):
            raise ValueError(GUIDANCE)
        if name == 'goto_url':
            url = expr.args[0] if len(expr.args) == 1 and not expr.keywords else None
            if not isinstance(url, ast.Constant):
                raise ValueError('Pass the literal HTTP or HTTPS URL to goto_url.')
            browser_url(url.value)
        if name == 'js' and (len(expr.args) != 1 or expr.keywords):
            raise ValueError('Pass one DOM expression for the current tab to js.')
        if name == 'print' and expr.keywords:
            raise ValueError('Use print(value) to return a browser result.')
        helpers.add(name)
        for argument in (*expr.args, *(kw.value for kw in expr.keywords)):
            check(argument)

    for stmt in tree.body:
        if isinstance(stmt, ast.Expr):
            check(stmt.value)
        elif (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)
              and not stmt.targets[0].id.startswith('_') and stmt.targets[0].id not in
              READ_HELPERS | INTERACTIONS.keys() | {'print', 'js', 'goto_url'}):
            check(stmt.value)
            names.add(stmt.targets[0].id)
        else:
            raise ValueError(GUIDANCE)
    if not helpers - {'print'}:
        raise ValueError(GUIDANCE)
    # Substitute only the parsed call name, never a string literal. Reads run
    # in Chrome's side-effect-checked evaluator in this target. Native helpers
    # keep their own ordinary js implementation.
    if 'js' in helpers:
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'js':
                node.func.id = '_read_dom'
    prefix = _READ_DOM if 'js' in helpers else ''
    return {'action': '_native_helpers', 'code': prefix + ast.unparse(tree), 'navigates': 'goto_url' in helpers}


_READ_DOM = """def _read_dom(expression):
    frame = cdp('Page.getFrameTree')['frameTree']['frame']['id']
    world = cdp('Page.createIsolatedWorld', frameId=frame, worldName='Original Chrome DOM inspection')
    data = cdp('Runtime.evaluate', contextId=world['executionContextId'], expression=expression,
               returnByValue=True, throwOnSideEffect=True)
    if 'exceptionDetails' in data:
        raise RuntimeError('Chrome could not evaluate this read-only DOM expression. Use a named click for UI input.')
    return data['result'].get('value')
"""
