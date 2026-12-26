"""Separate non-interactive AX test application. No plugin, browser, or host imports."""

import os
import select
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import psutil


@contextmanager
def ax_peer(root, relay, target):
    # Headless Chrome exposes no AXWindows. Use actual target bounds and a separate
    # test application's AX tree. No AX connection to a daily process or the desktop.
    assert sys.platform == 'darwin' and os.environ.get('OC_DISPOSABLE_TEST') == 'yes'
    assert __debug__ and relay.identity is None
    frame = relay.wire.call('Browser.getWindowForTarget', {'targetId': target})['bounds']
    exe = root / 'surface'
    subprocess.run(
        [
            '/usr/bin/clang',
            '-fobjc-arc',
            '-framework',
            'AppKit',
            '-o',
            exe,
            Path(__file__).with_name('ax_surface.m'),
        ],
        check=True,
        timeout=25,
    )
    with subprocess.Popen(
        [exe, *(str(frame[k]) for k in ('left', 'top', 'width', 'height'))],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as proc:

        def expect(line):
            ready, _, _ = select.select([proc.stdout], [], [], 4)
            assert ready and proc.stdout.readline() == line

        def update(action):
            proc.stdin.write(action)
            proc.stdin.flush()
            expect(b'updated\n')

        try:
            expect(b'ready\n')
            identity = {'pid': proc.pid, 'started': psutil.Process(proc.pid).create_time()}
            with patch.object(relay, 'identity', identity):
                yield update
        finally:
            try:
                proc.communicate(b'q', timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            assert proc.returncode == 0
