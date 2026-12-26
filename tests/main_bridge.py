"""V04: prompt-facing tool catalog + actual Main bridge on isolated Chrome."""

import json
import os
import sys
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from hermes_agent.compat import install

install()
from gateway.session_context import set_session_vars, clear_session_vars
from hermes_cli.plugins import get_plugin_manager
from model_tools import get_tool_definitions, handle_function_call
from tools.registry import registry
from isolated_chrome import browser, TestSession
from native_host import Task, test_host
from private_window import wait

TOOL = 'original_chrome'
NATIVE = 'browser_exec'
ROUTES = {
    'cli': dict(platform='cli'),
    'desktop': dict(source='desktop'),
    'telegram': dict(platform='telegram', chat_id='42', chat_type='dm', user_id='42'),
}


def visible(surfaces):
    return {
        d['function']['name']: d['function']
        for d in get_tool_definitions(enabled_toolsets=surfaces, quiet_mode=True)
    }


def call(client, surfaces, name, /, **args):
    result = handle_function_call(
        name,
        args,
        task_id=client.id,
        session_id=client.id,
        turn_id=client.turn_id,
        tool_call_id=uuid.uuid4().hex,
        enabled_toolsets=surfaces,
    )
    return json.loads(result) if isinstance(result, str) else result


def wrapped(client, surfaces, **args):
    return call(client, surfaces, 'tool_call', calls=[dict(name=TOOL, arguments=args)])


def run(engine):
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires disposable HOME')
    root = Path(__file__).resolve().parents[1]
    settings = dict(execution_mode='independent', engine_runtime=str(engine))
    counts = dict(
        search=0,
        describe=0,
        opens=0,
        inspect=0,
        writer_denied=0,
        scope_denied=0,
        wrong_bridge_denied=0,
        needs_page_denied=0,
        invalid_denied=0,
        url_denied=0,
    )
    with TemporaryDirectory() as folder, browser(initialized=True, public_example=True) as lab:
        wait(lambda: (lab.data / 'Local State').is_file())
        before = lab.pages()
        home = Path(folder) / 'host'
        with test_host(home, root, settings=settings, discover=True) as provider:
            provider.data = lab.data

            def factory(data, profile, *, profile_identity, desktop, check_device):
                assert data == lab.data and profile == 'Default' and desktop is None
                session = TestSession(lab)
                session.profile_identity = profile_identity
                session.check_device = check_device
                return session

            with patch.object(sys.modules[type(provider).__module__], 'ChromeSession', factory):
                for surfaces in (['browser'], ['browser', 'terminal']):
                    for channel, route in ROUTES.items():
                        client = Task(home)
                        tokens = set_session_vars(session_id=client.id, session_key=client.id, **route)
                        try:
                            schemas = visible(surfaces)
                            assert {'tool_search', 'tool_describe', 'tool_call'} <= schemas.keys()
                            assert TOOL not in schemas
                            assert (NATIVE in schemas) == ('terminal' in surfaces)
                            if NATIVE in schemas:
                                assert (
                                    schemas[NATIVE]['description']
                                    != registry.get_entry(NATIVE).schema['description']
                                )
                                assert 'not installed yet' not in schemas[NATIVE]['description']
                            sections = get_plugin_manager().render_system_prompt_sections(
                                {'session_id': client.id, 'platform': channel}
                            )
                            (guide,) = [s.content for s in sections if s.id == 'original-chrome.mode']
                            assert TOOL in guide and NATIVE not in guide
                            assert all(n in guide for n in ('tool_call', 'tool_search', 'tool_describe'))
                            denied = wrapped(client, ['terminal'], action='inspect')
                            assert denied.get('error') and not provider.sessions
                            counts['scope_denied'] += 1
                            # A bridge envelope can name the native writer, even
                            # when the session does not offer it. Neither an old
                            # single call nor a mixed batch gets a browser lease.
                            wrong = dict(name=NATIVE, arguments=dict(code='print(1)'))
                            own = dict(name=TOOL, arguments=dict(action='open', url='https://example.com'))
                            for payload in (dict(calls=[wrong]), wrong, dict(calls=[own, wrong])):
                                rejected = call(client, surfaces, 'tool_call', **payload)
                                assert rejected.get('error') and not rejected.get('success')
                                assert not provider.sessions and not provider.independent
                                assert not provider.profile_choices and lab.pages() == before
                                counts['wrong_bridge_denied'] += 1
                            # These calls all require an existing owned page. Rejection
                            # must not reserve a profile or a writer for a later action.
                            origin = 'https://example.com'
                            for request in (
                                dict(action='capabilities'),
                                dict(action='inspect', target='unknown-test-target'),
                                dict(action='catalog', catalog=dict(operation='export', origin=origin)),
                                dict(
                                    action='act',
                                    intent=dict(
                                        origin=origin, action='read', label='Detail', expect='Report'
                                    ),
                                ),
                                dict(action='wait_for', proof=dict(origin=origin, expect='Report')),
                                dict(
                                    action='private_input',
                                    private=dict(
                                        origin=origin, kind='pin', purpose='document', field='Document'
                                    ),
                                ),
                                dict(action='monitor'),
                            ):
                                denied = wrapped(client, surfaces, **request)
                                assert not denied.get('success') and 'open_site_first' in str(
                                    denied.get('error')
                                ), request['action']
                                held = [
                                    len(items)
                                    for items in (
                                        provider.profile_choices,
                                        provider.owners,
                                        provider.sessions,
                                        provider.independent,
                                    )
                                ]
                                assert (
                                    not any(held)
                                    and not provider.independent_names
                                    and not provider.profile_routes
                                ), (request['action'], held)
                                assert lab.pages() == before
                                counts['needs_page_denied'] += 1
                            found = call(client, surfaces, 'tool_search', queries=[TOOL])
                            assert TOOL in found['results'][0]['matches']
                            counts['search'] += 1
                            full = call(client, surfaces, 'tool_describe', names=[TOOL])['tools'][TOOL]
                            assert 'open' in full['parameters']['properties']['action']['enum']
                            counts['describe'] += 1
                            broken = wrapped(client, surfaces, action='unknown_operation')
                            assert broken.get('error') and not provider.sessions, (
                                str(broken)[:150],
                                len(provider.sessions),
                            )
                            counts['invalid_denied'] += 1
                            local = wrapped(client, surfaces, action='open', url='http://127.0.0.1/')
                            assert local['error'] == 'host_url_refused' and not provider.sessions, local
                            assert (
                                not provider.profile_choices
                                and not provider.owners
                                and not provider.profile_routes
                            ), (
                                'URL refusal reserved a profile',
                                len(provider.profile_choices),
                                len(provider.owners),
                            )
                            counts['url_denied'] += 1
                            page = wrapped(client, surfaces, action='open', url='https://example.com')
                            assert page.get('success') and page['executor'] == 'independent', page
                            counts['opens'] += 1
                            (task,) = provider.independent.values()
                            assert page['target'] == task.engine.target
                            assert len(provider.sessions) == 1
                            assert any(
                                p['url'].rstrip('/') == 'https://example.com'
                                for p in task.engine.relay._inventory()
                            )
                            if NATIVE in schemas:
                                refused = call(client, surfaces, NATIVE, code='print(1)')
                                assert not refused.get('success') and 'writer' in str(refused), refused
                                assert 'Current mode: independent' in refused['error']
                                counts['writer_denied'] += 1
                            result = wrapped(client, surfaces, action='inspect')
                            assert result['target'] == task.engine.target and result['state'] == page['state']
                            counts['inspect'] += 1
                        finally:
                            clear_session_vars(tokens)
                            client.end()
                        assert not provider.independent and not provider.sessions and lab.pages() == before
    print(json.dumps(counts))


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
