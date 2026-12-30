"""Private delivery controls. The hostname, owner and bot are administrator settings, never tool arguments."""

import json
import os
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from .continuity import wait_for
from .exchange import ItemRequest, Stores
from .harness import EngineError
from .private import LocalForm, account_hint, terminal
from .private_session import prompt
from .telegram_private import MiniApp

VIEW_START_SECONDS = 12


@contextmanager
def _open_window(origin, ticket):
    # The fixed helper receives only a loopback origin and a one-use launch ticket.
    # No open-location URL, request value, host environment or remote debugger.
    script = Path(__file__).with_name('desktop_view.js')
    with TemporaryDirectory(prefix='oc-view-') as home:
        child = subprocess.Popen(
            ['/usr/bin/osascript', '-l', 'JavaScript', str(script)],
            env={'HOME': home, 'CFFIXED_USER_HOME': home, 'TMPDIR': home, 'LANG': 'en_US.UTF-8'},
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            with child.stdin as pipe:
                pipe.write(json.dumps({'origin': origin, 'ticket': ticket}).encode())
            yield child
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=2)


def desktop(request):
    with LocalForm(request) as form:
        try:
            with form.launch(_open_window) as child:
                deadline = time.monotonic() + VIEW_START_SECONDS
                while request.status in ('waiting', 'processing', 'showing') and not request.done.wait(0.2):
                    if request.status == 'processing':
                        continue
                    result = child.poll()
                    if result is None and (form.claimed or time.monotonic() < deadline):
                        request.poll_site()
                        continue
                    # Never turn a racing delivery into a failure or a second prompt.
                    if request.receive(request.destination.owner, 'cancel') == 'cancelled':
                        return 'cancelled' if result == 0 and form.claimed else 'channel_offline'
        except (OSError, subprocess.SubprocessError):
            if request.receive(request.destination.owner, 'cancel') == 'cancelled':
                return 'channel_offline'
        return request.status


class Channels:
    def __init__(self, settings, post, *, workspace=None):
        self.settings = settings
        self.post = post
        self.stores = Stores(workspace)
        self.pending = {}
        self._app = None
        self._live = None
        self._endpoint = None
        self.lock = threading.Lock()
        self.closed = False

    def close(self):
        with self.lock:
            self.closed = True
            for request in self.pending:
                request.receive(request.destination.owner, 'cancel')
            if self._app:
                self._app.close()
                self._app = None
            if self._live:
                self._live.close()
                self._live = None

    def live(self, provider, settings, *, platform, actor, chat_id, chat_type):
        if (platform != 'telegram' or not actor or not actor.isdecimal() or actor != chat_id
                or chat_type not in ('dm', 'private')):
            raise EngineError('owner_dm_required')
        if not settings or not self.post.binding:
            raise EngineError('live_browser_offline')
        try:
            from .live_telegram import LiveApp

            with self.lock:
                if self.closed:
                    raise EngineError('live_browser_offline')
                if not self._live:
                    self._live = LiveApp(settings, provider, self.post.binding[1])
                app = self._live
            if app.settings == settings and app.announce(actor, self.post):
                return dict(success=True, status='live_button_sent')
        except ImportError:
            raise EngineError('webrtc_unavailable') from None
        except Exception:
            pass
        raise EngineError('live_browser_offline')

    def principal(self, *, platform, actor, chat_id, chat_type, direct=False):
        """Owner namespace comes from the host's channel, not a site request."""
        if self.closed:
            raise EngineError('channel_offline')
        if platform == 'telegram':
            config = self.settings()
            if direct and config is None:
                config = {}
            if not isinstance(config, dict) or (not direct and not config):
                raise EngineError('channel_offline')
            if (
                not actor or not actor.isdecimal()
                or actor != chat_id
                or (config.get('owner_id') and actor != str(config['owner_id']))
                or chat_type not in ('dm', 'private')
            ):
                raise EngineError('owner_dm_required')
            return actor, config
        if platform in ('cli', 'tui', 'desktop'):
            return 'local:' + str(os.getuid()), None
        if direct and platform and actor and chat_type in ('dm', 'private'):
            return platform + ':' + actor, None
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

    def cancel(self, route):
        with self.lock:
            for request, key in self.pending.items():
                if key == route:
                    request.receive(request.destination.owner, 'cancel')

    def exchange(self, spec, task_id, route, **context):
        owner, config = self.principal(**context)
        request = ItemRequest(self.stores, owner, task_id, spec)
        return self._present(request, route, context, config)

    def show_result(self, order, reveal, task, route, context):
        owner, config = self.principal(**context)
        if owner != order.owner:
            return False
        spec = dict(operation='view', provider=order.origin, label=order.field, kind=order.kind)
        site = dict(profile=task.identity.profile, project=order.project, account_hint=account_hint(order.account))
        request = ItemRequest(self.stores, owner, task.identity.task, spec, site_value=reveal, site=site)
        with task._state:
            if task.phase != 'active' or task.pending is not None:
                return False
            task.pending = request
        try:
            return self._present(request, route, context, config)['status'] == 'viewed'
        finally:
            with task._state:
                if task.pending is request:
                    task.pending = None

    def _present(self, request, route, context, config):
        with self.lock:
            if self.closed:
                raise EngineError('channel_offline')
            self.pending[request] = route
        try:
            if context['platform'] == 'telegram':
                status = self._telegram(config).present(request, self.post)
            elif context['platform'] == 'desktop':
                status = desktop(request)
            elif sys.stdin and sys.stdin.isatty():
                status = terminal(request)
            else:
                status = 'interactive_terminal_required'
            return dict(success=status in ('saved', 'updated', 'deleted', 'viewed'),
                        operation=request.destination.operation, status=status)
        finally:
            request.receive(request.destination.owner, 'cancel')
            with self.lock:
                self.pending.pop(request, None)

    def run(self, task, spec, *, platform, actor, chat_id, chat_type, observe=False, proof=None,
            expected_target=None):
        if self.closed:
            raise EngineError('channel_offline')
        if observe:
            return wait_for(task, spec)
        direct = isinstance(spec, dict) and spec.get('source') == 'stored'
        owner, config = self.principal(platform=platform, actor=actor, chat_id=chat_id,
                                       chat_type=chat_type, direct=direct)
        if direct:
            return prompt(task, owner, spec, None, proof=proof, stores=self.stores, expected_target=expected_target)
        if platform == 'telegram':
            app = self._telegram(config)
            return prompt(task, owner, spec, lambda r: app.present(r, self.post), proof=proof,
                          stores=self.stores, expected_target=expected_target)
        if platform != 'desktop' and (not sys.stdin or not sys.stdin.isatty()):
            raise EngineError('interactive_terminal_required')
        return prompt(
            task,
            owner,
            spec,
            desktop if platform == 'desktop' else terminal,
            proof=proof,
            stores=self.stores,
            expected_target=expected_target,
        )
