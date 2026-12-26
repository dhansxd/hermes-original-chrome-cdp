"""V05: real macOS Chrome singleton, selected regular profiles and a page-free process.

Only the paired disposable browser owns these pages. No LaunchServices call, AX
approval, other running Chrome instance, user profile or external destination.
"""

import argparse
import json
import os
import secrets
import sys
import time
from pathlib import Path

import psutil
from isolated_chrome import CHROME, browser
from private_window import wait
from profile_windows import discover

import startup
from relay import close_task_targets, task_targets


def identity(lab):
    processes = lab.control.call('SystemInfo.getProcessInfo')['processInfo']
    (pid,) = (item['id'] for item in processes if item['type'] == 'browser')
    assert pid == lab.pid
    info = startup._chrome_process_info(psutil.Process(pid), strict_named=True)
    assert info and startup.chrome_executable(info['exe'])
    assert ('--headless=new' in info['cmdline']) == (not lab.visible)
    assert [arg for arg in info['cmdline'] if arg.startswith('--user-data-dir=')] == [
        '--user-data-dir=' + str(lab.data)
    ]
    return pid, info['create_time']


def exercise(lab, process, profile, anchors):
    wire = lab.control.call
    before = lab.pages()
    assert before == anchors and identity(lab) == process

    def window(key):
        return wire('Browser.getWindowForTarget', {'targetId': key})['windowId']

    windows = {key: window(key) for key in before}
    assert len(set(windows.values())) == len(before)
    seed = lab.data.parent / (secrets.token_hex(16) + '.html')
    seed.write_text('<!doctype html><title>Original Chrome test</title>')
    url = seed.as_uri()
    # Same singleton payload as the running-browser branch of gui_launch.
    args = [
        CHROME,
        '--user-data-dir=' + str(lab.data),
        '--profile-directory=' + profile,
        '--remote-debugging-port=0',
        '--no-first-run',
        '--no-default-browser-check',
        '--new-window',
        url,
    ]
    try:
        startup.notify_running_chrome(lab.data, process, args)
    except RuntimeError as error:
        # Observe the outcome of this single send. Never retry a lost response,
        # print the raw transport, or treat a new page as an acknowledgement.
        trace = error.__traceback__
        while trace and trace.tb_frame.f_code is not startup.notify_running_chrome.__code__:
            trace = trace.tb_next
        reply = trace.tb_frame.f_locals.get('reply') if trace else None
        kind = {None: 'unknown', b'': 'empty', b'SHUTDOWN': 'shutdown'}.get(reply, 'other')
        time.sleep(1)
        added = lab.pages() - before
        matching = sum(
            wire('Target.getTargetInfo', {'targetId': key})['targetInfo']['url'] == url for key in added
        )
        print(
            json.dumps(
                {
                    'profile': profile,
                    'anchors': len(before),
                    'visible': lab.visible,
                    'reply_kind': kind,
                    'added': len(added),
                    'matching': matching,
                    'unchanged': before <= lab.pages(),
                    'same_process': identity(lab) == process,
                }
            ),
            flush=True,
        )
        raise
    wait(lambda: lab.pages() != before)
    (opened,) = lab.pages() - before
    info = wire('Target.getTargetInfo', {'targetId': opened})['targetInfo']
    assert not info.get('openerId')
    assert window(opened) not in windows.values()
    wait(lambda: wire('Target.getTargetInfo', {'targetId': opened})['targetInfo']['url'] == url)
    context = info['browserContextId']
    owned = set()

    def inventory():
        return task_targets(wire('Target.getTargets')['targetInfos'], owned, url, context)

    assert [t['targetId'] for t in inventory()] == [opened]
    sid = wire('Target.attachToTarget', {'targetId': opened, 'flatten': True})['sessionId']
    try:

        def selected():
            result = wire(
                'Runtime.evaluate',
                {
                    'expression': 'document.getElementById("profile_path")?.textContent',
                    'returnByValue': True,
                },
                sid,
            )['result'].get('value')
            return bool(result) and Path(result).resolve() == lab.data / profile

        wire('Page.navigate', {'url': 'chrome://version/'}, sid)
        wait(selected)
    finally:
        wire('Target.detachFromTarget', {'sessionId': sid})
    assert lab.pages() == before | {opened}
    assert not close_task_targets(lab.control, inventory)
    assert lab.pages() == before and identity(lab) == process
    for target in before:
        assert window(target) == windows[target]
        assert wire('Target.getTargetInfo', {'targetId': target})['targetInfo']['url'] == 'about:blank'
    print(
        json.dumps(
            {
                'profile': profile,
                'anchors': len(before),
                'visible': lab.visible,
                'ack': True,
                'new_window': 1,
                'confirmed_profile': True,
                'cleanup': True,
            }
        ),
        flush=True,
    )


def run():
    if not __debug__ or sys.platform != 'darwin' or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires a disposable Mac test home')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=('Default', 'Profile 1'), required=True)
    parser.add_argument('--no-pages', action='store_true')
    parser.add_argument('--visible', action='store_true', help='Show only the disposable test windows')
    args = parser.parse_args()
    with browser(paired=True, visible=args.visible) as lab:
        process = identity(lab)
        roots = discover(lab)
        anchors = {view.anchor for view in roots.values()}
        assert len(anchors) == 2 and lab.pages() == anchors
        if args.no_pages:
            # Remove only this test's two blank anchors, not arbitrary inventory.
            for target in anchors:
                assert lab.control.call('Target.closeTarget', {'targetId': target})['success']
            wait(lambda: not lab.pages())
            anchors.clear()
        # Exactly one launch per process, even after an uncertain reply.
        exercise(lab, process, args.profile, anchors)


if __name__ == '__main__':
    run()
