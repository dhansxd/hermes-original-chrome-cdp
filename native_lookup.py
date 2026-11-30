"""Use previously clicked elements for ordinary DOM lookups inside native Chrome clicks."""
import json
import re
from pathlib import Path

from tree_sitter import Language, Parser, Query, QueryCursor
import tree_sitter_javascript


LANGUAGE = Language(tree_sitter_javascript.language())
METHODS = Query(LANGUAGE, '''(call_expression
    function: (member_expression property: (property_identifier) @method)
    (#any-of? @method "querySelector" "find" "click")) @call''')
RESOLVE = Path(__file__).with_name('native_lookup.js').read_text()
# Only replace a side-effect-free equality test on a literal UI label. Other
# predicates may use the array/index, mutate the document, or call user code.
LITERAL = r"""(?:"[^"\\\r\n]*"|'[^'\\\r\n]*')"""
PREDICATE = re.compile(r'''\s*(?:\(\s*)?(?P<arg>[$\w]+)(?:\s*\))?\s*=>\s*
    (?P=arg)\s*\.\s*(?:innerText|textContent)\s*(?:\.\s*trim\s*\(\s*\)\s*)?
    ===\s*(?P<label>''' + LITERAL + r''')\s*''', re.X)
QUERY = r'document\s*\.\s*querySelectorAll\s*\(\s*(?P<selector>' + LITERAL + r')\s*\)'
ARRAYS = (re.compile(r'\[\s*\.\.\.\s*' + QUERY + r'\s*\]'),
          re.compile(r'Array\s*\.\s*from\s*\(\s*' + QUERY + r'\s*\)'))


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
    receivers = [fn.child_by_field_name('object') for _, fn in methods if fn.child_by_field_name('property').text == b'click']
    if not receivers:
        return expression
    clicked_variables = {node.text for node in receivers if node.type == 'identifier'}
    edits = []
    for call, member in methods:
        method = member.child_by_field_name('property').text
        if method == b'click':
            continue
        # Limit substitution to the click receiver or the lookup that initialized it.
        parent = call.parent
        declared = parent.child_by_field_name('name') if parent.type == 'variable_declarator' else None
        if call not in receivers and not (declared and declared.text in clicked_variables):
            continue
        obj = member.child_by_field_name('object').text.decode()
        args = call.child_by_field_name('arguments').named_children
        if len(args) != 1:
            continue
        argument = args[0].text.decode()
        test = 'null'
        if method == b'find':
            pred = PREDICATE.fullmatch(argument)
            array = next((m for pattern in ARRAYS if (m := pattern.fullmatch(obj))), None)
            if not pred or not array:
                continue
            selector = array['selector'][1:-1]
            test = argument
            label = ' '.join(pred['label'][1:-1].split()).lower()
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
        values = ','.join(json.dumps(v) for v in (origin, selector, paths))
        replacement = f'({RESOLVE})(document,{values},{test},()=>({original}))'
        edits.append((call.start_byte, call.end_byte, replacement.encode()))
    for start, end, replacement in sorted(edits, reverse=True):
        source = source[:start] + replacement + source[end:]
    return source.decode()
