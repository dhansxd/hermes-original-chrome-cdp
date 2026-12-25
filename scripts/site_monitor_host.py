"""Hermes 1.0.2 standalone cron process. No imports from this script in the provider."""
import json
import os
import signal
import uuid
from contextlib import ExitStack, contextmanager

from package_lifecycle import PLUGIN_ID


@contextmanager
def open_task(attempt):
    """Use the host dispatcher and lifecycle hooks, unavailable via ctx.dispatch_tool."""
    from hermes_agent.compat import install
    install()
    from agent.browser_registry import get_provider
    from gateway.session_context import clear_session_vars, set_session_vars
    from hermes_cli.config import load_config_readonly
    from hermes_cli.plugins import get_plugin_manager, invoke_hook
    from model_tools import handle_function_call
    from tools.registry import discover_builtin_tools

    if load_config_readonly().get('browser', {}).get('cloud_provider') != PLUGIN_ID:
        raise RuntimeError('Original Chrome is not the selected browser provider')
    discover_builtin_tools()
    get_plugin_manager().discover_and_load()
    provider = get_provider(PLUGIN_ID)
    home = os.environ['HERMES_HOME']
    context = dict(task_id=attempt, session_id=attempt, turn_id=attempt)

    def complete(messages):
        # Cron does not pass the parent's model credentials to its script.
        # Bind the launcher's own Hermes profile only for the host model call.
        from agent.runtime_scope import bind_profile_scope
        with bind_profile_scope(home):
            return provider.complete_site(messages)

    def call(name, **args):
        result = handle_function_call(name, dict(session='site-monitor', **args),
                                      tool_call_id=uuid.uuid4().hex, **context)
        if isinstance(result, str):
            result = json.loads(result)
        if not result.get('success'):
            raise RuntimeError(f'{name} failed during scheduled observation')
        return result

    def stop(signum, frame):
        raise KeyboardInterrupt

    with ExitStack() as cleanup:
        previous = signal.signal(signal.SIGTERM, stop)
        cleanup.callback(signal.signal, signal.SIGTERM, previous)
        session = set_session_vars(platform='cli', session_key=attempt, session_id=attempt)
        cleanup.callback(clear_session_vars, session)
        completed = interrupted = False
        try:
            yield call, provider, cleanup, complete
            completed = True
        except KeyboardInterrupt:
            interrupted = True
            raise
        finally:
            invoke_hook('on_session_end', **context, completed=completed, interrupted=interrupted,
                        failed=not (completed or interrupted))


def dispatch_job(kind, package, identifier, binding):
    """Bridge old launchers in place. Only explicit native mode may take the native path."""
    from hermes_cli.config import load_config_readonly
    config = load_config_readonly()
    plugins = config.get('plugins') or {}
    entry = (plugins.get('entries') or {}).get(PLUGIN_ID) or {}
    settings = (entry.get('settings'), entry.get('config'), plugins.get(PLUGIN_ID))
    mode = next((part['execution_mode'] for part in settings
                 if isinstance(part, dict) and 'execution_mode' in part), 'native')
    if mode == 'native':
        return None
    if mode != 'independent':
        return {'status': 'unknown_mode'}
    from tools.url_safety import is_safe_url
    if not is_safe_url(binding['url']):
        return {'status': 'host_url_refused'}
    from site_runner import _monitor_window
    attempt = uuid.uuid4().hex
    with open_task(attempt) as (_, provider, cleanup, complete):
        if not hasattr(provider, 'run_bound_job'):
            return {'status': 'independent_unavailable'}
        report = provider.run_bound_job(kind, package, identifier, binding, attempt, complete,
                                        lambda session: cleanup.enter_context(_monitor_window(session)))
        return report if isinstance(report, dict) else {'status': 'unconfirmed'}


open_task.dispatch_job = dispatch_job
