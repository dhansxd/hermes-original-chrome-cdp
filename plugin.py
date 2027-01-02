"""Original Chrome with task-owned sessions and an independent page executor."""
import atexit
from contextlib import nullcontext
from contextvars import copy_context
import hashlib
import json
import logging
import os
import random
import re
import sys
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from weakref import WeakSet

from agent.browser_provider import BrowserProvider

if __package__:
    from .original_engine.windows import Windows, visibility, close_physical
    from .independent_tool import SESSION_HELP, TOOL, admission_error, can_start_task, register_independent
    from .native_auth import auth_prompt
    from .relay import ChromeSession, DISCONNECTED
    from .startup import CHROME, PERSONAL
    from .profiles import ChromeProfile, get_profile, list_profiles, live_profile, profile_directory, verify_profile
    from .profile_rules import ProfileRules
    from .windows_chrome import WindowsChrome
else:
    from original_engine.windows import Windows, visibility, close_physical
    from independent_tool import SESSION_HELP, TOOL, admission_error, can_start_task, register_independent
    from native_auth import auth_prompt
    from relay import ChromeSession, DISCONNECTED
    from startup import CHROME, PERSONAL
    from profiles import ChromeProfile, get_profile, list_profiles, live_profile, profile_directory, verify_profile
    from profile_rules import ProfileRules
    from windows_chrome import WindowsChrome

NAME = 'original-chrome-default'
PROFILE_TOOL = 'chrome_profiles'
WINDOW_ACTIONS = ('keep_window', 'list_windows', 'close_window', 'auth_prompt')
INDEPENDENT_WINDOWS = ('minimize_window', 'restore_window', 'window_timer', 'list_manual_windows', 'disconnect_cdp')
SESSION_ID = re.compile(r'hc-[0-9a-f]{20}-[0-9a-f]{20}(?:-[0-9a-f]{12})?')


@dataclass
class SessionProfile:
    owner: tuple
    profile: ChromeProfile | None = None
    browser_name: str | None = None
    switching: bool = False
    finished: bool = False
    turn_id: str = ''
    alias: str = 'default'
    platform: str = ''
    kept_title: str | None = None
    parked: bool = False
    writer: str | None = None
    device: str = 'local'
    requested_target: str | None = None
    draft_directory: Path | None = None
    attachment: dict | None = None
    manual_wire: tuple | None = None
    recover_on_start: bool = False

    def kept_window_info(self):
        info = {'session': self.browser_name, 'title': self.kept_title}
        # The relay may reconnect through a surviving popup if the requested tab closes.
        if self.requested_target is not None:
            info['target'] = self.requested_target
        return info


class ChromeProvider(BrowserProvider):
    name = NAME
    display_name = 'Original Chrome · CDP'
    observation_context = None

    def __init__(self, get_setting=lambda key: None, *, data=PERSONAL, set_setting=None, cleanup_directory=None):
        self.get_setting, self.data = get_setting, data
        self.set_setting = set_setting
        self.cleanup_directory = cleanup_directory
        self.windows = None
        self.independent_selected = None  # set by the independent Hermes adapter
        self.sessions = {}
        self.independent = {}
        self.independent_names = {}
        self.owners = {}
        self.waiting = {}
        self.finishing = set()
        self.retired_supervisors = WeakSet()
        self.profile_choices = {}
        self.profile_routes = {}
        self.rules = ProfileRules(get_setting, set_setting)
        self.parents = {}
        self.windows_devices = {}
        self.lock = threading.RLock()
        self.unloading = False
        # Finalize local transports here. Windows also records unconfirmed window cleanup.
        atexit.register(self.unload)

    def is_available(self):
        # Keep routing to this provider even when the selected browser is unavailable.
        return sys.platform == 'darwin' and (self.default_device() != 'local' or CHROME.exists())

    def execution_mode(self):
        # Hermes does not apply plugin.yaml defaults to get_config().
        return self.get_setting('execution_mode') or 'independent'

    def get_setup_schema(self):
        return {'name': self.display_name, 'badge': 'local',
                'tag': 'Your signed-in Chrome; separate agent windows; no profile copy', 'env_vars': []}

    def configured_devices(self):
        settings = self.get_setting('windows_devices')
        return settings if isinstance(settings, dict) else {}

    def default_device(self):
        name = self.get_setting('default_device')
        return 'local' if name is None else name

    def validate_device(self, device):
        if device != 'local' and (not isinstance(device, str)
                or not isinstance(self.configured_devices().get(device), dict)):
            raise ValueError('Chrome device is unavailable. Use chrome_profiles list_devices and set_device.')

    def require_device(self, device):
        active = self.default_device()
        self.validate_device(active)
        if device != active:
            raise RuntimeError(f'Chrome device {device!r} is inactive. The selected device is {active!r}.')

    def desktop(self, device):
        self.require_device(device)
        if device == 'local':
            return None
        settings = self.configured_devices()[device]
        key = (device, json.dumps(settings, sort_keys=True))
        if key not in self.windows_devices:
            self.windows_devices[key] = WindowsChrome(device, settings)
        return self.windows_devices[key]

    def profile_list(self, device):
        desktop = self.desktop(device)
        return desktop.profiles() if desktop else list_profiles(self.data)

    def profile_at(self, device, identifier):
        desktop = self.desktop(device)
        if desktop:
            return desktop.profile(identifier or self.configured_devices()[device].get('profile_directory'))
        return get_profile(identifier, self.data)

    def verify_at(self, device, profile):
        if device == 'local':
            self.require_device(device)
            return verify_profile(profile, self.data)
        current = self.profile_at(device, profile.id)
        if current.identity != profile.identity:
            raise RuntimeError('The selected Windows Chrome profile was replaced. Select it again.')
        return current

    @staticmethod
    def rule_namespace(choice):
        device = choice.device
        return '' if device == 'local' else 'windows/' + device + '/'

    def _kept_choice(self, name):
        choice = self.profile_choices.get(self.profile_routes.get(name))
        return choice if choice and choice.browser_name == name and choice.kept_title is not None else None

    def _browser_sessions(self, name):
        key = 'bu-named-' + name
        return [(ident, session) for ident, session in self.sessions.items()
                if self.independent_names.get(ident) == name or session.cache_key.split('@', 1)[0] == key]

    def _task_owns_window(self, name, choice, session):
        if (self.unloading or name in self.finishing or choice is None or choice.finished
                or choice.switching or choice.browser_name != name or self.owners.get(name) != choice.owner):
            return False
        if choice.kept_title is not None:
            return session.kept_window_exists()
        with session.lock:
            # A prestarted endpoint discarded before publication never served a Hermes client.
            return (session.accepted_client and session.ready and not session.closed
                    and not session.disconnected and bool(session.owned))

    @staticmethod
    def _session_info(identifier, session):
        return {'session_name': 'original-chrome-' + identifier, 'bb_session_id': identifier,
                'cdp_url': session.url, 'features': {'original_chrome': True}}

    @staticmethod
    def _unavailable_session():
        # An exception here makes the native Hermes dispatcher start local Chromium.
        return {'session_name': NAME + '-unloaded', 'bb_session_id': 'unloaded',
                'cdp_url': 'ws://original-chrome-provider-unloaded.invalid/devtools/browser/unloaded',
                'features': {'original_chrome': True}}

    def _allocate(self, identifier, name, device, choice):
        desktop = self.desktop(device)
        profile = choice.profile if choice and choice.browser_name == name else None
        if profile is None and desktop:
            profile = self.profile_at(device, None)
        directory = profile.id if profile else profile_directory(self.get_setting('profile_directory'))
        cleanup_file = (self.cleanup_directory() / desktop.guard_key.name / (identifier + '.json')
                        if desktop and self.cleanup_directory is not None else None)
        settings_context = copy_context()
        data = self.data
        check_profile = live_profile(profile, data) if profile and desktop is None else None

        def check_binding():
            # Private callbacks can run long after pre_tool_call,
            # with no new host admission. Never resolve a replacement session.
            self.require_device(device)
            if desktop is not None:
                settings = self.configured_devices().get(device)
                key = (device, json.dumps(settings, sort_keys=True))
                if self.windows_devices.get(key) is not desktop:
                    raise RuntimeError('The selected Chrome device configuration changed.')
            elif check_profile is not None:
                if self.data != data:
                    raise RuntimeError('The selected Chrome profile location changed.')
                check_profile()

        session = ChromeSession(data, directory, profile_identity=profile.identity if profile else None,
                                desktop=desktop,
                                check_device=lambda: settings_context.copy().run(check_binding))
        session.cleanup_file = cleanup_file
        return session

    def allocate_independent(self, choice):
        # Called under the admission lock; no entry in the native supervisor registry.
        name = choice.browser_name
        if self._browser_sessions(name):
            raise RuntimeError('The task already has a browser writer.')
        identifier = uuid.uuid4().hex
        session = self._allocate(identifier, name, choice.device, choice)
        if self.windows and choice.device == 'local':
            session.ledger = self.windows
            session.window_request = (name, choice.owner, choice.alias, choice.recover_on_start)
        session.cache_key = 'independent:' + identifier
        self.sessions[identifier] = session
        self.independent_names[identifier] = name
        return session

    def create_session(self, task_id):
        # Startup failures stay on this provider's CDP endpoint. A create_session
        # exception would make Hermes fall back to packaged Chromium.
        try:
            mode = self.execution_mode()
        except Exception:
            return self._unavailable_session()
        if mode != 'native':
            return self._unavailable_session()
        with self.lock:
            name = task_id.removeprefix('bu-named-').split('@', 1)[0]
            choice = self.profile_choices.get(self.profile_routes.get(name))
            if choice and choice.writer == TOOL:
                return self._unavailable_session()
            device = choice.device if choice else self.default_device()
            try:
                self.require_device(device)
            except (ValueError, RuntimeError):
                return self._unavailable_session()
            for identifier, session in self._browser_sessions(name):
                if session.cache_key == task_id and self._task_owns_window(name, choice, session):
                    return self._session_info(identifier, session)
            # Finalization removes the hook's admission for this exact native name.
            if (self.unloading or self._kept_choice(name) or name in self.finishing
                    or (task_id.startswith('bu-named-') and name not in self.owners)):
                return self._unavailable_session()
            identifier = uuid.uuid4().hex
            try:
                session = self._allocate(identifier, name, device, choice)
                desktop = session.desktop
            except (KeyError, OSError, RuntimeError, ValueError) as error:
                logging.getLogger(__name__).warning('Original Chrome could not open the selected device: %s', error)
                return self._unavailable_session()
            session.cache_key = task_id
            self.sessions[identifier] = session
        if desktop:
            # SSH and Windows desktop startup can exceed the native driver's
            # attach deadline. Preserve transport errors on the relay just as
            # local startup does, so Hermes keeps the user-selected provider.
            try:
                session._start()
            except Exception:
                pass
        return self._session_info(identifier, session)

    def close_session(self, session_id, *, force=False):
        with self.lock:
            session = self.sessions.get(session_id)
            if session is None:
                return True
            independent = self.independent_names.get(session_id)
            name = independent or session.cache_key.removeprefix('bu-named-').split('@', 1)[0]
            owner = self.owners.get(name)
            choice = self.profile_choices.get(self.profile_routes.get(name))
            # Hermes may release its idle cache entry between two calls of the same turn.
            # The task's end/Stop hooks still own the physical window and its cleanup.
            if not force and self._task_owns_window(name, choice, session):
                return True
            with session.lock:
                session.closed = True
            peers = list(self.sessions.values())
        supervisor_stopped = True
        try:
            if independent:
                task = self.independent.get(independent)
                if task is not None:
                    task.stop()
            else:
                from tools.browser_supervisor import SUPERVISOR_REGISTRY
                SUPERVISOR_REGISTRY.stop(session.cache_key)
                # Native browser_exec also supervises this relay under its Hermes task ID.
                # Another window of the task may already have replaced that connection.
                if owner and owner[0] and owner[0] != session.cache_key:
                    task_id = owner[0]
                    current = SUPERVISOR_REGISTRY.get(task_id)
                    if current is not None and current.cdp_url == session.url:
                        current.stop()  # Stop this connection even if a peer replaces the registry entry.
                        with self.lock:
                            self.retired_supervisors.add(current)
                    with self.lock:
                        current = SUPERVISOR_REGISTRY.get(task_id)
                        if current in self.retired_supervisors and not any(
                            key != name and other[0] == task_id
                            for key, other in self.owners.items() if key not in self.finishing
                        ):
                            SUPERVISOR_REGISTRY.stop(task_id)
        except Exception:
            supervisor_stopped = False
        try:
            peer_wire = next((p.wire for p in peers if p is not session and p.wire and not p.wire.closed
                              and p.data == session.data
                              and (not session.owned or p.identity == session.identity)), None)
            success = session.close(cleanup_wire=peer_wire) and supervisor_stopped
        except Exception:
            success = False
        if success:
            with self.lock:
                self.sessions.pop(session_id, None)
                if independent:
                    self.independent.pop(independent, None)
                    self.independent_names.pop(session_id, None)
        else:
            logging.getLogger(__name__).warning('Original Chrome session cleanup is not confirmed.')
        return success

    def emergency_cleanup(self, session_id):
        self.close_session(session_id, force=True)

    def unload(self):
        with self.lock:
            self.unloading = True
            # Unloading the host is not a user Stop. No pending secret or browser action is replayed.
            if self.windows:
                for name, task in self.independent.items():
                    relay = task.engine.relay
                    if (name in self.finishing or not relay.window_key or relay.closed or relay.manual_window
                            or relay.private_phase or relay.private_residue or task.pending
                            or task.phase not in ('active', 'waiting', 'unconfirmed', 'parked')):
                        continue
                    relay.detach_only = True
                    relay.release_on_close = task.phase == 'parked'
                    relay.interrupted_on_close = not relay.release_on_close
        self.finish(completed=True, interrupted=True)
        with self.lock:
            identifiers = list(self.sessions)
        for identifier in identifiers:
            self.close_session(identifier)
        with self.lock:
            complete = not self.sessions and not self.owners
            if complete:
                self.waiting.clear()
                self.parents.clear()
                atexit.unregister(self.unload)
            else:
                logging.getLogger(__name__).warning(
                    'Original Chrome unload has pending cleanup (%d sessions, %d agents).',
                    len(self.sessions), len(self.owners))
        return complete

    def _resolve_choice(self, alias, owner, turn, *, named, browse, selection, device):
        """Resolve a live ID or an alias before allocating a native session."""
        if not isinstance(alias, str):
            raise ValueError('Invalid browser session name.')
        direct = self.profile_routes.get(alias)
        if direct is not None:
            choice = self.profile_choices[direct]
            if (choice.owner != owner or choice.turn_id != turn) and not choice.parked:
                raise ValueError('This Chrome session belongs to another task or turn.')
            if choice.parked and (not (browse or selection) or alias != choice.browser_name):
                raise ValueError('Use the current kept Chrome window ID to continue.')
            return direct
        if SESSION_ID.fullmatch(alias):
            raise ValueError('This Chrome session has closed or is unavailable. Use list_windows to see kept windows.')

        current = [key for key, item in self.profile_choices.items()
                   if item.owner == owner and item.turn_id == turn and item.alias == alias]
        active = [key for key in current if self.profile_choices[key].browser_name in self.owners]
        if len(active) > 1:
            raise ValueError('Several windows have this name. Use the session ID returned by chrome_profiles.')
        if active:
            return active[0]
        has_selection = any(self.profile_choices[key].profile is not None for key in current)
        if named and owner[1] and (selection or (browse and not has_selection)):
            parked = [key for key, item in self.profile_choices.items()
                      if item.parked and not item.finished and item.owner[1:] == owner[1:] and item.alias == alias
                      and (not selection or (item.device == device and item.profile.id == selection))
                      and any(session.kept_window_exists() for _, session in self._browser_sessions(item.browser_name))]
            if len(parked) > 1:
                raise ValueError('Several kept windows have this name. Use the session ID from chrome_profiles list_windows.')
            if parked:
                return parked[0]
        return current[0] if current else None

    def _release_closed_kept_windows(self):
        with self.lock:
            parked = [(key, item.turn_id, self._browser_sessions(item.browser_name))
                      for key, item in self.profile_choices.items() if item.parked and not item.finished]
        for key, turn, sessions in parked:
            try:
                # A lost connection cannot establish that the user closed the window.
                if any(not session.ready or session.closed or session.disconnected
                       or any(t['type'] == 'page' for t in session._inventory()) for _, session in sessions):
                    continue
            except (OSError, RuntimeError, TimeoutError):
                continue
            self.finish(session_name=key, expected_turn=turn, completed=True)

    def prepare_call(self, tool_name, args, task_id, session_id='', session_key='', **kwargs):
        # Native vault list/unlock do not act on a browser page.
        vault_page = tool_name == 'browser_vault' and args.get('action') in ('fill', 'fill_registration', 'enter_code', 'save_login')
        if tool_name not in {'browser_exec', 'browser_cdp', 'browser_dialog', PROFILE_TOOL, TOOL} and not vault_page:
            return None
        try:
            config = kwargs.get('config')
            if config is None:
                from hermes_cli.config import load_config_readonly
                config = load_config_readonly()
            selected = (config.get('browser', {}).get('cloud_provider') or '').strip().lower() == NAME
            mode = self.execution_mode() if selected else None
            if selected and mode not in ('native', 'independent'):
                return {'action': 'block', 'message': 'Unknown Original Chrome execution mode. No action was sent.'}
            independent_mode = mode == 'independent'
        except Exception:
            # A hook exception would let Hermes run the native tool.
            return {'action': 'block', 'message': 'Cannot read the browser selection. No action was sent.'}
        if not selected:
            if tool_name in {TOOL, PROFILE_TOOL}:
                return {'action': 'block', 'message': 'Original Chrome is not the selected browser.'}
            return None

        # Enforce the operator's route before allocating a session, even for a fresh alias.
        if tool_name == TOOL:
            if not independent_mode:
                return {'action': 'block', 'message': 'Independent browser mode is not enabled.'}
            if error := admission_error(args, self):
                return {'action': 'block', 'message': error}
            if args['action'] in ('credential', 'live_browser'):
                return None
        elif tool_name != PROFILE_TOOL:
            if independent_mode:
                return {'action': 'block', 'message': 'Use original_chrome for browser actions. No action was sent.'}
            if tool_name != 'browser_exec':
                return None
            kwargs['config'] = config
        # A manual listing starts a selection, not a writer. Keep its connection
        # on the same turn's profile choice through attach_window and inspect.
        if (tool_name == PROFILE_TOOL and args.get('action') in WINDOW_ACTIONS + INDEPENDENT_WINDOWS
                and args.get('action') != 'list_manual_windows'):
            if args['action'] == 'auth_prompt':
                # Hermes supplies the turn to the pre-tool hook but not the profile handler.
                return {'action': 'modify', 'args': {'_auth_turn_id': kwargs.get('turn_id', '')}}
            # These actions address an existing window using its public alias or retained ID.
            return None
        # Hermes reserves the top-level device argument for tool execution routing.
        chrome_device = args.get('chrome_device') if tool_name == PROFILE_TOOL else None
        if (tool_name == PROFILE_TOOL and args.get('action') == 'set_device' and task_id and session_id
                and chrome_device != self.default_device()):
            self._release_closed_kept_windows()
        with self.lock:
            if self.unloading:
                return {'action': 'block', 'message': 'Original Chrome provider is unloading.'}
            from gateway.session_context import get_session_env
            route = session_key or get_session_env('HERMES_SESSION_KEY', '') or session_id
            try:
                alias = args.get('session') or 'default'
                owner = (task_id, session_id, route)
                turn = kwargs.get('turn_id', '')
                browse = tool_name in {'browser_exec', TOOL}
                selection = args.get('profile') if not browse and args.get('action') == 'select' else None
                device = chrome_device or self.default_device()
                saved = None
                if (self.windows and (tool_name == TOOL or selection) and args.get('session') and device == 'local'
                        and alias not in self.profile_routes and isinstance(alias, str)
                        and not any(c.owner == owner and c.turn_id == turn and c.alias == alias
                                    and (c.profile is not None or c.browser_name in self.owners)
                                    for c in self.profile_choices.values())):
                    base, saved = self.windows.lookup(alias if SESSION_ID.fullmatch(alias) else None,
                                                      owner=owner, alias=alias)
                if saved:
                    if selection and saved['profile'] != selection:
                        raise ValueError('Close the kept Chrome window before switching its profile.')
                    if (not selection and args.get('action') != 'inspect' and not (
                            self.windows.can_select_tab(saved) and args.get('action') in (
                                'open', 'new_tab', 'capabilities', 'act'))):
                        raise ValueError('Inspect the retained window before taking another action.')
                    profile = self.profile_at(device, saved['profile'])
                    if list(profile.identity) != saved['profile_id']:
                        raise ValueError('The profile of this Chrome window was replaced.')
                    self.profile_choices[base] = SessionProfile(
                        owner, profile, base, alias=alias, turn_id=turn,
                        kept_title='Google Chrome' if saved['kept'] else None,
                        requested_target=saved['target'], attachment=saved)
                    self.profile_routes[base] = base
                else:
                    base = self._resolve_choice(alias, owner, turn, named=bool(args.get('session')),
                                                browse=browse, selection=selection, device=device)
                existing = self.profile_choices.get(base)
                resume = existing is not None and existing.parked
                handover = resume and existing.owner[1:] != owner[1:]
                if resume and (not session_id or not task_id or (not handover and existing.turn_id == turn)
                               or (handover and (alias != existing.browser_name or self.waiting.get(existing.owner[1])
                                                or existing.writer != TOOL))):
                    raise ValueError('Use the ID of an idle kept window from list_windows.')
                if browse and existing and existing.writer not in (None, tool_name):
                    mode = 'independent' if existing.writer == TOOL else 'native'
                    raise ValueError('This Chrome task already has a different browser writer. '
                                     f'Current mode: {mode}. No action sent. Do not replay it.')
                if resume and self.owners.get(existing.browser_name) != existing.owner:
                    raise ValueError('Use the ID of an idle kept window from list_windows.')
                # No profile, writer, or relay for an operation that needs a page we do not own.
                if tool_name == TOOL and not can_start_task(args) and (
                        not existing or (existing.browser_name not in self.independent and not existing.attachment)):
                    return {'action': 'block', 'message': 'open_site_first'}
                if resume:
                    if selection and (existing.device != device or existing.profile.id != selection):
                        raise ValueError('Close the kept Chrome window before switching its profile.')
                    if existing.finished or not any(s.kept_window_exists() for _, s in self._browser_sessions(existing.browser_name)):
                        raise ValueError('The kept Chrome window has closed. Start a new session if needed.')
                # A newly opened window gets a fresh native cache key even if its
                # predecessor was closed and reopened by alias in this very turn.
                namespace = base or uuid.uuid4().hex
                if tool_name in {PROFILE_TOOL, TOOL}:
                    name = private_session_name(alias, task_id, session_id, kwargs.get('turn_id', ''), namespace)
                    result = {'action': 'modify', 'args': {'session': name}}
                else:
                    result = prepare_call('browser_exec', args, task_id, session_id=session_id,
                                          provider_id=namespace, **kwargs)
            except (ValueError, OSError, RuntimeError) as error:
                return {'action': 'block', 'message': str(error)}
            if result and result.get('action') == 'modify':
                name = result['args']['session']
                base = base or name
                choice = self.profile_choices.setdefault(
                    base, SessionProfile(owner, alias=alias, device=self.default_device(), turn_id=turn))
                self.profile_routes[base] = base
                if choice.finished or choice.switching:
                    return {'action': 'block', 'message': 'This browser session is finishing or changing Chrome profile.'}
                platform = get_session_env('HERMES_SESSION_PLATFORM', '')
                if not resume:
                    choice.platform = platform
                if browse:
                    try:
                        self.require_device(choice.device)
                        if choice.profile is None:
                            choice.profile = self.choose_profile(choice)
                            choice.browser_name = base
                        else:
                            choice.profile = self.verify_at(choice.device, choice.profile)
                    except (OSError, ValueError, RuntimeError, KeyError) as error:
                        return {'action': 'block', 'message': f'Could not access Chrome on {choice.device!r}: {error}'}
                    name = choice.browser_name
                    if name in self.finishing:
                        return {'action': 'block', 'message': 'Original Chrome session is closing.'}
                if resume and selection:
                    try:
                        self.verify_at(choice.device, choice.profile)
                    except (OSError, ValueError, RuntimeError, KeyError) as error:
                        return {'action': 'block', 'message': str(error)}
                if resume:
                    independent = self.independent.get(choice.browser_name)
                    if independent is not None:
                        try:
                            resumed = independent.resume(session_id, 'parked', handover=handover)
                        except (RuntimeError, OSError, ValueError):
                            resumed = False
                        if not resumed:
                            return {'action': 'block', 'message': 'The original Chrome target could not be resumed.'}
                    self.owners[choice.browser_name] = owner
                    choice.platform = platform
                    # A list or an earlier selection in this turn can have reserved
                    # this alias without opening a window. Release only that reservation.
                    for key, item in list(self.profile_choices.items()):
                        if (key != base and item.owner == owner and item.turn_id == turn
                                and item.alias == choice.alias and item.browser_name not in self.owners):
                            self.forget_profiles(session_name=key)
                choice.owner = owner
                choice.parked = False
                choice.turn_id = turn
                if tool_name == TOOL:
                    entries = (config.get('plugins') or {}).get('entries') or {}
                    choice.recover_on_start = bool(
                        (entries.get(NAME) or {}).get('allow_gateway_injection') is True
                        and platform and route and route != session_id and session_id not in self.parents
                        and not get_session_env('HERMES_CRON_SESSION', '')
                    )
                if tool_name == PROFILE_TOOL:
                    result['args']['session'] = base
                    return result
                if not any(session.disconnected for _, session in self._browser_sessions(name)):
                    choice.writer = tool_name
                    self.owners[name] = owner
                    result['args']['session'] = name
                    if alias == 'site-observe' and self.observation_context:
                        self.observation_context(name, choice)
                    return result
                if tool_name == TOOL:
                    if (self.windows and name in self.independent and choice.device == 'local'
                            and args['action'] in ('inspect', 'open', 'new_tab', 'act', 'capabilities', 'catalog')):
                        result['args']['session'] = name
                        return result
                    return {'action': 'block', 'message': 'Independent Chrome lost connection. No action replayed.'}
                choice.switching = True
            else:
                return result
        try:
            self._replace_browser(base, choice, choice.profile)
        except (OSError, ValueError, RuntimeError, KeyError) as error:
            return {'action': 'block', 'message': DISCONNECTED + ' ' + str(error)}
        return {'action': 'block', 'message': DISCONNECTED +
                ' Call browser_exec again to open a new window. Verify the result of any interrupted action.'}

    def choose_profile(self, choice, *, proposed=None):
        rule, _ = self.rules.resolve(self.rule_namespace(choice), choice.owner, choice.alias,
                                     choice.platform, self.parents.get(choice.owner[1]), proposed=proposed)
        if rule['mode'] == 'random':
            available = self.profile_list(choice.device)
            if not available:
                raise ValueError('No Chrome profiles are available.')
            return random.choice(available)
        directory = rule.get('profile') if rule['mode'] == 'fixed' else None
        if choice.device == 'local' and not directory:
            directory = self.get_setting('profile_directory')
        profile = self.profile_at(choice.device, directory)
        if rule.get('identity') is not None and profile.identity != tuple(rule['identity']):
            raise RuntimeError('The profile in this Chrome rule was replaced. Select and save it again.')
        return profile

    def window_control(self, action, name, task_id, session_id, *, session_key='', turn_id='', target=None, account=None,
                       password_manager=None, choice_ref=None, focus=False, wait_for_prompt=False, wait_for_verification=False,
                       verification_secret=None, verification_keychain=None, timer=None, seconds=None):
        from gateway.session_context import get_session_env
        route = session_key or get_session_env('HERMES_SESSION_KEY', '') or session_id
        owner = (task_id, session_id, route)
        with self.lock:
            if self.unloading or not task_id or not session_id:
                raise RuntimeError('Chrome window controls require the calling Hermes conversation.')
            if action == 'list_manual_windows':
                self.require_device('local')
                if not self.windows:
                    raise RuntimeError('Manual window selection needs independent mode.')
                matches = [self.independent[c.browser_name].engine.relay for c in self.profile_choices.values()
                           if c.owner == owner and not c.parked and not c.finished and c.device == 'local'
                           and c.browser_name in self.independent and (c.alias == (name or 'default')
                                                                       or c.browser_name == name)]
                current = matches[0] if len(matches) == 1 else None
                choice = self.profile_choices.get(name)
                if choice and choice.owner != owner:
                    raise ValueError('This Chrome session belongs to another task.')
                tabs = self.windows.inventory(self.data, manual=True, current=current, picker=choice)
                return {'success': True, 'tabs': [dict(window=r['window'], target=r['target']) for r in tabs]}
            if action == 'list_windows':
                # Cross-conversation inventory belongs to independent mode, not the native provider.
                windows = [{**choice.kept_window_info(), 'alias': choice.alias,
                            'state': 'parked' if choice.parked else 'active'}
                           for choice in self.profile_choices.values() if choice.kept_title is not None
                           and not choice.finished and (self.windows is not None or choice.owner[1:] == owner[1:])
                           and any(session.kept_window_exists() for _, session in self._browser_sessions(choice.browser_name))]
                if self.windows and self.default_device() == 'local':
                    current = {w['session']: w for w in windows}
                    live = next((s for s in self.sessions.values() if not s.desktop and s.ready
                                 and not s.closed and not s.disconnected), None)
                    for row in self.windows.inventory(self.data, current=live):
                        current.setdefault(row['session'], {}).update(row)
                    windows = list(current.values())
                return {'success': True, 'status': 'ok', 'windows': windows}
            active = action in ('keep_window', 'auth_prompt', 'minimize_window', 'restore_window', 'window_timer',
                                'disconnect_cdp')
            if active and name is None:
                name = 'default'
            if not isinstance(name, str) or not name:
                raise ValueError('Pass the session of the Chrome window.')
            choice = self.profile_choices.get(self.profile_routes.get(name))
            unclaimed = (choice is not None and choice.owner == owner and choice.attachment
                         and not choice.attachment.get('manual') and name not in self.owners)
            if (action == 'close_window' and choice and choice.attachment
                    and name not in self.owners and not unclaimed):
                raise ValueError('No matching idle Chrome window for this task.')
            if (self.windows and (choice is None or unclaimed) and SESSION_ID.fullmatch(name)
                    and action in ('window_timer', 'close_window', 'disconnect_cdp')):
                self.require_device('local')
                _, saved = self.windows.lookup(name)
                if not saved or (unclaimed and any(saved[k] != choice.attachment[k]
                                                   for k in ('window', 'chrome', 'profile_id'))):
                    raise ValueError('No idle kept window with this ID.')
                if action == 'disconnect_cdp':
                    channel = self.windows.disconnect(name)
                    return self._disconnected(name, channel)
                if action == 'window_timer':
                    deadline = self.windows.change_deadline(name, saved['writer'], timer, seconds, self.data)
                    return {'success': True, 'session': name, 'deadline': deadline}
                profile = self.profile_at('local', saved['profile'])
                session = ChromeSession(self.data, profile.id, profile_identity=profile.identity,
                                        check_device=live_profile(profile, self.data))
                try:
                    session.ledger = self.windows
                    session.reconnect(saved, closing=True)
                    self.windows.claim(session, name, owner, name, expected=saved, manual=saved['manual'])
                    # Do not let ordinary relay teardown send another close or
                    # follow a tab that has moved since the ownership check.
                    session.release_on_close = True
                    session.check_device()
                    close_physical(session.wire, session.main_window, children=saved.get('child_windows'),
                                   only=None if saved['manual'] else frozenset(session.owned_pages))
                    session.release_on_close = False
                finally:
                    closed = session.close()
                if not closed:
                    raise RuntimeError('Chrome window cleanup is not confirmed.')
                if unclaimed:
                    self.forget_profiles(session_name=name)
                return {'success': True, 'session': name, 'state': 'closed'}
            if choice is None and active:
                matches = [item for item in self.profile_choices.values()
                           if item.alias == name and item.owner == owner and item.browser_name in self.owners
                           and (action != 'auth_prompt' or item.turn_id == turn_id)
                           and not (item.parked or item.finished)]
                if len(matches) == 1:
                    choice = matches[0]
                    name = choice.browser_name
            if choice is None or choice.browser_name != name or choice.owner[1:] != owner[1:]:
                hint = 'chrome_profiles list_windows' if self.windows else 'browser_exec'
                raise ValueError(f'No matching Chrome window. Use the session ID returned by {hint}.')
            if active:
                self.require_device(choice.device)
                if choice.owner != owner or choice.parked or choice.finished or choice.switching:
                    raise RuntimeError('Use a live Chrome window from the current task.')
                if action == 'auth_prompt' and choice.turn_id != turn_id:
                    raise RuntimeError('Use a Chrome window from the current turn.')
                sessions = self._browser_sessions(name)
                if len(sessions) != 1:
                    raise RuntimeError('Open the Chrome page before using its window.')
                identifier, session = sessions[0]
                task = self.independent.get(name)
        if action == 'auth_prompt':
            system_action = target is None and (verification_secret is not None or verification_keychain is not None)

            def owns_target(*, after_press=False):
                # Native inspection can outlive tool admission and even a pause.
                # Check the admitted identity, never reselect by name or follow
                # a replacement relay. Metadata errors stay out of the tool reply.
                try:
                    session.check_device()
                except (OSError, RuntimeError, ValueError, KeyError, TypeError):
                    return False
                with self.lock:
                    if (self.sessions.get(identifier) is not session
                            or self.profile_choices.get(self.profile_routes.get(name)) is not choice
                            or self.independent.get(name) is not task
                            or (task is None and identifier in self.independent_names)
                            or (task is not None and (task.phase != 'active' or task.engine.relay is not session))):
                        return False
                    if system_action and not after_press and any(key != name for key in self.owners):
                        raise RuntimeError('Cannot attribute a shared macOS prompt to this Chrome session.')
                    with session.lock:
                        return (not self.unloading and name not in self.finishing and self.owners.get(name) == owner
                                and choice.owner == owner and choice.turn_id == turn_id
                                and not (choice.parked or choice.finished or choice.switching)
                                and choice.device == 'local' and session.desktop is None and session.ready
                                and not session.closed and not session.disconnected
                                and (bool(session.owned) if target is None else target in session.owned))

            passive = (focus is False and account is None and choice_ref is None
                       and verification_secret is None and verification_keychain is None)
            guard = (task.native_focus(observe_target=target if passive else None)
                     if task is not None else nullcontext())
            with guard:
                return auth_prompt(session, target, owns_target, account, password_manager, choice_ref,
                                   focus=focus, wait_for_prompt=wait_for_prompt, wait_for_verification=wait_for_verification,
                                   verification_secret=verification_secret,
                                   verification_keychain=verification_keychain)
        if action == 'disconnect_cdp':
            if not self.windows or not task or not session.window_key:
                raise ValueError('Use an independent Chrome window.')
            with task.writer(read=True):
                channel = self.windows.disconnect(*session.window_key)
                session.detach_only = session.release_on_close = True
            self.finish(session_name=name, interrupted=True)
            return self._disconnected(name, channel)
        if action in ('minimize_window', 'restore_window'):
            tab = target or (task.engine.target if task else None) or session.owned_window()[0]
            with task.writer(read=True) if task else nullcontext():
                state = visibility(session, tab, 'minimized' if action == 'minimize_window' else 'normal')
            return {'success': True, 'session': name, 'state': state, 'target': tab}
        if action == 'window_timer':
            if not self.windows or not session.window_key:
                raise RuntimeError('Open and keep the window before setting a countdown.')
            deadline = self.windows.change_deadline(*session.window_key, timer, seconds, self.data)
            return {'success': True, 'session': name, 'deadline': deadline}
        if action == 'close_window':
            sessions = self._browser_sessions(name)
            if self.windows and len(sessions) == 1 and sessions[0][1].manual_window:
                session = sessions[0][1]
                session.check_device()
                close_physical(session.wire, session.main_window)
                session.ledger.discard(session)
                session.window_key = None
            elif choice.kept_title is None:
                raise ValueError('Only a kept Chrome window can be closed with this action.')
            self.finish(session_name=name, interrupted=True, close_kept=True)
            with self.lock:
                if name in self.owners:
                    raise RuntimeError('Chrome window cleanup is pending. Try close_window again.')
            return {'success': True, 'status': 'ok', 'session': name, 'state': 'closed'}
        implicit = target is None
        if implicit and name in self.independent:
            target = self.independent[name].engine.target
        requested_target = target
        if target is None:
            target, title = session.owned_window()
        else:
            # A macOS verification dialog can block Chrome's page inventory.
            # Keep the specified tab using the existing task ownership below.
            if not isinstance(target, str) or not target or not session.ready:
                raise ValueError('Use an open task tab for keep_window.')
            title = 'Google Chrome'
            if implicit and not session.private_phase and not session.private_residue and not session.dialog_sessions:
                title = next((p.get('title') or title for p in session._inventory()
                              if p.get('targetId') == target), title)
                if getattr(session, 'public_title', (target, title)) != (target, title):
                    title = 'Google Chrome'
        with self.lock, session.lock:
            if (self.unloading or choice.finished or choice.switching or choice.owner != owner
                    or choice.parked or self.owners.get(name) != owner
                    or session.closed or session.disconnected or target not in session.owned
                    or (requested_target is not None and target not in session.owned_pages)):
                raise RuntimeError('The Chrome window changed before it could be kept.')
            session.kept_target = target
            choice.kept_title = title
            choice.requested_target = requested_target
        if self.windows and session.window_key:
            self.windows.checkpoint(session, target=target, keep=True)
        return {'success': True, 'status': 'ok', 'state': 'kept', **choice.kept_window_info()}

    @staticmethod
    def _disconnected(name, channel):
        import time
        until = time.monotonic() + 3
        while channel and Path(channel).is_socket():
            if time.monotonic() >= until:
                raise RuntimeError('Chrome disconnection not confirmed.')
            time.sleep(.05)
        return dict(success=True, session=name, state='disconnected')

    def child_started(self, parent_session_id='', child_session_id='', child_role='', **kwargs):
        if parent_session_id and child_session_id:
            with self.lock:
                self.parents[child_session_id] = {
                    'session_id': parent_session_id, 'role': child_role or '*',
                    'profiles': {(self.rule_namespace(choice), choice.alias): choice.profile
                                 for choice in self.profile_choices.values()
                                 if choice.owner[1] == parent_session_id and choice.profile and not choice.finished}}

    def profiles(self, args, task_id='', session_id='', **kwargs):
        """Manage this caller's profile choice and the plugin's default."""
        base = args.get('session')
        rule_change = None
        try:
            if args.get('action') in WINDOW_ACTIONS + INDEPENDENT_WINDOWS:
                return self.window_control(args['action'], base, task_id, session_id,
                                           timer=args.get('timer'), seconds=args.get('seconds'),
                                           turn_id=kwargs.get('turn_id', args.get('_auth_turn_id', '')),
                                           session_key=kwargs.get('session_key', ''), target=args.get('target'),
                                           account=args.get('account'), password_manager=args.get('password_manager'),
                                           choice_ref=args.get('choice'), focus=args.get('focus', False),
                                           wait_for_prompt=args.get('wait_for_prompt', False),
                                           wait_for_verification=args.get('wait_for_verification', False),
                                           verification_secret=args.get('verification_secret'),
                                           verification_keychain=args.get('verification_keychain'))
            with self.lock:
                choice = self.profile_choices.get(base)
                if self.unloading or choice is None or choice.owner[:2] != (task_id, session_id):
                    raise RuntimeError('Chrome profile control requires the calling agent session.')
                if choice.finished or choice.switching:
                    raise RuntimeError('This browser session is finishing or changing Chrome profile.')
                action = args.get('action', 'list')
                active = self.default_device()
                if action == 'list_devices':
                    return {'success': True, 'devices': ['local', *sorted(self.configured_devices())],
                            'selected_device': active, 'default_device': active}
                if action == 'set_device':
                    requested = args.get('chrome_device')
                    self.validate_device(requested)
                    if requested != active:
                        if self.sessions or self.owners or self.finishing:
                            raise RuntimeError('Finish or close the active plugin browser sessions before switching devices.')
                        if self.set_setting is None:
                            raise RuntimeError('The plugin configuration writer is unavailable.')
                        self.set_setting('default_device', requested)
                        self.forget_profiles()
                    return {'success': True, 'selected_device': requested}
                device = args.get('chrome_device') or choice.device
                self.require_device(device)
                self.require_device(choice.device)
                namespace = self.rule_namespace(choice)
                if action == 'attach_window' and self.windows:
                    self.require_device('local')
                    task = self.independent.get(choice.browser_name)
                    if task is not None and self.owners.get(choice.browser_name) == choice.owner:
                        if (choice.parked or choice.device != 'local' or device != choice.device
                                or args.get('profile', choice.profile.id) != choice.profile.id):
                            raise RuntimeError('The tab must be in the current task profile.')
                        with task.writer():
                            self.windows.borrow_tab(task.engine.relay, args.get('target'))
                            task._tabs.add(args['target'])
                        return {'success': True, 'session': choice.browser_name, 'target': args['target'],
                                'next_action': 'inspect'}
                    if choice.browser_name in self.owners or choice.attachment:
                        raise RuntimeError('Use a fresh task for the requested manual window.')
                    matches = [r for r in self.windows.inventory(self.data, manual=True, picker=choice)
                               if r['target'] == args.get('target')]
                    if len(matches) != 1:
                        raise ValueError('Specify the requested tab from list_manual_windows.')
                    choice.profile = self.profile_at(device, args['profile']) if args.get('profile') else self.choose_profile(choice)
                    choice.attachment = dict(matches[0], manual=True)
                    choice.browser_name = base
                    return {'success': True, 'session': base, 'next_action': 'inspect'}
                if action == 'list':
                    profiles = self.profile_list(device)
                    rule, source = self.rules.resolve(namespace, choice.owner, choice.alias,
                                                      choice.platform, self.parents.get(session_id))
                    default = self.rules.read(namespace, 'default', '*') or {'mode': 'default'}
                    default_profile = default.get('profile') if default['mode'] == 'fixed' else None
                    if default['mode'] == 'default':
                        default_profile = (profile_directory(self.get_setting('profile_directory')) if device == 'local'
                                           else self.profile_at(device, None).id)
                    return {'success': True, 'session': base,
                            'device': device,
                            'default_profile': default_profile, 'default_rule': default,
                            'selected_profile': choice.profile.id if choice.profile and device == choice.device else None,
                            'rule': rule, 'rule_source': source,
                            'profiles': [{'id': item.id, 'name': item.name} for item in profiles]}
                if action in {'set_rule', 'clear_rule'}:
                    scope = args.get('scope', 'session')
                    if not isinstance(scope, str):
                        raise ValueError('Choose a profile rule scope.')
                    parent = self.parents.get(session_id)
                    targets = {'session': session_id, 'agent': task_id, 'platform': choice.platform,
                               'subagent': parent['role'] if parent else '*', 'default': '*'}
                    target = args.get('target') or targets.get(scope)
                    rule = None
                    if action == 'set_rule':
                        rule = {'mode': args.get('mode', 'fixed')}
                        if rule['mode'] == 'fixed':
                            if not args.get('profile'):
                                raise ValueError('A fixed profile rule needs a Chrome directory ID.')
                            selected = self.profile_at(device, args.get('profile'))
                            rule.update(profile=selected.id, identity=list(selected.identity))
                    rule_change = self.rules.prepare_change(namespace, scope, target,
                                                            choice.alias if scope == 'session' else '', rule)
                    if scope == 'default' or target != targets.get(scope):
                        return {'success': True, 'rule': self.rules.apply(rule_change),
                                'applied_to_current_session': False}
                    profile = self.choose_profile(choice, proposed=rule_change)
                    if choice.kept_title is not None:
                        return {'success': True, 'rule': self.rules.apply(rule_change),
                                'applied_to_current_session': False,
                                'pending_source_profile': choice.profile.id}
                elif action in {'select', 'set_default'}:
                    if not args.get('profile'):
                        raise ValueError('Choose a profile directory ID from chrome_profiles.')
                    profile = self.profile_at(device, args['profile'])
                else:
                    raise ValueError('Choose list, select, set_default, set_rule or clear_rule.')
                if action == 'set_default':
                    if device != 'local':
                        self.rules.change(namespace, 'default', '*', '',
                                          {'mode': 'fixed', 'profile': profile.id, 'identity': list(profile.identity)})
                        return {'success': True, 'default_profile': profile.id, 'device': device}
                    if self.set_setting is None:
                        raise RuntimeError('The plugin configuration writer is unavailable.')
                    self.set_setting('profile_directory', profile.id)
                    if self.rules.read('', 'default', '*') is not None:
                        self.rules.change('', 'default', '*', '', None)
                    return {'success': True, 'default_profile': profile.id}
                if (choice.profile and choice.profile.id == profile.id
                        and choice.profile.identity == profile.identity):
                    if rule_change is not None:
                        self.rules.apply(rule_change)
                    choice.profile = profile
                    return {'success': True, 'session': choice.browser_name or base, 'selected_profile': profile.id}
                if choice.kept_title is not None:
                    raise RuntimeError('Close the kept Chrome window before switching its profile.')
                choice.switching = True
            self._replace_browser(base, choice, profile, rule_change=rule_change)
            return {'success': True, 'session': choice.browser_name or base, 'selected_profile': profile.id}
        except (OSError, ValueError, RuntimeError, KeyError) as error:
            return {'success': False, 'error': str(error)}

    def _replace_browser(self, base, choice, profile, *, rule_change=None):
        """Retire the old native name outside the provider's lock before handing out a new one."""
        previous = choice.browser_name
        try:
            if previous:
                self.finish(session_name=previous, interrupted=True, keep_profile=True)
            with self.lock:
                if self.unloading or choice.finished or self.profile_choices.get(base) is not choice:
                    raise RuntimeError('The calling browser session has finished.')
                if previous in self.owners:
                    raise RuntimeError('Previous browser cleanup is pending. Retry after it completes.')
                if previous is not None:
                    # The native cache may still have the retired name if saving fails.
                    choice.browser_name = base + '-' + uuid.uuid4().hex[:12]
                    self.profile_routes[choice.browser_name] = base
                profile = self.verify_at(choice.device, profile)
                if rule_change is not None:
                    self.rules.apply(rule_change)
                choice.profile = profile
                if previous is None:
                    choice.browser_name = base
                    self.profile_routes[base] = base
        finally:
            with self.lock:
                choice.switching = False
            if choice.finished:
                self.forget_profiles(session_name=base)

    def forget_profiles(self, task_id=None, session_id=None, session_name=None):
        with self.lock:
            forgotten = {base for base, choice in self.profile_choices.items()
                         if (task_id is None or choice.owner[0] == task_id)
                         and (session_id is None or choice.owner[1] == session_id)
                         and (session_name is None or session_name in {base, choice.browser_name})
                         and choice.browser_name not in self.owners}
            for base in forgotten:
                choice = self.profile_choices.pop(base)
                if choice.manual_wire:
                    choice.manual_wire[1].close()
            self.profile_routes = {name: base for name, base in self.profile_routes.items() if base not in forgotten}

    def finish(self, task_id=None, session_id=None, completed=False, failed=False, interrupted=False,
               session_name=None, keep_profile=False, expected_turn=None, **kwargs):
        with self.lock:
            if not (completed or failed or interrupted) or (self.waiting.get(session_id) and not interrupted):
                return
            if expected_turn is not None:
                choice = self.profile_choices.get(session_name)
                if choice is None or choice.turn_id != expected_turn:
                    return
                session_name = choice.browser_name or session_name
            if not keep_profile:
                for base, choice in self.profile_choices.items():
                    if ((task_id is None or choice.owner[0] == task_id)
                            and (session_id is None or choice.owner[1] == session_id)
                            and (session_name is None or session_name in {base, choice.browser_name})):
                        if (self.windows and (interrupted or failed) and not kwargs.get('close_kept')
                                and choice.kept_title is not None
                                and (task := self.independent.get(choice.browser_name)) is not None):
                            relay = task.engine.relay
                            if (relay.window_key and not relay.manual_window and not relay.interrupted_on_close
                                    and not relay.private_phase and not relay.private_residue and not task.pending):
                                relay.detach_only = relay.release_on_close = True
                        choice.finished = True
                        if choice.draft_directory and choice.draft_directory.is_dir():
                            try:
                                for ticket in choice.draft_directory.glob('*.draft'):
                                    ticket.unlink(missing_ok=True)
                                choice.draft_directory.rmdir()
                            except OSError:
                                logging.warning('Could not clean up temporary model tickets.')
            names = [name for name, owner in self.owners.items()
                     if (task_id is None or owner[0] == task_id) and (session_id is None or owner[1] == session_id)
                     and (session_name is None or name == session_name)]
        if not names:
            if not keep_profile:
                self.forget_profiles(task_id, session_id, session_name)
            return
        for name in names:
            with self.lock:
                owner = self.owners.get(name)
                if owner is None or name in self.finishing:
                    continue
                self.finishing.add(name)
                identifiers = [identifier for identifier, _ in self._browser_sessions(name)]
            try:
                # Release this provider's resources. Hermes owns its driver and session cache.
                closed = [self.close_session(identifier) for identifier in identifiers]
                with self.lock:
                    if all(closed) and self.owners.get(name) == owner:
                        self.owners.pop(name, None)
            except Exception:
                logging.getLogger(__name__).warning('Original Chrome agent cleanup is not confirmed.')
            finally:
                with self.lock:
                    self.finishing.discard(name)
        if not keep_profile:
            self.forget_profiles(task_id, session_id, session_name)

    def compacted(self, session_id='', old_session_id='', kind='', **kwargs):
        """Only a committed rotation, never a fork or the existence of a parent, proves continuity."""
        old, new = old_session_id, session_id
        if (kind not in ('summarize', 'provider_native') or old == new
                or not all(isinstance(s, str) and s.strip() for s in (old, new))):
            return
        with self.lock:
            if (self.unloading or old in self.parents or new in self.parents
                    or self.waiting.get(old) or self.waiting.get(new)
                    or any(c.owner[1] == new for c in self.profile_choices.values())):
                return
            if self.windows:
                from gateway.session_context import get_session_env

                # Main's post_compaction supplies IDs, not the stable gateway route.
                route = kwargs.get('session_key')
                if not route and get_session_env('HERMES_SESSION_ID', '') in (old, new):
                    route = get_session_env('HERMES_SESSION_KEY', '')
                self.windows.rotate(old, new, old if not route or route == new else route)
            for choice in self.profile_choices.values():
                task_id, conversation, route = choice.owner
                name = choice.browser_name
                if (conversation != old or not route or not choice.parked or choice.kept_title is None
                        or choice.finished or choice.switching or choice.writer != TOOL
                        or name in self.finishing or self.owners.get(name) != choice.owner):
                    continue
                task = self.independent.get(name)
                if (task is not None and task.identity.task == name
                        and task.identity.device == choice.device and choice.profile is not None
                        and task.identity.profile == choice.profile.id and task.rotate_parked(old, new)):
                    # Stable gateway routes remain bound. A local ID used as its own route rotates too.
                    choice.owner = self.owners[name] = (task_id, new, new if route == old else route)

    def reset(self, old_session_id='', new_session_id='', **kwargs):
        # session_id may refer to the newly opened chat. Never infer which session was replaced.
        if isinstance(old_session_id, str) and old_session_id and old_session_id != new_session_id:
            self.finalize(old_session_id)

    def deleted(self, session_id='', deleted_ids=None, **kwargs):
        ids = deleted_ids if isinstance(deleted_ids, (list, tuple)) else ()
        for identifier in {s for s in (session_id, *ids) if isinstance(s, str) and s}:
            self.finalize(identifier)

    def finalize(self, session_id=None, **kwargs):
        if session_id:
            self.finish(session_id=session_id, completed=True, interrupted=True)
            with self.lock:
                self.parents.pop(session_id, None)

    def ended(self, session_id=None, task_id=None, turn_id=None, completed=False,
              failed=False, interrupted=False, turn_exit_reason=None, **kwargs):
        if not session_id:
            return
        shutdown = interrupted and turn_exit_reason in (
            'interrupted_by_system(gateway_shutdown)', 'interrupted_during_api_call(gateway_shutdown)')
        park = completed and not (failed or interrupted or turn_exit_reason == 'guardrail_halt')
        # The host's iteration budget is not a Stop or a request to cancel
        # an already confirmed keep/countdown on an independent window.
        limited = (not interrupted and not failed and isinstance(turn_exit_reason, str)
                   and turn_exit_reason.startswith('max_iterations_reached('))
        with self.lock:
            turns = []
            for base, choice in self.profile_choices.items():
                if (choice.owner[1] != session_id or (task_id is not None and choice.owner[0] != task_id)
                        or (turn_id is not None and choice.turn_id != turn_id) or choice.parked):
                    continue
                if shutdown and self.windows and not choice.finished:
                    # Hermes ends the interrupted turn before it unloads the provider.
                    task = self.independent.get(choice.browser_name)
                    if task and task.phase in ('active', 'observing', 'unconfirmed') and not task.pending:
                        relay = task.engine.relay
                        if (relay.window_key and not relay.closed and not relay.manual_window
                                and not relay.private_residue and not task._private_binding
                                and (not relay.private_phase or task.phase == 'observing')):
                            relay.detach_only = relay.interrupted_on_close = True
                            relay.release_on_close = False
                if (choice.kept_title is not None and not choice.finished
                        and (park or (limited and self.windows and choice.browser_name in self.independent))):
                    task = self.independent.get(choice.browser_name)
                    if task is None or task.hold('parked', target=choice.requested_target):
                        choice.parked = True
                        if self.windows and task and task.engine.relay.window_key and task.can_detach():
                            relay = task.engine.relay
                            relay.detach_only = True
                            relay.release_on_close = True
                            turns.append((base, choice.turn_id))
                    else:
                        if self.windows and task.release_public_keep():
                            relay = task.engine.relay
                            relay.detach_only = relay.release_on_close = True
                        turns.append((base, choice.turn_id))
                else:
                    turns.append((base, choice.turn_id))
        for base, expected in turns:
            self.finish(session_name=base, expected_turn=expected, completed=True, failed=failed, interrupted=interrupted)

    def stopped(self, session_key='', **kwargs):
        """Match Hermes's Stop route to the browser names admitted in that context."""
        if not session_key:
            return
        if hasattr(self, 'cancel_exchange'):
            self.cancel_exchange(session_key)
        with self.lock:
            names = [name for name, owner in self.owners.items() if owner[-1] == session_key
                     and not ((choice := self._kept_choice(name)) and choice.parked)]
        for name in names:
            self.finish(session_name=name, interrupted=True)
        with self.lock:
            unused = [base for base, choice in self.profile_choices.items()
                      if choice.owner[-1] == session_key and choice.browser_name not in self.owners]
        for base in unused:
            self.forget_profiles(session_name=base)

    def start_recovery(self, ctx):
        """Gateway registration can precede the host accepting plugin turns."""
        if not hasattr(ctx, 'process_role') or ctx.process_role() != 'gateway':
            return
        stopped = threading.Event()
        ctx.on_unload(stopped.set)

        def schedule(session, route):
            if stopped.is_set() or self.unloading or (self.independent_selected and not self.independent_selected()):
                return False
            record = ctx.sessions.get(session)
            if not record or record.get('ended_at') or record.get('parent_session_id'):
                return None
            return ctx.inject_message(
                'Resume only the interrupted Original Chrome work identified in the current recovery context. '
                'Inspect the original tab and verify the last outcome first. Do not repeat the request or any '
                'uncertain action. If there is no matching checkpoint, do nothing.',
                role='Original Chrome recovery', session_key=route)

        def wake():
            try:
                for _ in range(60):
                    if self.independent_selected and not self.independent_selected():
                        return
                    if stopped.is_set() or not self.windows.request_recovery(schedule) or stopped.wait(1):
                        return
            except Exception:
                logging.getLogger(__name__).warning('Chrome recovery scheduling was not confirmed.')

        threading.Thread(target=wake, name='original-chrome-recovery', daemon=True).start()

    def recovery_context(self, session_id='', parent_session_id='', **kwargs):
        """Provide only the matching interrupted task's checkpoint."""
        if (self.unloading or not self.windows or not session_id or parent_session_id
                or (self.independent_selected and not self.independent_selected())):
            return
        from gateway.session_context import get_session_env

        if get_session_env('HERMES_CRON_SESSION', '') or get_session_env('HERMES_SESSION_ID', '') != session_id:
            return
        route = get_session_env('HERMES_SESSION_KEY', '') or session_id
        rows = self.windows.interrupted(session_id, route)
        hints = []
        for name, progress, pending in rows:
            if SESSION_ID.fullmatch(name) and progress in ('open', 'inspect', 'new_tab', 'act', 'capabilities',
                                                           'catalog', 'recovered'):
                hints.append(f"{name}: {progress}" + ('; last action not confirmed' if pending else ''))
        if hints:
            return {'context': 'Interrupted Original Chrome task in this conversation: ' + '; '.join(hints)
                    + '. When resuming this work use original_chrome action=inspect with its session ID first. '
                      'Verify the site, account and prior result. Continue only remaining steps; never replay an '
                      'uncertain operation or restart a stopped, completed or cancelled task.'}

    def human_wait(self, session_id=None, request_id='pending', **kwargs):
        with self.lock:
            self.waiting.setdefault(session_id, set()).add(request_id)
            for task in self.independent.values():
                if task.identity.conversation == session_id:
                    task.hold('waiting')

    def human_resume(self, session_id=None, request_id='pending', **kwargs):
        with self.lock:
            self.waiting.get(session_id, set()).discard(request_id)
            if self.waiting.get(session_id):
                return
            waiting = [task for task in self.independent.values()
                       if task.identity.conversation == session_id and task.phase == 'waiting']
        for task in waiting:
            self.resume_waiter(task)

    def resume_waiter(self, task):
        # No provider lock during the readiness probe. A second host wait is authoritative.
        session_id = task.identity.conversation

        def current():
            return (not self.unloading and self.independent.get(task.identity.task) is task
                    and not self.waiting.get(session_id))

        try:
            return current() and task.resume(session_id, 'waiting', still_current=current)
        except (OSError, RuntimeError, ValueError):
            return False  # No focus, navigation or replacement if the check fails.


def private_session_name(alias, task_id, session_id='', turn_id='', provider_id=''):
    if not task_id:
        raise ValueError('A Hermes task identity is required for a private browser session.')
    alias = alias or 'default'
    if not isinstance(alias, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', alias):
        raise ValueError('Invalid browser session name.')
    identity = f'{provider_id}\0{session_id}\0{task_id}\0{turn_id}'
    prefix = 'hc-' + hashlib.sha256(identity.encode()).hexdigest()[:20] + '-'
    return alias if alias.startswith(prefix) else prefix + hashlib.sha256(alias.encode()).hexdigest()[:20]


def prepare_call(tool_name, args, task_id, *, session_id='', turn_id='', provider_id='', config=None, **kwargs):
    """Route native browser calls by changing only the session name."""
    if config is None:
        from hermes_cli.config import load_config_readonly
        config = load_config_readonly()
    browser = config.get('browser', {})
    if tool_name != 'browser_exec' or (browser.get('cloud_provider') or '').strip().lower() != NAME:
        return None
    if not task_id:
        return {'action': 'block', 'message': 'A Hermes task identity is required for a private browser session.'}
    if (args.get('local') or browser.get('use_real_profile') or browser.get('cdp_url')
            or any(os.environ.get(key) for key in ('BROWSER_CDP_URL', 'BU_CDP_WS', 'BU_CDP_URL'))):
        return {'action': 'block', 'message': 'Original Chrome is selected, but a different browser/profile override is active.'}
    if browser.get('auto_local_for_private_urls', True):
        return {'action': 'block', 'message': 'Set browser.auto_local_for_private_urls=false for the Original Chrome provider.'}
    # Replacements and reloaded providers must stay separate from retired driver sessions.
    try:
        name = private_session_name(args.get('session'), task_id, session_id, turn_id, provider_id)
    except ValueError as error:
        return {'action': 'block', 'message': str(error)}
    return {'action': 'modify', 'args': {'session': name}}


def approve_browser_step(tool_name, args, *, workspace=None, **kwargs):
    if tool_name != TOOL or not isinstance(args, dict):
        return
    catalog = args.get('catalog')
    if not isinstance(catalog, dict):
        return
    operation = catalog.get('operation')
    if operation in ('install_site', 'restore_site', 'set_automation_profiles'):
        if __package__:
            from .site_runner import retires_automation
        else:
            from site_runner import retires_automation
        try:
            if not retires_automation(workspace, catalog):
                return
        except (OSError, KeyError, TypeError, ValueError, RuntimeError, AttributeError):
            # Unreadable plans are not evidence that a replacement is harmless.
            pass
        message = 'Original Chrome: this change may pause or retire scheduled work. '
    elif operation in ('disable', 'forget', 'disable_site', 'remove_site'):
        message = 'Original Chrome: '
    else:
        return
    message += json.dumps(catalog, ensure_ascii=False)
    return dict(action='approve', message=message,
                rule_key='original_chrome:' + hashlib.sha256(message.encode()).hexdigest())


def register(ctx):
    provider = ChromeProvider(ctx.get_config, set_setting=ctx.set_config,
                              cleanup_directory=lambda: ctx.state.data_dir / 'windows-cleanup')

    def observation_context(session, choice):
        # Cron identity lives in the host, outside the browser_exec interpreter.
        import sqlite3
        if __package__:
            from .site_observer import _key, record_run
        else:
            from site_observer import _key, record_run
        execution = ctx.current_cron_execution()
        if execution is not None:
            try:
                record_run(ctx.state.data_dir, execution, session, choice.device, choice.profile.id)
                choice.draft_directory = ctx.state.data_dir / 'site-drafts' / _key(session)
            except (OSError, sqlite3.Error):
                logging.warning('Site observation context unavailable for this browser session.')

    # The no_agent process loads its own provider. Keep model access on that host.
    if hasattr(ctx, 'register_auxiliary_task'):
        task = 'original_chrome_automation'
        ctx.register_auxiliary_task(task, display_name='Chrome site automation',
                                    description='Optional model steps in installed site extensions.')

        def complete_site(messages):
            return ctx.llm.complete(messages=messages, task=task).text

        provider.complete_site = complete_site

    provider.observation_context = observation_context
    ctx.register_browser_provider(provider)
    root = Path(__file__).parent
    mode = provider.execution_mode()
    if mode == 'independent':
        provider.windows = Windows(ctx.state.data_dir / 'chrome-windows')
    if hasattr(ctx, 'register_skill'):
        if mode == 'independent':
            # Main may defer every browser tool. Its skill gates see only the direct names.
            ctx.register_skill('chrome-profiles', root / 'skills' / 'independent' / 'chrome-profiles.md',
                               description='Original Chrome setup, Telegram Mini Apps, profiles and browsing with original_chrome.',
                               frontmatter={'platforms': ['macos']})
        else:
            ctx.register_skill('chrome-profiles', root / 'skills' / 'chrome-profiles' / 'SKILL.md',
                               description='browser_exec catalog. sign-in/sign-up 2FA passkeys',
                               frontmatter={'platforms': ['macos'],
                                            'metadata': {'hermes': {'requires_tools': ['browser_exec']}}})

    def profile_control(args, **context):
        return json.dumps(provider.profiles(args, **context), ensure_ascii=False)

    def model_control(args, **context):
        if __package__:
            from .site_model import complete_ticket
        else:
            from site_model import complete_ticket
        return json.dumps(complete_ticket(ctx, args.get('ticket')))

    ctx.register_tool(name='site_model', toolset='browser', handler=model_control,
                      check_fn=provider.is_available, schema={
        'name': 'site_model',
        'description': 'Run one scheduled extension model step using only its one-use ticket. '
                       'Return a reference without exposing text or controlling Chrome.',
        'parameters': {'type': 'object', 'properties': {'ticket': {'type': 'string'}},
                       'required': ['ticket'], 'additionalProperties': False},
    })

    profile_schema = {
        'name': PROFILE_TOOL,
        'description': 'Select one Chrome device for Original Chrome, and choose profiles within that device. '
                       'list_devices shows the active device. Use set_device only when the user requests a switch. '
                       'Every agent uses the selected device. A device failure is reported without switching. '
                       'list refreshes directory IDs and display names from Chrome, reflecting profile additions, '
                       'removals and renames. Agents can share a profile or choose different profiles with separate '
                       'windows. select stores a choice for your session. Switching to a different profile closes '
                       'that session\'s current windows and tabs. The next browser_exec using the same session alias '
                       'opens the chosen profile directly. A session uses the saved default on its first '
                       'browser_exec, with explicit selections taking precedence. '
                       'set_rule persists fixed/default/random policy for a session, agent, subagent '
                       'role, platform or default. Rules resolve in that order, followed by parent '
                       'inheritance and the device default. Random is chosen once for an active session. '
                       'clear_rule restores inherited policy. Defaults affect new sessions. '
                       'Use keep_window only when the user asks to leave the window open. Otherwise allow normal '
                       'cleanup even for unfinished forms. list_windows returns retained session IDs for this '
                       'conversation. Resume with the same explicit name or the listed ID '
                       'in browser_exec. Pass the ID to close_window to close. '
                       'Follow the visible sign-in, sign-up or sign-out steps and verify the requested result. '
                       'Use browser_exec for ordinary fields in the requested form. Check browser_vault capabilities. '
                       'For a private DM handle supplied by Hermes in this turn, use it directly with browser_vault '
                       'on the stated origin after filling the identifier. Use the requested action without listing '
                       'or saving the login. Use that handle for enter_code only for the matching challenge. '
                       'Use fill for sign-in, fill_registration for sign-up when available. A login fill can target '
                       'a neighboring form. For a user-supplied site password pass password and the exact origin '
                       'only if supported. For saved logins match the handle from list. Honor the requested manager '
                       'and check the new password and confirmation after autofill. '
                       'Save only on request. For independent tasks use private_input for requested codes. '
                       'Only for native tasks with host code prompts, use enter_code without a handle for '
                       'email or SMS codes. A Telegram code reply travels via chat. Do not request codes as '
                       'ordinary messages or switch writers if the prompt is unavailable. '
                       'For native TOTP use enter_code with the matching handle. Use browser_exec for page controls, '
                       'including any site verification or challenge the page shows. Solve it yourself in the task '
                       'tab and continue the task. Never hand a challenge to the user. '
                       'auth_prompt checks native sign-in UI in the same local Mac Chrome session. '
                       'Pass the tab’s current_tab() targetId in target for account choices. '
                       'Omit account and choice to see the current options in display order. '
                       'For a saved password from the picker, fill an empty identifier-only step with '
                       'fill_input if the exact email or username is known. At an empty password field, '
                       'inspect the current picker. For a passkey or a requested row, use that choice. '
                       'For a missing picker, inspect with focus=true. If still missing, click the empty '
                       'login field using browser_exec and inspect again before typing. '
                       'If selecting a password row on the email step leaves the empty password field '
                       'at no_prompt after focus and click, use the site’s edit option if available to '
                       're-enter the same exact identifier once with fill_input, only if known and before '
                       'password submission. '
                       'Choose according to the user request and prompt. Pass the returned choice or exact account. '
                       'For a passkey confirmation after selection, match account_ref from choice_pressed '
                       'and press the confirmation’s own choice. '
                       'A separate chrome_prompt can belong to another window. Follow the tab result while usable. '
                       'With just action and session, auth_prompt checks macOS verification without contacting Chrome. '
                       'If a prompt may open late, inspect with wait_for_prompt=true for up to five seconds. '
                       'For kind=device_verification continue in the same turn and session. For scope=tab keep '
                       'the original target and requested password_manager. For scope=chrome omit both. '
                       'On user_action_required, resolve the macOS dialog yourself in the same turn: use the stored '
                       'Keychain service name when available, or the Mac password the user entered through the '
                       'Kredensial Mini App when no stored secret exists. Never end the turn asking the user to '
                       'handle the macOS dialog. '
                       'SecurityAgent request=password_autofill indicates password filling. Match it to this login task. '
                       'For request=password_display resolve the dialog with that Mac password too. '
                       'Never act on a shared chrome_prompt. '
                       'For matching login verification, use verification_keychain (stored service) or '
                       'verification_secret (Mini App password) once before waiting. '
                       'Omit account, choice, focus and wait_for_verification for that action. '
                       'If the tab was empty, the call can report a late sheet for up to five seconds without '
                       'acting on it. Never repeat a secret in a reply. '
                       'After verification_pending or verification_submitted check the original page first. '
                       'Never repeat the press. Verify the expected account after redirects. '
                       'Use wait_for_verification=true only while verification is in progress and no other step '
                       'is available. If a wait expires, recheck the original page while still owned without replaying actions. '
                       'Reassess after each wait and continue on the original tab. If no Mac password is stored '
                       'at all, request it through the Kredensial Mini App and then complete the dialog yourself. '
                       'If window retention was requested, pass the original target to keep_window. '
                       'keep_window and list_windows return that target. On resume in browser_exec, '
                       'find it in list_tabs() and use switch_tab(target) before reading the page.',
        'parameters': {'type': 'object', 'properties': {
            'action': {'type': 'string', 'enum': ['list', 'list_devices', 'set_device', 'select', 'set_default', 'set_rule', 'clear_rule', *WINDOW_ACTIONS], 'default': 'list',
                       'description': 'list returns current profiles. select chooses or switches your named '
                                      'session. set_default persists the default for new, unselected sessions. '
                                      'Use select to switch an existing session.'},
            'profile': {'type': 'string',
                        'description': 'For select and set_default, pass a profile\'s id field from list, '
                                       'such as Default or Profile 2.'},
            'chrome_device': {'type': 'string',
                              'description': 'For set_device, choose local or a configured Windows ID from list_devices.'},
            'mode': {'type': 'string', 'enum': ['fixed', 'default', 'random'],
                     'description': 'For set_rule. fixed needs profile. default uses profile_directory. random chooses from fresh inventory.'},
            'scope': {'type': 'string', 'enum': ['session', 'agent', 'subagent', 'platform', 'default'],
                      'default': 'session', 'description': 'Policy scope. session persists for this conversation and alias. agent targets the current task. subagent targets a role or *. platform targets a channel. default applies on the selected device.'},
            'target': {'type': 'string', 'description': 'Chrome targetId for auth_prompt or an optional tab to resume for keep_window. For rules, the optional scope target.'},
            'account': {'type': 'string', 'description': 'For auth_prompt only. Exact username or email if known. Never pass a password or code.'},
            'choice': {'type': 'string', 'description': 'For auth_prompt only. Copy the choice from the selected row of the current prompt.'},
            'focus': {'type': 'boolean', 'description': 'For auth_prompt inspection only. Bring the owned login tab to the foreground for a native picker.'},
            'wait_for_prompt': {'type': 'boolean',
                                'description': 'For auth_prompt inspection only. Wait up to five seconds for a prompt to appear. '
                                               'Omit focus, account, choice, credentials and wait_for_verification.'},
            'wait_for_verification': {'type': 'boolean',
                                      'description': 'For auth_prompt inspection during verification. Omit focus, account, choice and credentials. '
                                                     'Poll a visible device prompt for up to 10 seconds and return the latest status.'},
            'verification_secret': {'type': 'string',
                                    'description': 'For auth_prompt only. Mac login secret supplied by the user for this task. Omit with verification_keychain.'},
            'verification_keychain': {'type': 'string',
                                      'description': 'For auth_prompt only. Keychain service containing the user’s Mac login secret. Uses the current macOS account.'},
            'password_manager': {'type': 'string',
                                 'description': 'For auth_prompt only. If requested, match apple_passwords, '
                                                'google_password_manager or the displayed source name on each step. '
                                                'Otherwise omit.'},
            'session': {'type': 'string',
                        'description': 'Your session alias, defaulting to default. Use the same alias in '
                                       'chrome_profiles and browser_exec. Each agent selects its own session '
                                       'and may reuse an alias used by other agents.'},
        }},
    }
    if mode == 'independent':
        profile_schema['description'] = (
            'Select one Chrome device for Original Chrome, and choose profiles within that device. '
            'Use list_devices and list to inspect; change the device, default, selection or rules '
            'only on request. Switching a profile closes its active session. Never switch on failure. '
            'Use original_chrome for independent site actions, including private_input for an empty '
            'field on HTTPS. Never send secret values in tool arguments. Keep the same session alias. '
            'Keep a window on request or when awaiting a user step with keep_window; no implicit timer. '
            'Use window_timer after keep_window to set, extend or cancel a countdown on just that window. '
            'Use disconnect_cdp only on explicit request to disconnect without closing the window. '
            'Use minimize_window or restore_window as needed. Ordinary windows close at task end. '
            'For a requested continuation across chats, list_windows then original_chrome inspect '
            'with the parked session ID. close_window closes that retained session on request. '
            'If the saved tab closed (target null), inspect only the requested surviving ID from targets. '
            'Ask which tab if ambiguous. '
            'Only on explicit request to work in a personal window: list_manual_windows, then attach_window '
            'with the chosen target and profile, then inspect. Ask if ambiguous. Detach by default. '
            'For a personal tab in your current task window, use the same session for this sequence '
            'and inspect that exact target. That tab remains personal.'
        )
        fields = profile_schema['parameters']['properties']
        fields['action']['enum'].extend([*INDEPENDENT_WINDOWS, 'attach_window'])
        fields['timer'] = {'type': 'string', 'enum': ['set', 'extend', 'cancel']}
        fields['seconds'] = {'type': 'number', 'description': 'Positive duration for set or extend, from now or existing deadline respectively.'}
        fields['session']['description'] = SESSION_HELP
    ctx.register_tool(name=PROFILE_TOOL, toolset='browser', handler=profile_control,
                      check_fn=provider.is_available, schema=profile_schema)
    register_independent(ctx, provider, mode=mode)
    ctx.register_hook('pre_tool_call', provider.prepare_call)
    if mode == 'independent':
        from functools import partial
        ctx.register_hook('pre_tool_call', partial(approve_browser_step, workspace=ctx.state.data_dir))
        ctx.register_hook('pre_llm_call', provider.recovery_context)
    ctx.register_hook('agent_loop_stopped', provider.stopped)
    ctx.register_hook('on_session_finalize', provider.finalize)
    ctx.register_hook('on_session_end', provider.ended)
    if mode == 'independent':
        ctx.register_hook('post_compaction', provider.compacted)
        ctx.register_hook('on_session_delete', provider.deleted)
        ctx.register_hook('on_session_reset', provider.reset)
    ctx.register_hook('subagent_start', provider.child_started)
    ctx.register_hook('on_human_input_request', provider.human_wait)
    ctx.register_hook('on_human_input_resolved', provider.human_resume)
    ctx.on_unload(provider.unload)
    if mode == 'independent':
        provider.start_recovery(ctx)
