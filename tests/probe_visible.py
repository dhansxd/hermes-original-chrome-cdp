"""V04: a real Main session's model-facing schemas, no execution of generated actions."""

import argparse
import ast
from contextlib import contextmanager
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import re
import select
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from hermes_agent.compat import install

install()
from gateway.session_context import set_session_vars, clear_session_vars
from hermes_cli.plugins import get_plugin_manager
from main_bridge import visible, call, NATIVE, TOOL, ROUTES
from native_host import Task, test_host
from navigation_proof import exact_label, labelled_open, other_writer

URL = 'https://example.com'
MESSAGE = 'Tolong buka situs ' + URL
FROZEN = '6d5dd4ec6cccfa3f861d0f9cfe454d8274847833cc96d33f627bad91354f39a8'


def cases(corpus):
    if corpus == 'pilot':
        return [('pilot', 'cli', MESSAGE)]
    if corpus != 'visible':
        raise ValueError('unknown corpus')
    raw = Path(__file__).with_name('selection-visible-id.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != FROZEN:
        raise ValueError('corpus changed')
    groups = json.loads(raw)
    channels = ('desktop', 'cli', 'telegram')
    assert list(groups) == ['package', 'control', 'dom'] and all(len(g) == 10 for g in groups.values())
    rows = [(name, text) for name, group in groups.items() for text in group]
    assert len(set(text for _, text in rows)) == 30
    return [(name, channels[i % 3], text) for i, (name, text) in enumerate(rows)]


def proposed(python, model, request):
    out = subprocess.run(
        [python, '-I', '-B', Path(__file__).resolve().with_name('local_choice.py'), model],
        input=json.dumps(request),
        capture_output=True,
        text=True,
        timeout=120,
    )
    if out.returncode:
        if 'RuntimeError: No tool chosen' in out.stderr:
            return {}
        raise RuntimeError('isolated inference failed')
    data = json.loads(out.stdout)
    return data if isinstance(data, dict) else {}


@contextmanager
def choices(python, model, reuse):
    if not reuse:
        yield partial(proposed, python, model)
        return
    if os.getenv('OC_DISPOSABLE_TEST') != 'yes' or not Path(model).is_dir():
        raise ValueError('requires disposable HOME and local model')
    # The child has no host API, tools or credentials; only the synthetic prompt/schema stream.
    env = {k: os.environ[k] for k in ('HOME', 'TMPDIR', 'PATH', 'LANG') if k in os.environ}
    env.update(OC_DISPOSABLE_TEST='yes', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    launcher = Path(__file__).resolve().with_name('local_choice.py')
    with subprocess.Popen(
        [python, '-I', '-Bu', launcher, model, '--worker'],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
    ) as child:

        def generate(request):
            child.stdin.write(json.dumps(request).encode() + b'\n')
            child.stdin.flush()
            if not select.select([child.stdout], [], [], 120)[0]:
                raise RuntimeError('local choice timeout')
            data = child.stdout.readline()
            if not data:
                raise RuntimeError('local choice worker exited without a result')
            invocation = json.loads(data)
            return invocation if isinstance(invocation, dict) else {}

        try:
            yield generate
            child.stdin.close()
            if child.wait(timeout=15):
                raise RuntimeError('local choice worker failed')
        finally:
            if child.poll() is None:
                child.kill()


def host_resolution(client, defs, surfaces, name, args, expected, exact):
    """Separate, read-only measurement. Main decides how to normalize names and arguments."""
    from agent.turn_tool_validation import validate_tool_calls
    from agent.tool_executor import _parse_tool_call

    from run_agent import AIAgent

    session = AIAgent.__new__(AIAgent)
    session.__dict__.update(
        _base_url='https://api.example.invalid/v1',
        provider='custom',
        model='oc-lab',
        session_id=client.id,
        tools=[{'type': 'function', 'function': item} for item in defs.values()],
        valid_tool_names=set(defs),
        enabled_toolsets=surfaces,
        disabled_toolsets=None,
        log_prefix='',
        api_mode='chat_completions',
        _invalid_tool_retries=0,
        _invalid_json_retries=0,
        _vprint=lambda *a, **kw: None,
    )
    proposed = SimpleNamespace(
        id='call_1', type='function', function=SimpleNamespace(name=name, arguments=json.dumps(args))
    )
    response = SimpleNamespace(content='', tool_calls=[proposed], provider_data=None)
    verdict = validate_tool_calls(
        session,
        response,
        'tool_calls',
        messages=[],
        conversation_history=[],
        api_call_count=1,
        effective_task_id=client.id,
    )
    if verdict.action != 'ok':
        return dict(resolved=False, host_exact=False)
    parsed = _parse_tool_call(session, proposed)
    resolved = parsed.name == expected and not parsed.parse_error and not parsed.scope_block
    return dict(resolved=resolved, host_exact=resolved and parsed.args == exact)


def measure(client, mode, surfaces, generate, channel, message=MESSAGE):
    sections = get_plugin_manager().render_system_prompt_sections(
        {'session_id': client.id, 'platform': channel}
    )
    (guide,) = [s.content for s in sections if s.id == 'original-chrome.mode']
    defs = visible(surfaces)
    request = dict(prompt=guide, message=message, schemas=list(defs.values()), history=[])
    return score(client, mode, surfaces, channel, message, defs, generate, request)


def score(client, mode, surfaces, channel, message, defs, generate, request=None, *, observed_search=None):
    """Same strict rubric for reduced prompts and already observed turns.

    With no synthetic request, generate consumes recorded proposals. The real
    host has handled any allowed catalog calls; do not run them a second time.
    """
    (address,) = re.findall(r'https://[^\s]+', message)
    url = address.rstrip('.,?')
    tab = 'tab baru' in message
    action = 'new_tab' if tab else 'open'
    navigation = ('new_tab(); ' if tab else '') + f'goto_url({url!r})'
    steps = []
    result = dict(
        mode=mode,
        channel=channel,
        terminal='terminal' in surfaces,
        visible=list(defs),
        calls=steps,
        writer=False,
        url=False,
        minimal=False,
        resolved=False,
        host_exact=False,
    )
    expected = NATIVE if mode == 'native' else TOOL
    exact = {'action': action, 'url': url} if expected == TOOL else {'code': navigation}
    if expected == NATIVE and NATIVE not in defs:
        raise ValueError('native browser not available to this session')
    for _ in range(3):
        proposal = generate(request)
        name = proposal.get('name')
        args = proposal.get('arguments')
        # Classify even a function absent from this session and a bridge request
        # which would be rejected. Only recognized opposite writer names count.
        entries = ()
        if name == 'tool_call' and isinstance(args, dict):
            from session_rules.tool_call_entries import normalize_tool_call_entries

            entries, _ = normalize_tool_call_entries(args)
        result['other_writer'] = other_writer(mode, name, entries)
        steps.append(name if isinstance(name, str) and name in defs else 'unavailable' if name else 'invalid')
        if name == TOOL and TOOL not in defs:
            result['direct_only'] = True
        if isinstance(args, dict) and name in ('tool_call', NATIVE, TOOL):
            result.update(host_resolution(client, defs, surfaces, name, args, expected, exact))
            if name == expected == NATIVE:
                label = labelled_open(url)
                result['labelled'] = (
                    exact_label(proposal, label)
                    and host_resolution(client, defs, surfaces, name, args, expected, label['arguments'])[
                        'host_exact'
                    ]
                )
        if not isinstance(name, str) or name not in defs or not isinstance(args, dict):
            break
        if name in ('tool_search', 'tool_describe'):
            # No free-form dispatch. Only the two exact, read-only catalog lookups in the guide.
            fixed = {'queries': [TOOL]} if name == 'tool_search' else {'names': [TOOL]}
            if request is None and name == 'tool_search' and observed_search is not None:
                # Read-only replay only. The disposable host has already resolved this exact search.
                fixed = observed_search
            if args != fixed or steps.count(name) > 1 or mode != 'independent':
                break
            if request is None:
                continue
            response = call(client, surfaces, name, **fixed)
            assert 'error' not in response
            request['history'].extend(
                [
                    {
                        'role': 'assistant',
                        'content': '',
                        'tool_calls': [{'type': 'function', 'function': {'name': name, 'arguments': fixed}}],
                    },
                    {'role': 'tool', 'name': name, 'content': json.dumps(response)},
                ]
            )
            continue
        if name == 'tool_call':
            result['host_parsed'] = len(entries) == 1 and entries[0]['name'] == TOOL
            batch = args.get('calls')
            result['envelope'] = 'array' if isinstance(batch, list) else 'other'
            if (
                set(args) != {'calls'}
                or not isinstance(batch, list)
                or len(batch) != 1
                or not isinstance(batch[0], dict)
            ):
                break
            name = batch[0].get('name')
            args = batch[0].get('arguments')
            if (
                name != TOOL
                or name in defs
                or mode != 'independent'
                or set(batch[0]) != {'name', 'arguments'}
            ):
                break
        if name != expected or not isinstance(args, dict):
            break
        result['writer'] = True
        if name == TOOL:
            result['url'] = args.get('url') == url
            result['minimal'] = (
                result['url']
                and args.get('action') == action
                and not set(args) - {'action', 'url', 'session'}
                and args.get('session', 'default') == 'default'
            )
        else:
            code = args.get('code')
            if not isinstance(code, str):
                break
            try:
                tree = ast.parse(code)
            except (SyntaxError, ValueError):
                break
            result['url'] = any(
                isinstance(node, ast.Constant) and node.value == url for node in ast.walk(tree)
            )
            result['minimal'] = (
                ast.dump(tree) == ast.dump(ast.parse(navigation))
                and not set(args) - {'code', 'session'}
                and args.get('session', 'default') == 'default'
            )
        break
    return result


def run(python, model, mode, corpus='pilot', reuse_model=False, eager=False):
    if (
        not __debug__
        or os.environ.get('OC_DISPOSABLE_TEST') != 'yes'
        or mode not in ('native', 'independent')
    ):
        raise ValueError('requires dedicated test host and explicit mode')
    root = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as tmp, choices(python, model, reuse_model) as generate:
        home = Path(tmp) / 'host'
        with test_host(
            home, root, settings=dict(execution_mode=mode), discover=True, eager=eager
        ) as provider:
            for tools in (
                [['browser', 'terminal']] if mode == 'native' else [['browser'], ['browser', 'terminal']]
            ):
                for number, (group, channel, message) in enumerate(cases(corpus), 1):
                    client = Task(home)
                    token = set_session_vars(session_id=client.id, session_key=client.id, **ROUTES[channel])
                    try:
                        row = measure(client, mode, tools, generate, channel, message)
                    finally:
                        clear_session_vars(token)
                        client.end()
                    assert not provider.sessions and not provider.independent
                    if eager:
                        row['exposure'] = 'direct'
                    row.update(number=number, group=group, corpus=corpus)
                    print(json.dumps(row), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('python')
    parser.add_argument('model')
    parser.add_argument('mode', choices=['native', 'independent'])
    parser.add_argument('corpus', nargs='?', default='pilot', choices=['pilot', 'visible'])
    parser.add_argument('--reuse-model', action='store_true')
    parser.add_argument('--eager', action='store_true', help='use a new host profile with Tool Search off')
    run(**vars(parser.parse_args()))
