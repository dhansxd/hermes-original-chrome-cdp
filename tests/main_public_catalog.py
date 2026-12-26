"""V39: fixed public read-only links through the installed host, no site-specific product code."""

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from main_bridge import (
    NATIVE,
    TOOL,
    ROUTES,
    Task,
    TestSession,
    browser,
    clear_session_vars,
    set_session_vars,
    test_host,
    visible,
    wait,
)
from main_selection import independent
from overlays_chrome import evaluate

ORIGIN = 'https://www.iana.org'
START = '/help/example-domains'
# Validate the link, destination and heading separately; no arbitrary URL or generated arguments.
LINKS = {
    'guides.open': ('Instructions and Guides', '/help', 'Root Zone Management'),
    'domains.open': ('Domains', '/domains', 'Domain Name Services'),
    'reserved.open': ('IANA-managed Reserved Domains', '/domains/reserved', 'IANA-managed Reserved Domains'),
}
STEPS = (
    ('cli', ('guides.open', 'reserved.open')),
    ('desktop', ('guides.open', 'domains.open')),
    ('telegram', ('domains.open', 'reserved.open')),
)


def history(lab, task):
    wire = lab.control
    sid = wire.call('Target.attachToTarget', dict(targetId=task.engine.target, flatten=True))['sessionId']
    try:
        record = wire.call('Page.getNavigationHistory', {}, sid)
        index = record['currentIndex']
        return index, record['entries'][index]['url']
    finally:
        wire.call('Target.detachFromTarget', dict(sessionId=sid))


def check_source(lab, task, label, path, below):
    query = """(([from,to,label,below])=>{
      if(location.href!==from||document.readyState!=='complete')return false;
      const links=[...document.links].filter(n=>n.checkVisibility()&&n.innerText.trim()===label);
      const [link]=links;
      return links.length===1&&below===(link.getBoundingClientRect().top>=innerHeight)&&link.href===to&&!link.target&&!link.hasAttribute('download')
        &&!link.hasAttribute('ping')&&!link.closest('form')&&!link.hasAttribute('onclick');
    })"""
    assert (
        evaluate(lab, task, query + '(' + json.dumps([ORIGIN + START, ORIGIN + path, label, below]) + ')')
        is True
    )


def run(runtime, eager):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable home required')
    root = Path(__file__).resolve().parents[1]
    settings = dict(execution_mode='independent', engine_runtime=str(runtime))
    tools = ['browser', 'terminal']
    seen = {}
    with TemporaryDirectory() as folder, browser(initialized=True, public_iana=True) as lab:
        home = Path(folder) / 'host'
        wait(lambda: (lab.data / 'Local State').is_file())
        before = lab.pages()

        def factory(data, profile, *, profile_identity, desktop, check_device):
            assert data == lab.data and profile == 'Default' and desktop is None
            session = TestSession(lab)
            session.profile_identity = profile_identity
            session.check_device = check_device
            return session

        for number, (channel, names) in enumerate(STEPS):
            with test_host(
                home, root, settings=settings, discover=True, reuse=number > 0, eager=eager
            ) as provider:
                provider.data = lab.data
                with patch.object(sys.modules[type(provider).__module__], 'ChromeSession', factory):
                    client = Task(home)
                    token = set_session_vars(session_id=client.id, session_key=client.id, **ROUTES[channel])

                    def dispatch(action, **args):
                        value = independent(client, tools, eager, action=action, **args)
                        assert value.get('success') and value['executor'] == 'independent', (
                            action,
                            value.get('status'),
                            value.get('error'),
                        )
                        return value

                    def inventory():
                        info = dispatch('capabilities')
                        assert not info['packages'] and len(info['learned']) == len(seen)
                        assert {v['action']: (v['successes'], v['state']) for v in info['learned']} == seen

                    try:
                        listing = visible(tools)
                        assert (
                            NATIVE in listing
                            and (TOOL in listing) == eager
                            and ('tool_call' in listing) != eager
                        )
                        for name in names:
                            label, path, heading = LINKS[name]
                            entry = dispatch('open', url=ORIGIN + START)
                            (task,) = provider.independent.values()
                            target = entry['target']
                            assert target == task.engine.target and task.identity.workspace.is_relative_to(
                                home
                            )
                            inventory()
                            check_source(lab, task, label, path, name == 'reserved.open')
                            index, address = history(lab, task)
                            assert address == ORIGIN + START
                            state = 'active' if name in seen else 'candidate'
                            route = 'learned' if name in seen else 'dom'
                            result = dispatch(
                                'act',
                                intent=dict(
                                    origin=ORIGIN, action=name, role='link', label=label, expect=heading
                                ),
                            )
                            assert (
                                result['status'] == 'verified'
                                and result['route'] == route
                                and result.get('learning') == state
                            ), result
                            assert task.engine.target == target and lab.pages() == before | {target}
                            assert history(lab, task) == (index + 1, ORIGIN + path)
                            assert (
                                evaluate(
                                    lab,
                                    task,
                                    "[...document.querySelectorAll('h1,h2,h3')].filter(n=>n.checkVisibility()&&n.innerText.trim()==="
                                    + json.dumps(heading)
                                    + ').length',
                                )
                                == 1
                            )
                            seen[name] = (2 if name in seen else 1, state)
                            inventory()
                            print(
                                json.dumps(
                                    dict(
                                        channel=channel,
                                        action=name,
                                        route=route,
                                        state=state,
                                        history_delta=1,
                                    )
                                )
                            )
                    finally:
                        clear_session_vars(token)
                        client.end()
                    assert not provider.sessions and not provider.independent and lab.pages() == before
        assert seen == {name: (2, 'active') for name in LINKS}
    print(
        json.dumps(
            dict(
                direct=eager,
                sessions=3,
                links=6,
                below_fold=2,
                discovered=3,
                reused=3,
                active=3,
                cleanup=True,
            )
        )
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runtime', type=Path)
    parser.add_argument('--eager', action='store_true')
    args = parser.parse_args()
    run(args.runtime.resolve(), args.eager)
