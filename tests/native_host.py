"""Temporary Hermes home for tests using the real browser tool dispatcher."""
import copy
import json
import uuid
from contextlib import contextmanager

from agent.browser_registry import get_provider
from gateway.session_context import clear_session_vars, set_session_vars
from hermes_cli.plugins import get_plugin_manager, invoke_hook
from hermes_cli.plugins_manifest import parse_manifest_file
from hermes_constants import hermes_home_key, set_hermes_home_override
from model_tools import handle_function_call
from tools.browser_session_lifecycle import cleanup_profile_browsers
from tools.registry import discover_builtin_tools, registry


ORIGIN = 'https://www.iana.org'
PLUGIN = 'original-chrome-default'
# Hermes can truncate stderr after the method, before the timeout message.
NAVIGATION_TIMEOUT = r'Page\.navigate timed out\b|_IPCResponseTimeout: Page\.navigate\b'


@contextmanager
def test_host(home, source, *, settings=None, reuse=False, discover=False, eager=False):
    # Fixed reviewed commands go through the test presenter, never smart model routing.
    config = '''approvals:
  mode: manual
browser:
  cloud_provider: original-chrome-default
  auto_local_for_private_urls: false
plugins:
  enabled: [original-chrome-default]
'''
    if settings:
        config += '  entries:\n    ' + PLUGIN + ':\n      settings: ' + json.dumps(settings) + '\n'
    if eager:
        # A host option in this disposable home only. Never edit an active profile.
        config += 'tools:\n  tool_search:\n    enabled: "off"\n'
    if reuse:
        assert (home / 'config.yaml').read_text() == config
    else:
        home.mkdir()
        (home / 'config.yaml').write_text(config)
        if discover:
            (home / 'plugins').mkdir()
            (home / 'plugins' / PLUGIN).symlink_to(source, target_is_directory=True)
    with set_hermes_home_override(home):
        discover_builtin_tools()
        native = {}
        for name in ('browser_exec', 'browser_vault'):
            entry = registry.get_entry(name)
            if entry is not None:
                native[name] = (entry, entry.handler, copy.deepcopy(entry.schema))
        assert 'browser_exec' in native
        manager = get_plugin_manager()
        if discover:
            # Unload alone doesn't invalidate a completed sweep for the same HOME.
            manager.discover_and_load(force=reuse)
        else:
            manager._load_plugin(parse_manifest_file(source / 'plugin.yaml', source, 'user', ''))
        provider = get_provider(PLUGIN)
        assert provider is not None, 'plugin not registered after discovery'
        try:
            for name, (entry, handler, schema) in native.items():
                assert registry.get_entry(name) is entry, name
                assert entry.handler is handler and entry.schema == schema, name
            yield provider
        finally:
            assert provider.unload()
            cleanup_profile_browsers(hermes_home_key(home))
            manager.unload(PLUGIN)


class Task:
    def __init__(self, home):
        self.home = home
        self.id = uuid.uuid4().hex
        self.turn_id = self.id

    def call(self, name, *, expect_success=True, **args):
        with set_hermes_home_override(self.home):
            tokens = set_session_vars(platform='cli', session_key=self.id, session_id=self.id)
            try:
                result = handle_function_call(name, {'session': 'work', **args}, task_id=self.id,
                                              session_id=self.id, turn_id=self.turn_id, tool_call_id=uuid.uuid4().hex)
            finally:
                clear_session_vars(tokens)
        result = json.loads(result) if isinstance(result, str) else result
        if expect_success:
            assert result.get('success'), result
        return result

    def run(self, code):
        return self.call('browser_exec', code=code, timeout_s=60)['output']

    def select(self, profile):
        self.call('chrome_profiles', action='select', profile=profile)

    def end(self):
        with set_hermes_home_override(self.home):
            invoke_hook('on_session_end', task_id=self.id, session_id=self.id, turn_id=self.turn_id,
                        completed=True, failed=False, interrupted=False)
