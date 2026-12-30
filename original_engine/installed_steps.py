"""Link legacy browser fragments into their verified package as ordinary functions.

There is no runtime Python evaluator for page, job or model strings. Only literal
declarations in the installed module supply function bodies. This compatibility
adapter is not a sandbox for the installed Python module itself.
"""

import ast
import re
from itertools import product
from types import FunctionType

_LIMIT = 16
_SIZE = 256 * 1024


def _choices(node, names):
    """Finite set of (leading reference assignments, literal body) at this call site."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) <= _SIZE:
        return [((), node.value)]
    if isinstance(node, ast.Name):
        return names.get(node.id, [])
    if isinstance(node, ast.JoinedStr) and len(node.values) == 3:
        start, ref, end = node.values
        if (
            isinstance(start, ast.Constant)
            and isinstance(end, ast.Constant)
            and end.value == '\n'
            and isinstance(ref, ast.FormattedValue)
            and ref.conversion == ord('r')
            and isinstance(ref.value, ast.Name)
            and not ref.format_spec
            and start.value == ref.value.id + ' = '
        ):
            return [((ref.value.id,), '')]
        return []
    if isinstance(node, ast.IfExp):
        options = _choices(node.body, names) + _choices(node.orelse, names)
        return options if len(options) <= _LIMIT else []
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _choices(node.left, names), _choices(node.right, names)
        if len(left) * len(right) <= _LIMIT:
            return [
                (a + b, x + y)
                for (a, x), (b, y) in product(left, right)
                if not (x and b) and len(a) + len(b) <= 8 and len(x) + len(y) <= _SIZE
            ]
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == 'replace'
        and len(node.args) == 2
        and not node.keywords
    ):
        # Older packages select between static JS variants inside a fixed step.
        items = [_choices(n, names) for n in (node.func.value, *node.args)]
        if len(items[0]) * len(items[1]) * len(items[2]) <= _LIMIT:
            return [
                ((), text.replace(old, new))
                for (a, text), (b, old), (c, new) in product(*items)
                if not (a or b or c) and old and len(text) + text.count(old) * (len(new) - len(old)) <= _SIZE
            ]
    return []


def _definitions(nodes, outer):
    names = outer.copy()
    for node in nodes:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            names[node.targets[0].id] = _choices(node.value, names)
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            # Installed packages can assemble a step incrementally, just like a + b.
            names[node.target.id] = _choices(ast.BinOp(node.target, node.op, node.value), names)
    return names


def _function(name, body, available):
    parsed = ast.parse(body)
    fn = ast.parse('def ' + name + '(_oc_environment): pass').body[0]
    reads = {n.id for n in ast.walk(parsed) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    fn.body = [
        ast.Assign(
            targets=[ast.Name(id=key, ctx=ast.Store())],
            value=ast.Subscript(
                value=ast.Name(id='_oc_environment', ctx=ast.Load()),
                slice=ast.Constant(value=key),
                ctx=ast.Load(),
            ),
        )
        for key in sorted(available & reads)
    ]
    fn.body.extend(parsed.body)
    fn.body.append(ast.Return(value=ast.Name(id='result', ctx=ast.Load())))
    return fn


def link(source, helpers):
    """Called only with the module bytes already verified by site_runner._automation."""
    tree = ast.parse(source)
    outer = _definitions(tree.body, {})
    functions = []
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef):
            continue
        receivers = {arg.arg for arg in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs}
        if not receivers:
            continue
        local = sorted((n for n in ast.walk(fn) if isinstance(n, (ast.Assign, ast.AugAssign))), key=lambda n: n.lineno)
        for call in list(ast.walk(fn)):
            if not (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr == 'browser'
                and isinstance(call.func.value, ast.Name)
                and call.func.value.id in receivers
                and len(call.args) == 1
                and not call.keywords
            ):
                continue
            entries = []
            names = _definitions((n for n in local if n.lineno < call.lineno), outer)
            for refs, body in _choices(call.args[0], names):
                if not body or set(refs) & helpers or len(set(refs)) != len(refs):
                    continue
                name = '_oc_installed_step_' + str(len(functions))
                try:
                    compiled = _function(name, body, helpers | set(refs))
                except (SyntaxError, ValueError):
                    # Do not disable a different job due to an unused fragment.
                    continue
                functions.append(compiled)
                entries.append(
                    ast.Tuple(
                        elts=[
                            ast.Constant(value=refs),
                            ast.Constant(value=body),
                            ast.Name(id=name, ctx=ast.Load()),
                        ],
                        ctx=ast.Load(),
                    )
                )
            if entries:
                call.keywords.append(ast.keyword(arg='_steps', value=ast.Tuple(elts=entries, ctx=ast.Load())))
    tree.body.extend(functions)
    return ast.fix_missing_locations(tree)


def resolve(program, steps):
    """Match declarations before acquiring the page. Prefix values remain data only."""
    if isinstance(program, FunctionType) and program.__module__ == 'site_automation':
        return program, {}
    if type(program) is str:
        for refs, body, function in steps:
            parts = program.split('\n', len(refs))
            if len(parts) != len(refs) + 1 or parts[-1] != body:
                continue
            data = {}
            for name, line in zip(refs, parts):
                token = re.fullmatch(re.escape(name) + r" = '([a-zA-Z0-9._:-]{1,256})'", line)
                if not token:
                    break
                data[name] = token[1]
            else:
                return function, data
    raise RuntimeError('unsupported_browser_step')
