"""Select explicit files in the Chrome document already owned by the task."""
import json
from pathlib import Path
from textwrap import indent


UPLOAD_HELP = (
    'Select files with browser_exec.site_control '
    '{"action":"upload","params":{"path":"/absolute/video.mp4","target":"Choose file"}}. '
    'Use the visible label of the file-picker button as target. '
    'Omit target when the page has one enabled file input. Pass paths for multiple files.'
)


def upload_parameters(params):
    if not isinstance(params, dict) or set(params) - {'path', 'paths', 'target', 'selector'}:
        raise ValueError('Pass path or paths and an optional named file-picker target.')
    paths = [params['path']] if 'path' in params and 'paths' not in params else params.get('paths')
    if ('path' in params and 'paths' in params or not isinstance(paths, list) or not paths
            or not all(isinstance(path, str) and path.strip() and '\x00' not in path for path in paths)):
        raise ValueError('Pass one absolute file path or a list of absolute file paths.')
    target = params.get('target')
    if 'selector' in params and (target is not None or not isinstance(params['selector'], str) or not params['selector'].strip()):
        raise ValueError('Choose a single file input selector or a named file-picker target.')
    if 'target' in params and (not isinstance(target, str) or not 0 < len(target.strip()) <= 100
                               or not target.strip().isprintable()):
        raise ValueError('Pass the visible name of the file-picker control.')
    try:
        files = tuple(Path(path).expanduser() for path in paths)
        if not all(path.is_absolute() and path.is_file() for path in files):
            raise ValueError('Every upload path must identify an existing absolute file.')
    except (OSError, RuntimeError) as error:
        raise ValueError('Could not open the selected upload file.') from error
    return files, target.strip() if target else None


_SELECT_FILES = '''import json as _file_json
def _file_result(status, dispatched):
    print('CHROME_FILE_SELECTION=' + _file_json.dumps({
        'success': status == 'file_selected', 'status': status, 'dispatched': dispatched,
    }))

def _input_state(remote):
    value = cdp('Runtime.callFunctionOn', objectId=remote, returnByValue=True,
        functionDeclaration="function() { return this.type === 'file' && !this.matches(':disabled') ? {multiple:this.multiple, files:[...this.files].map(f=>[f.name,f.size])} : null; }")
    return value.get('result', {}).get('value')

def _observe_selection(remote, expected):
    # A page can consume and clear the input in its event handler.
    value = cdp('Runtime.callFunctionOn', objectId=remote, arguments=[{'value': expected}],
        functionDeclaration="""function(expected) {
            const input = this;
            const targets = [input.ownerDocument.defaultView, input];
            const events = ['input', 'change'];
            const expectedFiles = JSON.stringify(expected);
            let matched = false;
            const observe = event => {
                if (event.composedPath()[0] !== input) return;
                const files = Array.from(input.files, file => [file.name, file.size]);
                if (JSON.stringify(files) === expectedFiles) matched = true;
            };
            for (const target of targets) {
                for (const event of events) target.addEventListener(event, observe, true);
            }
            return {take() {
                for (const target of targets) {
                    for (const event of events) target.removeEventListener(event, observe, true);
                }
                return matched;
            }};
        }""")
    return value.get('result', {}).get('objectId')

def _select_files(node, backend, files, expected, *, selector=None):
    remote = receipt = None
    dispatched = backend
    selected = False
    try:
        remote = cdp('DOM.resolveNode', **node)['object']['objectId']
        state = _input_state(remote)
        if not state or (len(files) > 1 and not state['multiple']):
            _file_result('file_input_unavailable', backend)
            return
        try:
            receipt = _observe_selection(remote, expected)
        except Exception:
            pass  # FileList verification can still work on this input.
        dispatched = True
        if selector is None:
            cdp('DOM.setFileInputFiles', files=files, **node)
        else:
            upload_file(selector, files)
        state = _input_state(remote)
        selected = bool(state and state['files'] == expected)
    except Exception:
        pass
    finally:
        if receipt:
            try:
                value = cdp('Runtime.callFunctionOn', objectId=receipt, returnByValue=True,
                            functionDeclaration='function() { return this.take(); }')
                selected = selected or value.get('result', {}).get('value') is True
            except Exception:
                pass
        for object_id in filter(None, (receipt, remote)):
            try:
                cdp('Runtime.releaseObject', objectId=object_id)
            except Exception:
                pass
    if selected:
        _file_result('file_selected', True)
    else:
        _file_result('file_selection_unconfirmed' if dispatched else 'file_input_unavailable', dispatched)
'''


def direct_upload_code(paths, expected, *, selector=None):
    selector = selector or 'input[type=file]:not(:disabled)'
    return _SELECT_FILES + f'''
_selector = {selector!r}
_document = cdp('DOM.getDocument')['root']['nodeId']
_nodes = cdp('DOM.querySelectorAll', nodeId=_document, selector=_selector)['nodeIds']
if len(_nodes) != 1:
    _file_result('choose_file_target', False)
else:
    _select_files({{'nodeId':_nodes[0]}}, False, {paths!r}, {expected!r}, selector=_selector)
'''


def chooser_upload_code(code, paths, expected, *, dispatched='True'):
    return _SELECT_FILES + f'''
from time import monotonic as _file_clock
def _frame_ids(tree):
    frames = {{tree['frame']['id']}}
    for child in tree.get('childFrames', []):
        frames.update(_frame_ids(child))
    return frames

_frame = cdp('Page.getFrameTree')['frameTree']['frame']
cdp('Page.enable')
drain_events()
cdp('Page.setInterceptFileChooserDialog', enabled=True)
try:
{indent(code, '    ')}
    if {dispatched}:
        _deadline = _file_clock() + 10
        while True:
            _events = [event['params'] for event in drain_events()
                       if event.get('method') == 'Page.fileChooserOpened']
            if _events or _file_clock() >= _deadline:
                break
            wait(.1)
        _tree = cdp('Page.getFrameTree')['frameTree']
        _current = _tree['frame']
        _chooser = _events[0] if len(_events) == 1 else {{}}
        if (_chooser.get('backendNodeId') and _chooser.get('frameId') in _frame_ids(_tree)
                and _current['id'] == _frame['id'] and _current.get('loaderId') == _frame.get('loaderId')):
            _select_files({{'backendNodeId':_chooser['backendNodeId']}}, True, {paths!r}, {expected!r})
        else:
            _file_result('file_chooser_unconfirmed' if _events else 'file_chooser_not_opened', True)
finally:
    cdp('Page.setInterceptFileChooserDialog', enabled=False)
'''


def named_upload_code(expression, paths, expected):
    """Use the file input belonging to the named widget, or open its native chooser."""
    code = f'''_target = cdp('Runtime.evaluate', expression={expression!r})['result']
_object = _target.get('objectId')
_pointer = False
try:
    if _target.get('subtype') == 'node':
        _node = cdp('DOM.describeNode', objectId=_object)['node']['backendNodeId']
        _select_files({{'backendNodeId': _node}}, False, {paths!r}, {expected!r})
    elif _target.get('subtype') == 'array':
        _point = cdp('Runtime.callFunctionOn', objectId=_object, returnByValue=True,
                     functionDeclaration='function() {{return this.slice()}}')['result']['value']
        click_at_xy(*_point)
        _pointer = True
    else:
        print(_file_json.dumps(_target.get('value', 'unmatched')))
finally:
    if _object:
        cdp('Runtime.releaseObject', objectId=_object)
'''
    return chooser_upload_code(code, paths, expected, dispatched='_pointer')


def upload_result(native_result):
    if not isinstance(native_result, dict):
        return None
    for line in (native_result.get('output') or '').splitlines():
        if line.startswith('CHROME_FILE_SELECTION='):
            result = json.loads(line.split('=', 1)[1])
            if result['status'] == 'choose_file_target':
                result['next'] = 'Pass the visible file-picker target with the same file path.'
            elif result['dispatched'] and not result['success']:
                result['next'] = 'Inspect the current page before trying to select the file again.'
            return result
    return None
