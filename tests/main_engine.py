"""Real Main dispatch; substitute only how disposable Chrome is started."""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from hermes_agent.compat import install
install()

from isolated_chrome import browser, server, TestSession
from native_host import test_host, Task
from hermes_cli.plugins import get_plugin_manager
from tools.registry import registry


def choose(interpreter, model, url):
    manager = get_plugin_manager()
    parts = manager.render_system_prompt_sections({})
    prompt = '\n'.join(s.content for s in parts if s.id == 'original-chrome.mode')
    schemas = [registry.get_entry(name).schema for name in ('browser_exec', 'original_chrome')
               if registry.get_entry(name)]
    message = 'Tolong buka situs ' + url
    result = subprocess.run([interpreter, '-I', '-B', Path(__file__).with_name('local_choice.py'), model],
                            input=json.dumps(dict(prompt=prompt, schemas=schemas, message=message)),
                            text=True, capture_output=True, timeout=90, check=True)
    return json.loads(result.stdout)


def run(options):
    with TemporaryDirectory() as folder, browser(initialized=True, public_example=True) as lab, server() as local_url:
        url = 'https://example.com'
        root = Path(__file__).resolve().parents[1]
        home = Path(folder) / 'host'
        settings = dict(execution_mode=options.mode, engine_runtime=str(options.runtime.resolve()))
        with test_host(home, root, settings=settings) as provider:
            provider.data = lab.data

            def factory(data, profile, *, profile_identity, desktop, check_device):
                assert data == lab.data and profile == 'Default' and desktop is None
                task = TestSession(lab)
                task.profile_identity = profile_identity
                task.check_device = check_device
                return task

            with patch.object(sys.modules[type(provider).__module__], 'ChromeSession', factory):
                deadline = time.monotonic() + 15
                while not (lab.data / 'Local State').is_file() and time.monotonic() < deadline:
                    time.sleep(.1)
                before = lab.pages()
                client = Task(home)
                selected = None
                if options.model:
                    selected = choose(options.inference, options.model, url)
                    print('Model selection:', selected['name'], flush=True)
                try:
                    if options.mode == 'independent':
                        if selected:
                            assert selected['name'] == 'original_chrome'
                            action = selected['arguments']
                            assert action.get('session', 'default') == 'default'
                            assert {k:v for k,v in action.items() if k != 'session'} == dict(action='open', url=url)
                        else:
                            action = dict(action='open', url=url)
                        blocked = client.call('original_chrome', action='open', url=local_url, expect_success=False)
                        assert blocked['error'] == 'host_url_refused' and not provider.independent
                        result = client.call('original_chrome', **action)
                        assert result['executor'] == 'independent' and result['state']['elements'] == 1
                        assert len(provider.independent) == 1 and len(provider.sessions) == 1
                        independent = next(iter(provider.independent.values()))
                        assert result['target'] == independent.engine.target
                        assert any(page['url'].rstrip('/') == url for page in independent.engine.relay._inventory())
                        alias = action.get('session', 'work')
                        denied = client.call('browser_exec', session=alias, code='print(1)', expect_success=False)
                        assert not denied.get('success') and 'writer' in str(denied), denied
                        assert client.call('original_chrome', action='inspect', session=alias) == result
                        provider.human_wait(client.id, 'first')
                        provider.human_wait(client.id, 'second')
                        provider.human_resume(client.id, 'first')
                        denied = client.call('original_chrome', action='inspect', session=alias, expect_success=False)
                        assert denied['error'] == 'task_waiting'
                        provider.human_resume(client.id, 'second')
                        assert client.call('original_chrome', action='inspect', session=alias) == result
                        kept = client.call('chrome_profiles',action='keep_window',session=alias)
                        client.end()
                        assert independent.phase == 'parked'
                        foreign = Task(home)
                        try:
                            denied = foreign.call('original_chrome',action='inspect',session=kept['session'],
                                                  expect_success=False)
                            assert not denied.get('success')
                        finally:
                            foreign.end()
                        client.turn_id += '-resume'
                        assert client.call('original_chrome', action='inspect', session=kept['session']) == result
                        assert independent.phase == 'active'
                        client.call('chrome_profiles',action='close_window',session=kept['session'])
                        assert independent.phase == 'stopped'
                        assert independent.engine.proc.poll() is not None
                    else:
                        if selected:
                            assert selected['name'] == 'browser_exec'
                            # Never run generated code. Check the proposed single navigation
                            # and execute only a fixed, reviewed command against the local server.
                            assert url in str(selected['arguments'])
                        assert not provider.independent
                        from tools.terminal_tool import set_approval_callback
                        reviewed = '''goto_url('https://example.com');wait_for_load();assert "Example Domain" in page_info()["title"];print("OC_CHECK")'''
                        def test_presenter(code, description, **kwargs):
                            if code != "browser_exec <<'PY'\n" + reviewed + "\nPY":
                                return 'deny'
                            return 'once'
                        with patch.dict(os.environ, HERMES_INTERACTIVE='1'):
                            set_approval_callback(test_presenter)
                            try:
                                assert 'OC_CHECK' in client.run(reviewed)
                            finally:
                                set_approval_callback(None)
                        assert len(provider.sessions) == 1
                        session = next(iter(provider.sessions.values()))
                        assert any(page['url'].rstrip('/') == url for page in session._inventory())
                finally:
                    client.end()
                assert not provider.sessions and not provider.independent and lab.pages() == before
                print(json.dumps(dict(mode=options.mode, real_dispatch=True, real_site_check=True,
                                      local_model=bool(selected), cleanup=True)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runtime', type=Path)
    parser.add_argument('--mode', choices=['independent', 'native'], default='independent')
    parser.add_argument('--inference', type=Path)
    parser.add_argument('--model', type=Path)
    run(parser.parse_args())
