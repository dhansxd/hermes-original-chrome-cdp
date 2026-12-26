"""V04: verify a model's visible-surface proposal before a fixed, independent dispatch check.

Only the boolean approval from the probe crosses into the browser check. No generated
program, address, alias, or free-form arguments are run. No retries or alternate tools.
"""

import json
from contextlib import nullcontext
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from main_bridge import (
    NATIVE,
    TOOL,
    ROUTES,
    Task,
    TestSession,
    browser,
    call,
    clear_session_vars,
    set_session_vars,
    test_host,
    wait,
    wrapped,
)
from probe_visible import choices, measure
from navigation_proof import proposed_open, proposed_visible

SITE = 'https://example.com'
REQUESTS = {
    'cli': 'Tolong buka situs https://example.com',
    'desktop': 'Buka https://example.com dan periksa judul halaman.',
    'telegram': 'Aku ingin tahu judul situs ini, coba lihat https://example.com',
}
NAVIGATE = "goto_url('https://example.com')"


def control(mode, *, eager=False):
    if mode == 'native':
        return dict(name=NATIVE, arguments=dict(code=NAVIGATE))
    if eager:
        return dict(name=TOOL, arguments=dict(action='open', url=SITE))
    return dict(
        name='tool_call', arguments={'calls': [dict(name=TOOL, arguments=dict(action='open', url=SITE))]}
    )


def evaluate(client, mode, tools, generate, channel, *, eager=False):
    valid = False

    def propose(request):
        nonlocal valid
        proposal = generate(request)
        valid = (proposed_open if eager else proposed_visible)(proposal, mode, SITE)
        return proposal

    row = measure(client, mode, tools, propose, channel, REQUESTS[channel])
    if eager:
        assert not {'tool_search', 'tool_describe', 'tool_call'}.intersection(row['visible'])
        assert (TOOL in row['visible']) == (mode == 'independent')
        row['exposure'] = 'direct'
    passed = valid and all(row[k] is True for k in ('writer', 'url', 'minimal', 'resolved'))
    return row, passed


def independent(client, tools, eager, **args):
    if eager:
        return call(client, tools, TOOL, **args)
    return wrapped(client, tools, **args)


def check_site(client, surfaces, mode, provider, *, eager=False):
    if mode == 'native':
        from tools.terminal_tool import set_approval_callback

        def allow_only_fixed(code, description, **kwargs):
            return 'once' if code == "browser_exec <<'PY'\n" + NAVIGATE + '\nPY' else 'deny'

        with patch.dict(os.environ, HERMES_INTERACTIVE='1'):
            set_approval_callback(allow_only_fixed)
            try:
                result = call(client, surfaces, NATIVE, code=NAVIGATE)
            finally:
                set_approval_callback(None)
        assert not provider.independent
    else:
        result = independent(client, surfaces, eager, action='open', url=SITE)
        assert result.get('executor') == 'independent'
    assert result.get('success'), 'reviewed invocation failed'
    (relay,) = provider.sessions.values()
    expected = TOOL if mode == 'independent' else NATIVE
    assert {p.writer for p in provider.profile_choices.values() if p.writer} == {expected}

    def ready():
        pages = [p for p in relay._inventory() if p['type'] == 'page']
        return (
            len(pages) == 1
            and pages[0]['url'].rstrip('/') == SITE
            # Main marks a tab under its control; compare the full remaining title.
            and pages[0]['title'].removeprefix('🐴 ') == 'Example Domain'
            and pages[0]['targetId'] in relay.owned_pages
        )

    wait(ready)
    if mode == 'independent':
        (task,) = provider.independent.values()
        assert result['target'] == task.engine.target and task.engine.relay is relay


def check_native_first(home, provider, lab, before, *, eager=False):
    """Both registered: a native first step is native, not an independent success."""
    tools = ['browser', 'terminal']
    for channel, route in ROUTES.items():
        client = Task(home)
        token = set_session_vars(session_id=client.id, session_key=client.id, **route)
        try:
            check_site(client, tools, 'native', provider)
            pages = lab.pages()
            (session,) = provider.sessions.values()
            for action in ('inspect', 'monitor'):
                refused = independent(client, tools, eager, action=action)
                assert not refused.get('success') and 'writer' in str(refused)
                assert 'Current mode: native' in refused['error']
            assert not provider.independent and list(provider.sessions.values()) == [session]
            assert lab.pages() == pages
        finally:
            clear_session_vars(token)
            client.end()
        assert not provider.sessions and not provider.independent and lab.pages() == before
        print(json.dumps(dict(native_first=True, channel=channel, second_writer_denied=True, cleanup=True)))


def run(runtime, mode, *, control_only=False, offline=None, eager=False):
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes' or mode not in ('independent', 'native'):
        raise RuntimeError('requires isolated host and explicit mode')
    if control_only == bool(offline):
        raise ValueError('specify exactly one source')
    root = Path(__file__).resolve().parents[1]
    surfaces = [['browser', 'terminal']]
    if mode == 'independent':
        surfaces.insert(0, ['browser'])
    checks = []
    source = (
        nullcontext(lambda _: control(mode, eager=eager)) if control_only else choices(*offline, reuse=True)
    )
    with TemporaryDirectory() as tmp, browser(initialized=True, public_example=True) as lab:
        wait(lambda: (lab.data / 'Local State').is_file())
        before = lab.pages()
        home = Path(tmp) / 'host'
        config = dict(execution_mode=mode, engine_runtime=str(Path(runtime).resolve()))
        with (
            test_host(home, root, settings=config, discover=True, eager=eager) as provider,
            source as generate,
        ):
            provider.data = lab.data

            def factory(data, profile, *, profile_identity, desktop, check_device):
                assert data == lab.data and profile == 'Default' and desktop is None
                session = TestSession(lab)
                session.profile_identity = profile_identity
                session.check_device = check_device
                return session

            with patch.object(sys.modules[type(provider).__module__], 'ChromeSession', factory):
                for tools in surfaces:
                    for channel, route in ROUTES.items():
                        client = Task(home)
                        token = set_session_vars(session_id=client.id, session_key=client.id, **route)
                        try:
                            row, passed = evaluate(client, mode, tools, generate, channel, eager=eager)
                            assert (
                                not provider.sessions and not provider.independent and lab.pages() == before
                            )
                            if passed:
                                check_site(client, tools, mode, provider, eager=eager)
                        finally:
                            clear_session_vars(token)
                            client.end()
                        assert not provider.sessions and not provider.independent and lab.pages() == before
                        checks.append(passed)
                        print(
                            json.dumps(
                                dict(row, fixed_control=control_only, reviewed_dispatch=passed, cleanup=True)
                            ),
                            flush=True,
                        )
                if control_only and mode == 'independent':
                    check_native_first(home, provider, lab, before, eager=eager)
    assert len(checks) == 3 * len(surfaces)
    return all(checks)


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument('runtime')
    parser.add_argument('mode', choices=['native', 'independent'])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--control', action='store_true')
    source.add_argument('--offline', nargs=2, metavar=('PYTHON', 'MODEL'))
    parser.add_argument('--eager', action='store_true')
    args = parser.parse_args()
    ok = run(args.runtime, args.mode, control_only=args.control, offline=args.offline, eager=args.eager)
    raise SystemExit(0 if ok else 2)
