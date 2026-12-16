"""Hermes 1.0.2 standalone cron process. No imports from this script in the provider."""
import json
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
    context = dict(task_id=attempt, session_id=attempt, turn_id=attempt)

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
            yield call, get_provider(PLUGIN_ID), cleanup
            completed = True
        except KeyboardInterrupt:
            interrupted = True
            raise
        finally:
            invoke_hook('on_session_end', **context, completed=completed, interrupted=interrupted,
                        failed=not (completed or interrupted))
