"""Collect an owned page's native Chrome download across the SSH connection."""
import json
import re
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Callable
from uuid import UUID


_RECORD = """
import json, time
from pathlib import Path
record = Path(%r)
state = json.loads(record.read_text())
def save():
    temporary = record.with_suffix('.tmp')
    temporary.write_text(json.dumps(state))
    temporary.replace(record)
"""

ARM_EVENTS = _RECORD + """
def frame_ids(node):
    return {node['frame']['id']}.union(*(frame_ids(c) for c in node.get('childFrames', [])))
cdp('Page.enable')
if not state.get('clicked'):
    frames = frame_ids(cdp('Page.getFrameTree')['frameTree'])
    drain_events()
    state.update(clicked=True, frames=list(frames))
    save()
"""


READ_EVENTS = _RECORD + """
deadline = time.monotonic() + %r
while time.monotonic() < deadline:
    for event in drain_events():
        params = event.get('params', {})
        method = event.get('method')
        if method == 'Page.downloadWillBegin' and params.get('frameId') in state['frames']:
            if state.get('guid') and params['guid'] != state['guid']:
                raise RuntimeError('More than one Chrome download began for this action.')
            state.update(guid=params['guid'], name=params['suggestedFilename'])
            save()
        if method == 'Page.downloadProgress' and params.get('guid') == state.get('guid'):
            state['progress'] = params
            save()
    if state.get('progress', {}).get('state') in ('completed', 'canceled'):
        break
    wait(.2)
"""


def history_progress(desktop, profile, browser, history):
    page, after = history['page'], history['after']
    if browser.unique_download_page(page) != page:
        return {'history': None}
    receipts = desktop.download_receipts(profile, page, after)
    if not receipts:
        return {}
    if browser.unique_download_page(page) != page:
        return {'history': None}
    if len(receipts) != 1:
        raise RuntimeError('The Windows Chrome download history is ambiguous.')
    receipt = receipts[0]
    if receipt['state'] in (2, 4):
        raise RuntimeError('Chrome reports that the download was cancelled or interrupted.')
    if receipt['state'] != 1 or not receipt['bytes']:
        return {}
    return {'guid': str(UUID(receipt['guid'])), 'name': PureWindowsPath(receipt['path']).name,
            'progress': {'state': 'completed', 'receivedBytes': receipt['bytes']},
            'history_path': receipt['path']}


@dataclass
class DownloadSource:
    desktop: object
    profile: str
    browser: object
    directory: Path
    check_owner: Callable


def save(record, state):
    temporary = record.with_suffix('.tmp')
    temporary.write_text(json.dumps(state))
    temporary.replace(record)


def collect(context, record, dispatch, execute, timeout):
    desktop = context.desktop
    profile = context.profile
    record.parent.mkdir(exist_ok=True)
    if record.exists():
        state = json.loads(record.read_text())
    else:
        if dispatch is None:
            raise ValueError('This download receipt does not belong to the current task window.')
        state = {'before': {row['name']: row for row in desktop.download_files(profile)}}
        page = context.browser.unique_download_page()
        if page:
            receipts = desktop.download_receipts(profile, page)
            if receipts is not None:
                state['history'] = {'page': page, 'after': receipts[0]['id'] if receipts else 0}
        save(record, state)
    if not state.get('clicked'):
        execute(ARM_EVENTS % str(record), 15)
        if dispatch is None:
            raise ValueError('The download click was not started.')
        outcome = dispatch()
        if not outcome.get('dispatched'):
            return outcome
    if state.get('file'):
        return state['file']
    if state.get('progress', {}).get('state') != 'completed':
        # Page events remain the primary receipt. Chrome History can provide
        # the receipt for a download that did not produce those events.
        observe = min(timeout, 8) if state.get('history') and not state.get('guid') else timeout
        execute(READ_EVENTS % (str(record), observe), timeout + 15)
        state = json.loads(record.read_text())
        if not state.get('guid') and state.get('history'):
            state.update(history_progress(desktop, profile, context.browser, state['history']))
            save(record, state)
    progress = state.get('progress', {})
    pending = {'pending': True, 'guid': state.get('guid')}
    if progress.get('state') == 'canceled':
        raise RuntimeError('Chrome reports that the download was cancelled.')
    if progress.get('state') != 'completed':
        return pending
    name = PureWindowsPath(state['name']).name
    original = PureWindowsPath(name)
    duplicate = re.compile(re.escape(original.stem) + r' \(\d+\)' + re.escape(original.suffix), re.I)
    size = progress.get('receivedBytes') or progress.get('totalBytes')
    candidates = [row for row in desktop.download_files(profile)
                  if (row['name'].casefold() == name.casefold()
                      or not state.get('history_path') and duplicate.fullmatch(row['name']))
                  and row['bytes'] == size and state['before'].get(row['name']) != row]
    if len(candidates) > 1:
        raise RuntimeError('The Windows Chrome download filename is ambiguous.')
    if not candidates:
        return pending
    folder = context.directory / 'results'
    folder.mkdir(exist_ok=True)
    suffix = PureWindowsPath(candidates[0]['name']).suffix
    target = folder / (record.stem + suffix)
    file = desktop.fetch_download(profile, candidates[0], target, context.check_owner,
                                  expected_path=state.get('history_path'))
    state['file'] = {**file, 'guid': state['guid']}
    save(record, state)
    return state['file']
