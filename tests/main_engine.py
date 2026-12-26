"""Real Main dispatch; substitute only how disposable Chrome is started."""
import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from hermes_agent.compat import install
install()

from isolated_chrome import browser, server, TestSession
from native_host import test_host, Task
from navigation_proof import proposed_open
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
                            input=json.dumps(dict(prompt=prompt, schemas=schemas, message=message, history=[])),
                            text=True, capture_output=True, timeout=90, check=True)
    return json.loads(result.stdout)


def run(options):
    probe = options.prompt_binding or options.prompt_parity
    if probe and (options.model or not __debug__):
        raise RuntimeError('Read-only prompt probe requires a disposable host without a model')
    with TemporaryDirectory() as folder, browser(initialized=True, public_example=True, public_iana=options.mode == 'independent') as lab, server() as local_url:
        url = 'https://example.com'
        root = Path(__file__).resolve().parents[1]
        home = Path(folder) / 'host'
        settings = dict(execution_mode=options.mode, engine_runtime=str(options.runtime.resolve()))
        with test_host(home, root, settings=settings, discover=options.check_skill) as provider:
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
                    if not proposed_open(selected, options.mode, url):
                        raise AssertionError('Model did not propose only the requested navigation')
                    print('Model selection:', selected['name'], flush=True)
                try:
                    # Neither historical provider had an independent writer registry.
                    legacy = options.prompt_parity and options.mode == 'native' and not hasattr(provider, 'independent')
                    if options.mode == 'independent' and probe:
                        client.call('original_chrome', action='open', url=url)
                    elif options.mode == 'independent':
                        if selected:
                            action = selected['arguments']
                        else:
                            action = dict(action='open', url=url)
                        blocked = client.call('original_chrome', action='open', url=local_url, expect_success=False)
                        assert blocked['error'] == 'host_url_refused' and not provider.independent
                        assert not provider.profile_choices and not provider.owners and not provider.sessions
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
                        # Only a fixed public page. No password, vault, native UI or item is opened.
                        # A title alone cannot satisfy the evidence contract. Use a page with a real heading.
                        result = client.call('original_chrome', action='open', session=alias,
                                             url='https://www.iana.org/help/example-domains')
                        receipt = dict(origin='https://www.iana.org', expect='Example Domains', seconds=5)
                        denied = client.call('original_chrome', action='wait_for', session=alias,
                                             proof=dict(receipt, seconds=601), expect_success=False)
                        assert denied.get('error') == 'invalid_wait', denied
                        outcome = client.call('original_chrome', action='wait_for', session=alias, proof=receipt)
                        assert outcome['status'] == 'verified' and outcome['submits'] == 0
                        module = sys.modules[type(independent).__module__.rsplit('.', 1)[0]+'.private_session']
                        adapter = sys.modules[type(provider).__module__]
                        with module.private_page(independent), patch.object(adapter, 'auth_prompt') as native:
                            denied = client.call('chrome_profiles', action='auth_prompt', target=result['target'],
                                                 session=alias, expect_success=False)
                            native.assert_not_called()
                            assert denied.get('error') == 'writer_busy', denied
                            for name, opts in [('original_chrome', dict(action='inspect')),
                                               ('browser_exec', dict(code='print(1)'))]:
                                denied = client.call(name, session=alias, expect_success=False, **opts)
                                assert not denied.get('success') and 'writer' in str(denied), denied
                        assert client.call('original_chrome', action='inspect', session=alias) == result
                        print('Public outcome verified; 3 competing tools rejected', flush=True)
                        # Separate Main sessions and tools, with a wait occupying only its own writer.
                        with ThreadPoolExecutor(max_workers=1) as pool:
                            other = Task(home)
                            try:
                                opened = other.call('original_chrome', action='open', url=url)
                                assert opened['target'] != result['target']
                                peer, = [t for t in provider.independent.values() if t is not independent]
                                pending = pool.submit(other.call, 'original_chrome', action='wait_for',
                                    proof=dict(origin=url, expect='Unreachable synthetic status', seconds=10),
                                    expect_success=False)
                                deadline = time.monotonic()+5
                                while peer.phase != 'observing' and not pending.done() and time.monotonic()<deadline:
                                    time.sleep(0.02)
                                assert peer.phase == 'observing'
                                assert client.call('original_chrome', action='inspect', session=alias) == result
                                assert peer.phase == 'observing' and not pending.done()
                            finally:
                                other.end()
                            stopped = pending.result(4)
                            assert not stopped['success'] and peer.phase == 'stopped', stopped
                            assert len(provider.sessions)==1 and opened['target'] not in lab.pages()
                            assert client.call('original_chrome', action='inspect', session=alias) == result
                            print('Peer progressed during wait; Stop retired only the waiting task', flush=True)
                        provider.human_wait(client.id, 'first')
                        provider.human_wait(client.id, 'second')
                        provider.human_resume(client.id, 'first')
                        denied = client.call('original_chrome', action='inspect', session=alias, expect_success=False)
                        assert denied['error'] == 'task_waiting'
                        with patch.object(independent.engine, 'resumable', return_value=False):
                            provider.human_resume(client.id, 'second')
                            assert independent.phase == 'waiting'
                            denied = client.call('original_chrome', action='inspect', session=alias, expect_success=False)
                            assert denied['error']=='task_waiting'
                        # After a failed recheck the next admitted call rechecks, not a second host reply.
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
                        original_pages = lab.pages()
                        denied = client.call('original_chrome', action='new_tab', url=local_url,
                                             session=kept['session'], expect_success=False)
                        assert denied['error'] == 'host_url_refused' and independent.phase == 'parked'
                        assert lab.pages() == original_pages and independent.engine.target == result['target']
                        assert client.call('original_chrome', action='inspect', session=kept['session']) == result
                        assert independent.phase == 'active'
                        client.call('chrome_profiles',action='close_window',session=kept['session'])
                        assert independent.phase == 'stopped'
                        assert independent.engine.proc.poll() is not None
                    else:
                        # Even with a syntax-checked proposal, only execute our reviewed command.
                        assert legacy or not provider.independent
                        from tools.terminal_tool import set_approval_callback
                        reviewed = '''goto_url('https://example.com');wait_for_load();assert "Example Domain" in page_info()["title"];print("OC_CHECK")'''
                        if options.check_skill:
                            skill = (root / 'skills/chrome-profiles/SKILL.md').read_text()
                            reviewed += '\n' + skill.split('```python\n', 1)[1].split('```', 1)[0]
                            reviewed += '\nassert origin=="https://example.com" and not packages;print("SKILL_OK")'
                        def test_presenter(code, description, **kwargs):
                            if code != "browser_exec <<'PY'\n" + reviewed + "\nPY":
                                return 'deny'
                            return 'once'
                        with patch.dict(os.environ, HERMES_INTERACTIVE='1'):
                            set_approval_callback(test_presenter)
                            try:
                                response = client.run(reviewed)
                                assert 'OC_CHECK' in response
                                if options.check_skill:
                                    assert 'SKILL_OK' in response
                                    print('Discovery ran in native browser_exec.', flush=True)
                            finally:
                                set_approval_callback(None)
                        assert len(provider.sessions) == 1
                        session = next(iter(provider.sessions.values()))
                        assert any(page['url'].rstrip('/') == url for page in session._inventory())
                    if probe:
                        from prompt_binding_chrome import exercise
                        exercise(client, provider, lab, Path(folder), options.mode, parity=options.prompt_parity)
                finally:
                    client.end()
                assert not provider.sessions and (legacy or not provider.independent) and lab.pages() == before
                print(json.dumps(dict(mode=options.mode, real_dispatch=True, real_site_check=True,
                                      local_model=bool(selected), cleanup=True)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runtime', type=Path)
    parser.add_argument('--mode', choices=['independent', 'native'], default='independent')
    parser.add_argument('--inference', type=Path)
    parser.add_argument('--model', type=Path)
    parser.add_argument('--check-skill', action='store_true')
    exclusive = parser.add_mutually_exclusive_group()
    exclusive.add_argument('--prompt-binding', action='store_true')
    exclusive.add_argument('--prompt-parity', action='store_true')
    run(parser.parse_args())
