"""V04: check the actual host skill index, guide and profile schema without starting Chrome."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from main_bridge import NATIVE, TOOL, Task, call, get_plugin_manager, test_host, visible
from agent.system_prompt import _skills_prompt
from tools.skills_tool import skill_view

SKILL = 'original-chrome-default:chrome-profiles'


def run(mode):
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes' or mode not in ('native', 'independent'):
        raise RuntimeError('requires disposable HOME and explicit mode')
    root = Path(__file__).resolve().parents[1]
    independent = mode == 'independent'
    writer = TOOL if independent else NATIVE
    path = 'independent/chrome-profiles.md' if independent else 'chrome-profiles/SKILL.md'
    with TemporaryDirectory() as tmp:
        home = Path(tmp) / 'host'
        with test_host(home, root, settings={'execution_mode': mode}, discover=True) as provider:
            manager = get_plugin_manager()
            (meta,) = [s for s in manager.list_plugin_skill_metadata() if s['name'] == SKILL]
            assert writer in meta['description']
            assert manager.find_plugin_skill(SKILL).resolve() == root / 'skills' / path
            view = json.loads(skill_view(SKILL))
            assert view['success'] and view['name'] == SKILL
            assert writer in view['content']
            if independent:
                assert NATIVE not in view['content']
                example = json.loads(view['content'].split('```json\n', 1)[1].split('```', 1)[0])
                assert example == {'calls': [{'name': TOOL, 'arguments': {'action': 'inspect'}}]}
            else:
                assert 'goto_url(url)' in view['content']

            listed = 0
            described = 0
            for surfaces in (
                ['browser'],
                ['browser', 'skills'],
                ['browser', 'terminal', 'skills'],
                ['terminal', 'skills'],
            ):
                tools = visible(surfaces)
                index = _skills_prompt(
                    SimpleNamespace(
                        valid_tool_names=set(tools),
                        platform='cli',
                        enabled_toolsets=surfaces,
                        disabled_toolsets=None,
                        skills_dir=None,
                    )
                )
                rows = [s for s in index.splitlines() if SKILL in s]
                if 'skill_view' not in tools:
                    assert not rows
                    continue
                if not independent and NATIVE not in tools:
                    assert not rows
                    continue
                (row,) = rows
                assert writer in row
                if independent:
                    assert NATIVE not in row
                    assert TOOL not in tools and (TOOL in str(tools['tool_search'])) == (
                        'browser' in surfaces
                    )
                listed += 1
                client = Task(home)
                try:
                    if 'browser' not in surfaces:
                        # A conditional guide in the skill index grants no tool capability.
                        reply = call(
                            client,
                            surfaces,
                            'tool_call',
                            calls=[{'name': TOOL, 'arguments': {'action': 'inspect'}}],
                        )
                        assert reply.get('error')
                        continue
                    schema = call(client, surfaces, 'tool_describe', names=['chrome_profiles'])['tools'][
                        'chrome_profiles'
                    ]
                    assert writer in schema['description']
                    assert writer in schema['parameters']['properties']['session']['description']
                    if independent:
                        assert NATIVE not in json.dumps(schema)
                        assert 'private_input' in schema['description']
                    described += 1
                finally:
                    client.end()
            assert (listed, described) == ((3, 2) if independent else (1, 1))
            assert not provider.sessions and not provider.independent
        assert manager.find_plugin_skill(SKILL) is None
    print(json.dumps(dict(mode=mode, listed=listed, described=described, retrieval=True, unloaded=True)))


if __name__ == '__main__':
    run(*sys.argv[1:])
