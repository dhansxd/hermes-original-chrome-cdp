"""Per-call focus check around the existing native input helper. No package edits."""
import ast
import functools
import json
from pathlib import Path


INSPECTION_DOMAINS = {'Accessibility', 'CSS', 'DOM', 'DOMSnapshot', 'Log',
                      'Network', 'Page', 'Performance', 'Runtime', 'Target'}
INSPECTION_COMMANDS = {'DOM.describeNode', 'DOM.querySelector', 'DOM.querySelectorAll',
                       'DOMSnapshot.captureSnapshot', 'Runtime.globalLexicalScopeNames'}


def install_inspection(namespace):
    native_cdp = namespace['cdp']

    def cdp(method, *args, **params):
        domain, _, operation = method.partition('.')
        if method == 'Runtime.evaluate':
            params['throwOnSideEffect'] = True
        elif (method not in INSPECTION_COMMANDS and not (domain in INSPECTION_DOMAINS
              and operation.startswith('get') and 'Cookie' not in operation)):
            raise RuntimeError('Use the named browser action for UI input. CDP here is for inspection.')
        return native_cdp(method, *args, **params)

    def js(expression, target_id=None):
        sid = native_cdp('Target.attachToTarget', targetId=target_id, flatten=True)['sessionId'] if target_id else None

        def evaluate(source):
            return cdp('Runtime.evaluate', session_id=sid, expression=source,
                       returnByValue=True, awaitPromise=True)

        try:
            result = evaluate(expression)
            details = result.get('exceptionDetails', {})
            error = details.get('exception', {}).get('description', details.get('text', ''))
            if 'Illegal return statement' in error:
                result = evaluate(f'(function(){{{expression}}})()')
            if 'exceptionDetails' in result:
                raise RuntimeError('Chrome could not evaluate this DOM read. Use a named click for UI input.')
            value = result['result']
            if 'unserializableValue' in value:
                raw = value['unserializableValue']
                return int(raw[:-1]) if raw.endswith('n') else float(raw)
            return value.get('value')
        finally:
            if sid:
                native_cdp('Target.detachFromTarget', sessionId=sid)

    namespace['_original_chrome_inspect_cdp'] = cdp
    namespace['_original_chrome_inspect_js'] = js


# Chrome serializes empty paragraphs differently in innerText and in an
# editable selection. Use the editor's plain text and restore the caret.
_RENDERED_RANGE = """
const renderedRange = range => {
    const s = getSelection();
    const [anchor, a, focus, f] = [s.anchorNode, s.anchorOffset, s.focusNode, s.focusOffset];
    try {
        s.removeAllRanges();
        s.addRange(range);
        return s.toString();
    } finally {
        if (anchor && focus) s.setBaseAndExtent(anchor, a, focus, f);
        else s.removeAllRanges();
    }
};
"""


def install(namespace):
    native = namespace['fill_input']
    if getattr(native, '_original_chrome_focus_guard', False) is True:
        return
    js, wait = namespace['js'], namespace['wait_for_element']

    @functools.wraps(native)
    def fill_input(selector, text, clear_first=True, timeout=0.0):
        if timeout > 0 and not wait(selector, timeout=timeout):
            raise RuntimeError(f'fill_input: element not found: {selector!r}')
        focused = js(
            f'(()=>{{const e=document.querySelector({json.dumps(selector)});'
            'if(!e || e.disabled || e.readOnly)return false;'
            'e.focus();return document.activeElement===e;})()'
        )
        if focused is not True:
            raise RuntimeError(f'fill_input: element missing, not editable, or not focused: {selector!r}')
        if '\n' not in text and '\r' not in text:
            return native(selector, text, clear_first=clear_first, timeout=0.0)
        # Insert line breaks as text. An Enter key can submit a web editor.
        # Select in the field itself so a replacement emits one real input event.
        field = f'document.querySelector({json.dumps(selector)})'
        replace = json.dumps(clear_first)
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        expected = js(f"""(() => {{
            const e = {field};
            if (!e || document.activeElement !== e) return null;
            if (e.localName === 'textarea') {{
                if ({replace}) e.select();
                return e.value.slice(0, e.selectionStart) + {json.dumps(text)} + e.value.slice(e.selectionEnd);
            }}
            if (!e.isContentEditable) return null;
            const sel = getSelection();
            if ({replace}) {{
                sel.selectAllChildren(e);
                return {json.dumps(text)};
            }}
            if (!sel.rangeCount || !e.contains(sel.anchorNode) || !e.contains(sel.focusNode)) return null;
            const range = sel.getRangeAt(0).cloneRange();
            {_RENDERED_RANGE}
            const side = before => {{
                const part = document.createRange();
                part.selectNodeContents(e);
                if (before) part.setEnd(range.startContainer, range.startOffset);
                else part.setStart(range.endContainer, range.endOffset);
                return renderedRange(part);
            }};
            return side(true) + {json.dumps(text)} + side(false);
        }})()""")
        if expected is None:
            raise RuntimeError('The focused field cannot accept multiline text.')
        namespace['type_text'](text)
        current = js(f"""(() => {{
            const e = {field};
            if (!e) return null;
            e.dispatchEvent(new Event('change', {{bubbles:true}}));
            const current = {field};
            if (current?.localName === 'textarea') return current.value;
            if (!current?.isContentEditable) return null;
            {_RENDERED_RANGE}
            const contents = document.createRange();
            contents.selectNodeContents(current);
            return renderedRange(contents);
        }})()""")
        if current != expected:
            raise RuntimeError('The field did not retain the requested multiline text.')

    fill_input._original_chrome_focus_guard = True
    namespace['fill_input'] = fill_input


def prepare_code(code):
    load = f"__import__('runpy').run_path({str(Path(__file__).resolve())!r})['install'](globals())"
    return insert_setup(code, load)


def insert_setup(code, load):
    """Install native helpers after any Python docstring and future imports."""
    if not isinstance(code, str) or not code.strip():
        return code
    try:
        body = ast.parse(code).body
    except SyntaxError:
        return code  # Let the native runner report the original syntax error.
    last = None
    for index, node in enumerate(body):
        if ((index == 0 and isinstance(node, ast.Expr)
             and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str))
                or (isinstance(node, ast.ImportFrom) and node.module == '__future__')):
            last = node
        else:
            break
    if last is None:
        return load + '\n' + code
    # AST columns are UTF-8 byte offsets. Insert before a trailing semicolon/comment,
    # including when a future import and the first action share one line.
    source = code.encode('utf-8')
    offset = sum(map(len, source.splitlines(keepends=True)[:last.end_lineno - 1])) + last.end_col_offset
    return (source[:offset] + (';' + load).encode('utf-8') + source[offset:]).decode('utf-8')
