"""Private delivery controls. The hostname, owner and bot are administrator settings, never tool arguments."""

import json
import os
import subprocess
import sys
import threading

from .harness import EngineError
from .panel import Panel
from .continuity import wait_for
from .private import LocalForm, terminal
from .private_session import prompt
from .telegram_private import MiniApp


def _open_window(address):
    # Pass the one-use local capability over stdin, not in argv or chat.
    result = subprocess.run(
        ['/usr/bin/osascript', '-'],
        input=('open location ' + json.dumps(address)).encode(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=12,
    )
    if result.returncode:
        raise EngineError('channel_offline')


def desktop(request):
    with LocalForm(request) as form:
        form.open_private(_open_window)
        while request.status in ('waiting', 'processing') and not request.done.wait(0.2):
            pass
        return request.status


class Channels:
    def __init__(self, settings, post):
        self.settings = settings
        self.post = post
        self._app = None
        self.lock = threading.Lock()
        self.closed = False

    def close(self):
        with self.lock:
            self.closed = True
            if self._app:
                self._app.close()
                self._app = None

    def run(self, task, spec, *, platform, actor, chat_id, chat_type, observe=False, proof=None):
        if self.closed:
            raise EngineError('channel_offline')
        if observe and platform != 'telegram':
            return wait_for(task, spec)
        if platform == 'telegram':
            config = self.settings()
            if not config or not isinstance(config, dict):
                raise EngineError('channel_offline')
            if (
                not actor
                or actor != chat_id
                or actor != str(config.get('owner_id'))
                or chat_type not in ('dm', 'private')
            ):
                raise EngineError('owner_dm_required')
            with self.lock:
                if self.closed:
                    raise EngineError('channel_offline')
                if self._app is None:
                    try:
                        self._app = MiniApp(config)
                    except Exception:
                        raise EngineError('channel_offline') from None
                app = self._app
            if observe or proof is not None:
                launch = None

                def notify(state):
                    nonlocal launch
                    panel = Panel(task, actor)
                    launch = app.launches.add(panel)
                    link = 'https://t.me/' + app.bot + '?startapp=' + launch
                    if not self.post(
                        'Original Chrome · Menunggu hasil di situs. Status dan jeda:\n' + link
                    ).ok:
                        raise EngineError('channel_offline')

                try:
                    if observe:
                        return wait_for(task, spec, announce=notify)
                    return prompt(
                        task, actor, spec, lambda r: app.present(r, self.post), proof=proof, announce=notify
                    )
                finally:
                    if launch:
                        app.launches.drop(launch)
            return prompt(task, actor, spec, lambda r: app.present(r, self.post))
        if platform in ('cli', 'tui', 'desktop'):
            if platform != 'desktop' and (not sys.stdin or not sys.stdin.isatty()):
                raise EngineError('interactive_terminal_required')
            return prompt(
                task,
                'local:' + str(os.getuid()),
                spec,
                desktop if platform == 'desktop' else terminal,
                proof=proof,
            )
        raise EngineError('unsupported_channel')
