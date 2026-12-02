"""Use previously clicked elements for ordinary DOM lookups inside native Chrome clicks."""
import json
import re
from pathlib import Path

from tree_sitter import Language, Parser, Query, QueryCursor
import tree_sitter_javascript


LANGUAGE = Language(tree_sitter_javascript.language())
METHODS = Query(LANGUAGE, '''(call_expression
    function: (member_expression property: (property_identifier) @method)
    (#any-of? @method "querySelector" "find" "pop" "click" "getBoundingClientRect")) @call''')
RESOLVE = Path(__file__).with_name('native_lookup.js').read_text()
# Unknown predicates may use the array/index, mutate the document, or call user code.
LITERAL = r"""(?:"[^"\\\r\n]*"|'[^'\\\r\n]*')"""
TEXT_EQUALITY = re.compile(r'[\w$]+\s*\.\s*textContent\s*(?:\.\s*trim\s*\(\s*\)\s*)?===\s*' + LITERAL)
QUERY = r'document\s*\.\s*querySelectorAll\s*\(\s*(?P<selector>' + LITERAL + r')\s*\)'
ARRAYS = (re.compile(r'\[\s*\.\.\.\s*' + QUERY + r'\s*\]'),
          re.compile(r'Array\s*\.\s*from\s*\(\s*' + QUERY + r'\s*\)'))


def receiver(node, method):
    if node.type == 'call_expression':
        fn = node.child_by_field_name('function')
        if fn.type == 'member_expression' and fn.child_by_field_name('property').text == method:
            return fn.child_by_field_name('object')
    return None


def initializer(name):
    """Resolve an earlier local declaration without crossing a function boundary."""
    node = name
    while node.parent and node.parent.type not in {
        'arrow_function', 'function_expression', 'function_declaration', 'method_definition',
        'generator_function', 'generator_function_declaration',
    }:
        sibling = node.prev_named_sibling
        while sibling:
            declarations = (sibling.named_children if sibling.type in
                            ('lexical_declaration', 'variable_declaration') else (sibling,))
            for declaration in declarations:
                if declaration.type == 'variable_declarator' and declaration.child_by_field_name('name').text == name.text:
                    return declaration.child_by_field_name('value')
            sibling = sibling.prev_named_sibling
        node = node.parent
    return None


def element_lookup(node):
    """Trace the element a click or a bounding-box read consumes."""
    while node is not None:
        if node.type == 'identifier':
            node = initializer(node)
        elif node.type == 'binary_expression' and node.child_by_field_name('operator').text in (b'||', b'??'):
            left = receiver(node.child_by_field_name('left'), b'closest')
            if not left or left.type != 'identifier' or left.text != node.child_by_field_name('right').text:
                return None
            node = left
        elif (source := receiver(node, b'closest')) is not None:
            node = source
        else:
            return node
    return None


def label_predicate(arrow):
    """Identify a read-only test of the element's text and optional layout guards."""
    if arrow.type != 'arrow_function':
        return None
    arg = arrow.child_by_field_name('parameter')
    if arg is None:
        params = arrow.child_by_field_name('parameters').named_children
        if len(params) != 1:
            return None
        arg = params[0]
    if arg.type != 'identifier':
        return None
    pending = [arrow.child_by_field_name('body')]
    label = None
    reads_text = uses_regex = False
    while pending:
        node = pending.pop()
        kind = node.type
        if (kind == 'identifier' and node.text == arg.text) or kind in ('string', 'number', 'regex'):
            continue
        if kind == 'binary_expression' and node.child_by_field_name('operator').text in (
                b'&&', b'||', b'===', b'!==', b'==', b'>', b'<', b'>=', b'<='):
            left, right = node.child_by_field_name('left'), node.child_by_field_name('right')
            if right.type == 'string' and re.fullmatch(LITERAL, right.text.decode()):
                label = right.text.decode()[1:-1]  # A hint; Chrome still runs the original predicate.
            pending.extend((left, right))
        elif kind == 'parenthesized_expression' or (kind == 'unary_expression' and
                                                     node.child_by_field_name('operator').text == b'!'):
            pending.extend(node.named_children)
        elif kind == 'member_expression':
            prop = node.child_by_field_name('property').text
            if prop not in (b'innerText', b'textContent', b'children', b'childElementCount', b'length', b'width', b'height'):
                return None
            reads_text |= prop in (b'innerText', b'textContent')
            pending.append(node.child_by_field_name('object'))
        elif kind == 'call_expression':
            fn = node.child_by_field_name('function')
            if fn.type != 'member_expression':
                return None
            obj, method = fn.child_by_field_name('object'), fn.child_by_field_name('property').text
            args = node.child_by_field_name('arguments').named_children
            if method == b'test' and obj.type == 'regex' and len(args) == 1:
                uses_regex = True
            elif method == b'replace' and len(args) == 2 and args[0].type in ('regex', 'string') and args[1].type == 'string':
                uses_regex |= args[0].type == 'regex'
            elif method not in (b'trim', b'getClientRects', b'getBoundingClientRect') or args:
                return None
            pending.extend((obj, *args))
        else:
            return None
    return (label or '', uses_regex) if reads_text and (uses_regex or label is not None) else None


def rewrite(expression, origin, entries):
    """Replace only the lookup. Chrome executes the original click, guards and return values."""
    flat = [e for e in entries if len(e['selectors']) == 1]
    if not flat or 'querySelector' not in expression:
        return expression
    source = expression.encode()
    root = Parser(LANGUAGE).parse(source).root_node
    if root.has_error:
        return expression
    calls = QueryCursor(METHODS).captures(root).get('call', [])
    methods = [(call, call.child_by_field_name('function')) for call in calls]
    lookups = {element_lookup(fn.child_by_field_name('object')) for _, fn in methods
               if fn.child_by_field_name('property').text in (b'click', b'getBoundingClientRect')}
    edits = []
    for call, member in methods:
        method = member.child_by_field_name('property').text
        if call not in lookups or method not in (b'find', b'pop', b'querySelector'):
            continue
        last = method == b'pop'
        lookup = call
        if last:
            # Only a fresh filter result: popping a retained array would mutate page state.
            lookup = member.child_by_field_name('object')
            if call.child_by_field_name('arguments').named_children or receiver(lookup, b'filter') is None:
                continue
            member = lookup.child_by_field_name('function')
        obj = member.child_by_field_name('object').text.decode()
        args = lookup.child_by_field_name('arguments').named_children
        if len(args) != 1:
            continue
        argument = args[0].text.decode()
        test = 'null'
        uses_regex = False
        if method == b'find' or last:
            predicate = label_predicate(args[0])
            array = next((m for pattern in ARRAYS if (m := pattern.fullmatch(obj))), None)
            if predicate is None or not array:
                continue
            # filter normally visits every node. Only skip reads for a plain
            # label comparison, never callbacks or RegExp operations with observable effects.
            if last and not TEXT_EQUALITY.fullmatch(args[0].child_by_field_name('body').text.decode()):
                continue
            label, uses_regex = predicate
            selector = array['selector'][1:-1]
            test = argument
            label = ' '.join(label.split()).lower()
            paths = [e['selectors'][0] for e in flat if e['name'] == label]
            # A visible label may differ from a stored accessibility label.
            if not paths:
                paths = [e['selectors'][0] for e in flat]
        elif obj == 'document' and re.fullmatch(LITERAL, argument):
            selector = argument[1:-1]
            paths = [e['selectors'][0] for e in flat]
        else:
            continue
        if not selector or ':' in selector:
            continue  # Scoped pseudo-classes need the original query root.
        original = call.text.decode()
        hint = label if uses_regex else None
        values = ','.join(json.dumps(v) for v in (origin, selector, paths, hint))
        replacement = f'({RESOLVE})(document,{values},{test},()=>({original}),{json.dumps(last)})'
        edits.append((call.start_byte, call.end_byte, replacement.encode()))
    for start, end, replacement in sorted(edits, reverse=True):
        source = source[:start] + replacement + source[end:]
    return source.decode()
