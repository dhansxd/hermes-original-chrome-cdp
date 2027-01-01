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
from .telegram_private import LaunchQueries, MiniApp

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
                    result = child.poll()
                    if result is None and (form.claimed or time.monotonic() < deadline):
                        if request.status != 'processing':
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
    def __init__(self, settings, post, *, workspace=None, connectors=None):
        self.settings = settings
        self.post = post
        self.stores = Stores(workspace)
        self.sites = {}
        self.verification = {}
        self.presenters = {}
        if isinstance(connectors, dict) and connectors:
            from .connectors import connect
            connect(self, connectors, workspace)
        self.pending = {}
        self.queries = LaunchQueries()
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
                    self._live = LiveApp(settings, provider, self.post.binding[1], queries=self.queries)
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
        if (platform and actor and chat_type in ('dm', 'private')
                and (direct or (chat_id and platform in self.presenters))):
            return platform + ':' + actor, None
        raise EngineError('unsupported_channel')

    def presenter(self, context, config):
        platform = context['platform']
        if platform == 'telegram':
            app = self._telegram(config)
            return lambda request: app.present(request, self.post)
        if platform == 'desktop':
            return desktop
        if platform in ('cli', 'tui'):
            if not sys.stdin or not sys.stdin.isatty():
                raise EngineError('interactive_terminal_required')
            return terminal
        adapter = self.presenters.get(platform)
        if adapter is None:
            raise EngineError('unsupported_channel')

        def present(request):
            try:
                adapter.present(request, actor=context['actor'], chat_id=context['chat_id'])
            except Exception:
                pass
            # A transport's return value or diagnostics must never reach the tool.
            if request.status in ('waiting', 'showing'):
                if request.receive(request.destination.owner, 'cancel') == 'cancelled':
                    return 'channel_offline'
            return request.status

        return present

    def _telegram(self, config):
        with self.lock:
            if self.closed or (self._app is not None and self._endpoint != config):
                raise EngineError('channel_offline')
            if self._app is None:
                try:
                    self._app = MiniApp(config, queries=self.queries)
                    self._endpoint = dict(config)
                except Exception:
                    raise EngineError('channel_offline') from None
            return self._app

    def cancel(self, route):
        with self.lock:
            for request, key in self.pending.items():
                if key == route:
                    request.receive(request.destination.owner, 'cancel')

    def exchange(self, spec, task_id, route, *, stores=None, **context):
        owner, config = self.principal(**context)
        request = ItemRequest(stores if stores is not None else self.stores, owner, task_id, spec)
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
            try:
                status = self.presenter(context, config)(request)
            except EngineError as error:
                if str(error) != 'interactive_terminal_required':
                    raise
                status = 'interactive_terminal_required'
            return dict(success=status in ('saved', 'updated', 'deleted', 'viewed'),
                        operation=request.destination.operation, status=status)
        finally:
            request.receive(request.destination.owner, 'cancel')
            with self.lock:
                self.pending.pop(request, None)

    def run(self, task, spec, *, platform, actor, chat_id, chat_type, observe=False, proof=None,
            expected_target=None, stores=None):
        if self.closed:
            raise EngineError('channel_offline')
        if observe:
            return wait_for(task, spec)
        context = dict(platform=platform, actor=actor, chat_id=chat_id, chat_type=chat_type)
        source = spec.get('source') if isinstance(spec, dict) else None
        verify = source in ('totp', 'email', 'magic_link')
        # A matching session or the remaining fields can make a form unnecessary.
        deferred = isinstance(spec, dict) and ('fields' in spec or proof is not None)
        owner, config = self.principal(**context, direct=verify or source == 'stored' or deferred)
        if verify:
            from .connectors import verify_step
            return verify_step(task, owner, spec, proof, expected_target, self.verification)

        if source == 'stored':
            present = None
        elif deferred and platform != 'desktop':
            def present(request):
                _, settings = self.principal(**context)
                return self.presenter(context, settings)(request)
        else:
            present = self.presenter(context, config)

        return prompt(
            task,
            owner,
            spec,
            present,
            proof=proof,
            stores=stores if stores is not None else self.stores,
            expected_target=expected_target,
        )
