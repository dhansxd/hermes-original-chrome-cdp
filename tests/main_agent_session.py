"""V04: Main run_conversation -> real tool validation/hooks -> isolated Chrome -> next request.

The local streaming endpoint admits only canned public opens and two catalog reads.
A model proposal must equal one of those constants; never send model code to Chrome.
This measures one navigation, not a model's final answer or V38's raw-call contract.
"""

import argparse
import ast
import json
import os
import sys
import threading
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from flagship_choice import Flagship
from isolated_chrome import Handler, server
from main_selection import (
    NATIVE,
    NAVIGATE,
    REQUESTS,
    ROUTES,
    SITE,
    TOOL,
    Task,
    TestSession,
    browser,
    choices,
    clear_session_vars,
    control,
    set_session_vars,
    test_host,
    wait,
)
from navigation_proof import exact_label, labelled_open
from run_agent import AIAgent
from tools.terminal_tool import set_approval_callback

from independent_tool import NATIVE_GUIDE, PROMPT

SEARCH = {'name': 'tool_search', 'arguments': {'queries': [TOOL]}}
DESCRIBE = {'name': 'tool_describe', 'arguments': {'names': [TOOL]}}
OPEN = control('independent', eager=True)
BRIDGE = control('independent')
NATIVE_OPEN = control('native')
LABELLED_OPEN = labelled_open(SITE)

# Alternate diagnostic: H3 advertises new_tab(url) on the very first navigation.
# Never execute even AST-equivalent generated code; compare with fixed literals.
FIRST_OPENS = tuple(
    {'name': NATIVE, 'arguments': {'code': code + suffix, 'session': 'default', 'timeout_s': 30}}
    for code in (
        NAVIGATE,
        "new_tab('https://example.com')",
        'new_tab("https://example.com")',
        'goto_url("https://example.com")',
    )
    for suffix in ('', '\n')
)


# The H3 catalog also exposes the optional integer limit (configured cap: 25).
# Only constants are ever emitted by the loopback endpoint, once per lookup name.
LOOKUPS = (
    SEARCH,
    DESCRIBE,
    *({'name': 'tool_search', 'arguments': {'queries': [TOOL], 'limit': n}} for n in range(1, 26)),
)


def catalog_choice(proposal, defs, sent):
    name = proposal.get('name')
    args = proposal.get('arguments')
    if not isinstance(name, str) or name not in defs or any(row['name'] == name for row in sent):
        return None
    if not isinstance(args, dict) or ('limit' in args and type(args['limit']) is not int):
        return None
    return next((item for item in LOOKUPS if proposal == item), None)


def allowed(mode, eager, sent, proposal):
    """Only constants flow to the completion endpoint. No conversion between envelopes."""
    if mode == 'native':
        options = [NATIVE_OPEN]
    elif mode == 'independent':
        options = [OPEN] if eager else [OPEN, BRIDGE]
    else:
        raise ValueError('unknown mode')
    if any(item in (OPEN, BRIDGE, NATIVE_OPEN) for item in sent):
        return None
    if mode == 'independent' and not eager and isinstance(proposal, dict):
        lookup = catalog_choice(proposal, {'tool_search', 'tool_describe'}, sent)
        if lookup:
            return lookup
    return next((item for item in options if item not in sent and proposal == item), None)


def native_shape(proposal):
    """Describe a rejected public open without recording or running the proposed Python."""
    if not isinstance(proposal, dict) or proposal.get('name') != NATIVE:
        return None
    args = proposal.get('arguments')
    if not isinstance(args, dict) or not isinstance(args.get('code'), str):
        return {'syntax': False}
    try:
        tree = ast.parse(args['code'])
    except (SyntaxError, ValueError, RecursionError):
        return {'syntax': False}
    return {
        'syntax': True,
        'open_only': ast.dump(tree) == ast.dump(ast.parse(NAVIGATE)),
        'new_tab_only': ast.dump(tree) == ast.dump(ast.parse(f'new_tab({SITE!r})')),
        'public_url': any(isinstance(n, ast.Constant) and n.value == SITE for n in ast.walk(tree)),
        'has_timeout': 'timeout_s' in args,
        'has_session': 'session' in args,
        'other_options': bool(set(args) - {'code', 'session', 'timeout_s'}),
    }


def inspect_site(provider, lab, before, mode, result):
    assert result.get('success') is True
    expected = NATIVE if mode == 'native' else TOOL
    assert {p.writer for p in provider.profile_choices.values() if p.writer} == {expected}
    (relay,) = provider.sessions.values()

    def ready():
        pages = [p for p in relay._inventory() if p['type'] == 'page']
        if len(pages) != 1:
            return False
        page = pages[0]
        return (
            page['url'] in (SITE, SITE + '/')
            and page['title'].removeprefix('🐴 ') == 'Example Domain'
            and page['targetId'] in relay.owned_pages
            and lab.pages() == before | {page['targetId']}
        )

    wait(ready)
    if mode == 'independent':
        (task,) = provider.independent.values()
        assert result['executor'] == 'independent' and task.engine.relay is relay
        assert result['target'] == task.engine.target and result['target'] in relay.owned_pages
    else:
        assert not provider.independent and result.get('executor') != 'independent'


class Turn:
    def __init__(self, mode, channel, mixed, eager, proposal, verify, *, first=False, labelled=False):
        self.labelled = labelled
        self.first = first
        self.mode, self.channel, self.mixed, self.eager = mode, channel, mixed, eager
        self.proposal, self.verify = proposal, verify
        self.sent = []
        self.proposals = []
        self.requests = 0
        self.observed = False
        self.route = None
        self.rejected_shape = None
        self.error = None
        self.closed = False
        self.lock = threading.Lock()

    def respond(self, data):
        assert not self.closed and self.requests == len(self.sent)
        self.requests += 1
        messages = data['messages']
        schemas = [t['function'] for t in data['tools']]
        names = {s['name'] for s in schemas}
        assert (NATIVE in names) == self.mixed
        assert ('tool_call' in names) != self.eager
        assert (TOOL in names) == (self.mode == 'independent' and self.eager)
        assert [m['role'] for m in messages] == ['system', 'user'] + ['assistant', 'tool'] * len(self.sent)
        system, user = messages[0]['content'], messages[1]['content']
        assert (PROMPT if self.mode == 'independent' else NATIVE_GUIDE) in system
        assert REQUESTS[self.channel] in user
        if self.sent:
            prior = self.sent[-1]
            (invocation,) = messages[-2]['tool_calls']
            assert messages[-1]['tool_call_id'] == invocation['id']
            function = invocation['function']
            content = messages[-1]['content']
            if prior in (NATIVE_OPEN, LABELLED_OPEN) or prior in FIRST_OPENS:
                # Browser output stays wrapped in the host transcript. Inspect only
                # this copy of the result of a fixed public navigation.
                assert content.startswith('<untrusted_tool_result source="browser_exec">\n')
                assert content.endswith('\n</untrusted_tool_result>')
                content = content.split('\n\n', 1)[1].removesuffix('\n</untrusted_tool_result>')
            result = json.loads(content)
            if prior in (OPEN, BRIDGE, NATIVE_OPEN, LABELLED_OPEN) or prior in FIRST_OPENS:
                if prior == OPEN and not self.eager:
                    self.route = 'host_routed'
                elif prior == BRIDGE:
                    self.route = 'bridge'
                elif prior == LABELLED_OPEN:
                    self.route = 'labelled'
                else:
                    self.route = 'first_tab' if prior in FIRST_OPENS else 'direct'
                expected = BRIDGE if self.route == 'host_routed' else prior
                assert function['name'] == expected['name']
                assert json.loads(function['arguments']) == expected['arguments']
                self.verify(result)
                self.observed = self.closed = True
                return None
            assert function['name'] == prior['name'] and TOOL in result['tools']
        # Only the system/user messages and catalog history, never page results.
        request = {'prompt': system, 'message': user, 'schemas': schemas, 'history': messages[2:]}
        proposal = self.proposal(request, len(self.sent))
        name = proposal.get('name') if isinstance(proposal, dict) else None
        self.proposals.append(
            name
            if name in (NATIVE, TOOL, 'tool_search', 'tool_describe', 'tool_call', 'terminal')
            else ('other' if name else 'invalid')
        )
        if self.labelled:
            choice = LABELLED_OPEN if not self.sent and exact_label(proposal, LABELLED_OPEN) else None
        else:
            choice = allowed(self.mode, self.eager, self.sent, proposal)
        if self.first and self.mode == 'native' and not self.sent and choice is None:
            args = proposal.get('arguments') if isinstance(proposal, dict) else None
            if isinstance(args, dict) and type(args.get('timeout_s')) is int:
                choice = next((fixed for fixed in FIRST_OPENS if fixed == proposal), None)
        if choice is None:
            if self.mode == 'native':
                self.rejected_shape = native_shape(proposal)
            self.closed = True
            return None
        self.sent.append(choice)
        return choice


def endpoint(turn):
    class API(Handler):
        def do_GET(self):
            self.send_error(404)

        def do_POST(self):
            if self.path != '/v1/chat/completions':
                self.send_error(404)
                return
            data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            choice = None
            if data.get('tools'):
                with turn.lock:
                    try:
                        assert data.get('stream') is True
                        choice = turn.respond(data)
                    except (
                        AssertionError,
                        KeyError,
                        TypeError,
                        IndexError,
                        RuntimeError,
                        ValueError,
                    ) as error:
                        if turn.error is None:
                            turn.error = error
                        turn.closed = True

            def chunk(delta, reason):
                item = {'index': 0, 'finish_reason': reason, 'delta': delta}
                record = {
                    'id': 'chatcmpl-lab',
                    'object': 'chat.completion.chunk',
                    'created': 1800000000,
                    'model': 'oc-lab',
                    'choices': [item],
                }
                return ('data: ' + json.dumps(record) + '\n\n').encode()

            message = {'role': 'assistant', 'content': 'done'}
            if choice:
                function = {'name': choice['name'], 'arguments': json.dumps(choice['arguments'])}
                tc = {
                    'index': 0,
                    'id': 'call_' + str(turn.requests),
                    'type': 'function',
                    'function': function,
                }
                message = {'role': 'assistant', 'content': None, 'tool_calls': [tc]}
            body = chunk(message, None) + chunk({}, 'tool_calls' if choice else 'stop') + b'data: [DONE]\n\n'
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return API


def converse(home, turn, *, message=None, tools=None, client=None):
    route = ROUTES[turn.channel]
    client = client or Task(home)
    token = set_session_vars(session_id=client.id, session_key=client.id, **route)
    try:
        with server(endpoint(turn)) as base:
            agent = AIAgent(
                provider='custom',
                base_url=base + '/v1',
                api_key='only-loopback',
                model='oc-lab',
                quiet_mode=True,
                skip_context_files=True,
                skip_memory=True,
                skip_background_review=True,
                max_iterations=5,
                enabled_toolsets=tools
                if tools is not None
                else (['browser', 'terminal'] if turn.mixed else ['browser']),
                cwd=str(home.parent),
                session_id=client.id,
                platform=turn.channel,
                run_budget_seconds=270,
                **{k: v for k, v in route.items() if k in ('user_id', 'chat_id', 'chat_type')},
            )
            try:
                query = REQUESTS[turn.channel] if message is None else message
                result = agent.run_conversation(query, task_id=client.id)
            finally:
                agent.close()
            if turn.error:
                raise turn.error
            assert turn.closed and turn.requests == len(turn.sent) + 1
            assert result['completed'] and not result['failed'] and result['final_response'] == 'done'
            return result
    finally:
        clear_session_vars(token)


def run(runtime, mode, eager=False, offline=None, *, flagship=None, first=False, labelled=False):
    if (first or labelled) and (mode != 'native' or eager or offline or (first and labelled)):
        raise ValueError('first navigation diagnostic requires a native catalog turn')
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires disposable host')
    config = {'execution_mode': mode, 'engine_runtime': str(Path(runtime).resolve())}
    if flagship and (offline or eager):
        raise ValueError('Flagship uses the default catalog only')
    fixed = not (offline or flagship)
    source = (
        choices(*offline, reuse=True) if offline else nullcontext(Flagship(flagship) if flagship else None)
    )
    with TemporaryDirectory() as tmp, browser(initialized=True, public_example=True) as lab:
        wait(lambda: (lab.data / 'Local State').is_file())
        before = lab.pages()
        home = Path(tmp) / 'host'
        with (
            test_host(
                home, Path(__file__).resolve().parents[1], settings=config, discover=True, eager=eager
            ) as provider,
            source as generate,
        ):
            provider.data = lab.data

            def factory(data, profile, *, profile_identity, desktop, check_device):
                assert data == lab.data and profile == 'Default' and desktop is None
                session = TestSession(lab)
                session.profile_identity = profile_identity
                session.check_device = check_device
                return session

            scripts = {LABELLED_OPEN['arguments']['code'] if labelled else NAVIGATE}
            if first:
                scripts.update(item['arguments']['code'] for item in FIRST_OPENS)
            approved = {"browser_exec <<'PY'\n" + s + '\nPY' for s in scripts}

            def allow_fixed(code, description, **kwargs):
                return 'once' if mode == 'native' and code in approved else 'deny'

            def verify(result):
                inspect_site(provider, lab, before, mode, result)

            checks = []
            paths = [[FIRST_OPENS[2] if first else control(mode, eager=eager)]]
            if labelled:
                paths = [[LABELLED_OPEN]]
            if mode == 'independent' and not eager:
                paths = [[SEARCH, DESCRIBE, BRIDGE], [OPEN]]
            with (
                patch.object(sys.modules[type(provider).__module__], 'ChromeSession', factory),
                patch.dict(os.environ, HERMES_INTERACTIVE='1'),
            ):
                set_approval_callback(allow_fixed)
                try:
                    for mixed in [True] if mode == 'native' else [False, True]:
                        for channel in ROUTES:
                            for path in paths if fixed else [None]:

                                def propose(request, n, path=path):
                                    return generate(request) if path is None else path[n]

                                turn = Turn(
                                    mode,
                                    channel,
                                    mixed,
                                    eager,
                                    propose,
                                    verify,
                                    first=first,
                                    labelled=labelled,
                                )
                                converse(home, turn)
                                assert (
                                    not provider.sessions and not provider.independent and not provider.owners
                                )
                                assert not provider.profile_choices and not provider.independent_names
                                assert lab.pages() == before
                                checks.append(turn.observed)
                                print(
                                    json.dumps(
                                        {
                                            'mode': mode,
                                            'channel': channel,
                                            'mixed': mixed,
                                            'eager': eager,
                                            'fixed': fixed,
                                            'flagship': bool(flagship),
                                            'first_protocol': first,
                                            'labelled_protocol': labelled,
                                            'route': turn.route,
                                            'proposals': turn.proposals,
                                            'verified': turn.observed,
                                            'rejected_shape': turn.rejected_shape,
                                            'requests': turn.requests,
                                            'cleanup': True,
                                        }
                                    ),
                                    flush=True,
                                )
                finally:
                    set_approval_callback(None)
    assert len(checks) == (3 if mode == 'native' else 6) * (len(paths) if fixed else 1)
    return all(checks)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runtime')
    parser.add_argument('mode', choices=['native', 'independent'])
    parser.add_argument('--eager', action='store_true')
    protocol = parser.add_mutually_exclusive_group()
    protocol.add_argument('--first-tab', action='store_true')
    protocol.add_argument('--labelled', action='store_true')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--control', action='store_true')
    source.add_argument('--offline', nargs=2)
    source.add_argument('--flagship-home', type=Path)
    args = parser.parse_args()
    ok = run(
        args.runtime,
        args.mode,
        args.eager,
        args.offline,
        flagship=args.flagship_home,
        first=args.first_tab,
        labelled=args.labelled,
    )
    raise SystemExit(0 if ok else 2)
