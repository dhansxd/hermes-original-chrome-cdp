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
        self._endpoint = None
        self.lock = threading.Lock()
        self.closed = False

    def close(self):
        with self.lock:
            self.closed = True
            if self._app:
                self._app.close()
                self._app = None

    def principal(self, *, platform, actor, chat_id, chat_type):
        """Owner namespace comes from the host's channel, not a site request."""
        if self.closed:
            raise EngineError('channel_offline')
        if platform == 'telegram':
            config = self.settings()
            if not config or not isinstance(config, dict):
                raise EngineError('channel_offline')
            if (
                not config.get('owner_id')
                or not actor
                or actor != chat_id
                or actor != str(config.get('owner_id'))
                or chat_type not in ('dm', 'private')
            ):
                raise EngineError('owner_dm_required')
            return actor, config
        if platform in ('cli', 'tui', 'desktop'):
            return 'local:' + str(os.getuid()), None
        raise EngineError('unsupported_channel')

    def _telegram(self, config):
        with self.lock:
            if self.closed or (self._app is not None and self._endpoint != config):
                raise EngineError('channel_offline')
            if self._app is None:
                try:
                    self._app = MiniApp(config)
                    self._endpoint = dict(config)
                except Exception:
                    raise EngineError('channel_offline') from None
            return self._app

    def monitor(self, task, **context):
        owner, config = self.principal(**context)
        if context['platform'] != 'telegram':
            raise EngineError('unsupported_channel')
        app = self._telegram(config)
        prior = task.panel
        if prior and prior.status == 'waiting':
            if not prior.live or prior.destination.owner != owner or not prior.announced:
                raise EngineError('controller_busy')
            return dict(success=True, executor='independent', status='monitor_active')
        if prior:
            prior.close()
        panel = Panel(task, owner, revoke=app.launches.revoke)
        try:
            app.announce(panel, self.post)
            if panel.status != 'waiting':
                raise EngineError('controls_unavailable')
            panel.announced = True
        except Exception:
            panel.close()
            raise
        return dict(success=True, executor='independent', status='monitor_sent')

    def run(self, task, spec, *, platform, actor, chat_id, chat_type, observe=False, proof=None):
        if self.closed:
            raise EngineError('channel_offline')
        if observe and platform != 'telegram':
            return wait_for(task, spec)
        owner, config = self.principal(platform=platform, actor=actor, chat_id=chat_id, chat_type=chat_type)
        if platform == 'telegram':
            app = self._telegram(config)
            if observe or proof is not None:
                launch = None

                def notify(state):
                    nonlocal launch
                    existing = task.panel
                    if existing and existing.live:
                        if existing.status == 'waiting':
                            if existing.destination.owner != owner or not existing.announced:
                                raise EngineError('controller_busy')
                            return
                        existing.close()
                    panel = Panel(task, owner)
                    launch = app.announce(panel, self.post)

                try:
                    if observe:
                        return wait_for(task, spec, announce=notify)
                    return prompt(
                        task, owner, spec, lambda r: app.present(r, self.post), proof=proof, announce=notify
                    )
                finally:
                    if launch:
                        app.launches.drop(launch)
            return prompt(task, owner, spec, lambda r: app.present(r, self.post))
        if platform != 'desktop' and (not sys.stdin or not sys.stdin.isatty()):
            raise EngineError('interactive_terminal_required')
        return prompt(
            task,
            owner,
            spec,
            desktop if platform == 'desktop' else terminal,
            proof=proof,
        )
