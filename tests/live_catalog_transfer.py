"""Exercise a shared and restored catalog through Hermes on the public IANA site."""
import json
import os
import subprocess
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from agent.browser_registry import get_provider
from gateway.session_context import clear_session_vars, set_session_vars
from hermes_cli.plugins import get_plugin_manager, invoke_hook
from hermes_cli.plugins_manifest import parse_manifest_file
from hermes_constants import set_hermes_home_override
from model_tools import handle_function_call
from native_windows import verify_cleanup, window_keys
from tools.browser_session_lifecycle import cleanup_profile_browsers


ORIGIN = 'https://www.iana.org'
PLUGIN = 'original-chrome-default'


@contextmanager
def test_host(home, source):
    home.mkdir()
    (home / 'config.yaml').write_text('''browser:
  cloud_provider: original-chrome-default
  auto_local_for_private_urls: false
plugins:
  enabled: [original-chrome-default]
  entries:
    original-chrome-default:
      granted_capabilities: [tools.override]
''')
    with set_hermes_home_override(home):
        manager = get_plugin_manager()
        manager._load_plugin(parse_manifest_file(source / 'plugin.yaml', source, 'user', ''))
        provider = get_provider(PLUGIN)
        try:
            yield provider
        finally:
            assert provider.unload()
            cleanup_profile_browsers(str(home))
            manager.unload(PLUGIN)


class Task:
    def __init__(self, home):
        self.home = home
        self.id = uuid.uuid4().hex

    def call(self, name, **args):
        with set_hermes_home_override(self.home):
            tokens = set_session_vars(platform='cli', session_key=self.id, session_id=self.id)
            try:
                result = handle_function_call(name, {'session': 'catalog', **args}, task_id=self.id,
                                              session_id=self.id, turn_id=self.id, tool_call_id=uuid.uuid4().hex)
            finally:
                clear_session_vars(tokens)
        result = json.loads(result) if isinstance(result, str) else result
        assert result.get('success'), result
        return result

    def browser(self, action, **params):
        return self.call('browser_exec', site_control=json.dumps({'action': action, 'params': params}))

    def select(self, profile):
        self.call('chrome_profiles', action='select', profile=profile)

    def click(self, target, destination, source=None):
        result = self.browser('click', target=target)
        if source:
            assert result['source'] == source, result
        observed = self.call('browser_exec', code='print(js("location.pathname"))')
        assert observed['output'].strip() == destination, observed
        print('IANA_CLICK', target, destination, result['source'], flush=True)

    def end(self):
        with set_hermes_home_override(self.home):
            invoke_hook('on_session_end', task_id=self.id, session_id=self.id, turn_id=self.id,
                        completed=True, failed=False, interrupted=False)


def verify(source):
    before = window_keys()
    with tempfile.TemporaryDirectory(prefix='hermes-catalog-acceptance-') as temp:
        root = Path(temp)
        original, restored = root / 'original', root / 'restored'
        backup = root / 'buttons.json'
        transfer = source / 'catalog_transfer.py'

        def move(home, action, path, *options):
            subprocess.run(['python3', str(transfer), action, str(path), *options],
                           env={**os.environ, 'HERMES_HOME': str(home)}, check=True)

        with test_host(original, source) as provider:
            first, second = Task(original), Task(original)
            profiles = first.call('chrome_profiles', action='list')['profiles']
            assert len(profiles) >= 2, 'This test requires two existing Chrome profiles.'
            first.select(profiles[0]['id'])
            second.select(profiles[1]['id'])
            first.browser('navigate', url=ORIGIN + '/about')
            assert ORIGIN in provider.learning_catalog().sites()
            first.click('Domains', '/domains', 'dom')
            second.browser('navigate', url=ORIGIN + '/numbers')
            second.click('Domains', '/domains', 'catalog')
            assert len(provider.sessions) == 2
            assert len({session.profile for session in provider.sessions.values()}) == 2
            with ThreadPoolExecutor(max_workers=2) as pool:
                changes = (pool.submit(first.click, 'About', '/about'),
                           pool.submit(second.click, 'Numbers', '/numbers'))
                for change in changes:
                    change.result()
            assert {'Domains', 'About', 'Numbers'} <= set(provider.learning_catalog().labels(ORIGIN))
            first.end()
            assert len(provider.sessions) == 1
            second.click('Domains', '/domains', 'catalog')
            second.end()
            assert not provider.sessions
            if not transfer.is_file():
                print('IANA_BASELINE_TRANSFER_UNAVAILABLE', flush=True)
            else:
                move(original, 'export', backup, '--origin', ORIGIN)
                data = json.loads(backup.read_text())
                assert list(data['sites']) == [ORIGIN]
                assert 'www.iana.org/domains' not in backup.read_text()
        if transfer.is_file():
            with test_host(restored, source):
                move(restored, 'import', backup)
                move(restored, 'import', source / 'catalogs' / 'original-chrome-buttons.json')
                task = Task(restored)
                task.select(profiles[1]['id'])
                task.browser('navigate', url=ORIGIN + '/about')
                task.click('Domains', '/domains', 'catalog')
                task.end()
                print('IANA_CATALOG_RESTORE_PASS', flush=True)
    verify_cleanup(before)


class LiveCatalogTransfer(unittest.TestCase):
    def test_catalog_reused_concurrently_and_after_restore(self):
        source = os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1])
        verify(Path(source).resolve())
