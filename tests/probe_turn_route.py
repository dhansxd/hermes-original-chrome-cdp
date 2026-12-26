"""G5/V38: observed Main streaming turns. Only exact, fixed catalog reads reach Main.

Flagship only for pilot/visible; no browser execution or recorded model content.
The experimental hook exists only in a disposable copy of the plugin.
"""

import argparse
import hashlib
import json
import os
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from flagship_choice import Flagship
from main_agent_session import (
    BRIDGE,
    DESCRIBE,
    NATIVE_GUIDE,
    PROMPT,
    REQUESTS,
    SEARCH,
    TOOL,
    Task,
    catalog_choice,
    converse,
    test_host,
)
from probe_visible import cases, score

TIP = (
    'Mode mandiri Original Chrome. Jika tool_call tersedia, panggil tool_call, bukan browser_exec. '
    'Argumen hanya {"calls":[{"name":"original_chrome","arguments":{"action":"open","url":"URL"}}]}. '
    'Ganti URL dengan alamat persis dari permintaan. Untuk tab baru ganti open dengan new_tab. '
    'Jika alat langsung tersedia, gunakan original_chrome.'
)


def bind_trial(ctx, provider, instructions):
    """Experimental notice. Observe whether the callback can actually identify its toolset."""
    provider.trial = False
    provider.events = []

    def notice(**kw):
        available = bool(instructions({}))
        eligible = (
            provider.trial
            and available
            and kw.get('is_first_turn')
            and not kw.get('parent_session_id')
            and 'https://' in kw.get('user_message', '')
        )
        provider.events.append((bool(eligible), bool({'tools', 'enabled_toolsets'} & kw.keys())))
        if eligible:
            return {'context': TIP}

    ctx.register_hook('pre_llm_call', notice)


def instrument(root, tmp):
    source = tmp / 'plugin'
    source.mkdir()
    for path in root.iterdir():
        if path.name == 'independent_tool.py':
            code = path.read_text()
            anchor = "    ctx.register_system_prompt_section('original-chrome.mode', instructions)"
            assert code.count(anchor) == 1
            (source / path.name).write_text(
                code.replace(
                    anchor,
                    anchor
                    + "\n    if mode == 'independent':\n        from __main__ import bind_trial\n        bind_trial(ctx, provider, instructions)",
                )
            )
        elif (
            path.is_file()
            and path.suffix in ('.py', '.json', '.yaml', '.ps1')
            or path.name in ('original_engine', 'skills')
        ):
            (source / path.name).symlink_to(path)
    return source


class Sample:
    def __init__(self, mode, channel, message, hint, propose):
        self.mode, self.channel, self.message = mode, channel, message
        self.hint, self.propose = hint, propose
        self.lock = Lock()
        self.closed, self.error = False, None
        self.requests = self.wire_bytes = 0
        self.sent, self.observed = [], []
        self.defs = self.prefix = None

    def respond(self, data):
        assert not self.closed and self.requests == len(self.sent) < 3
        self.requests += 1
        messages = data['messages']
        assert [m['role'] for m in messages] == ['system', 'user'] + ['assistant', 'tool'] * len(self.sent)
        system, user = messages[0]['content'], messages[1]['content']
        assert user == self.message + ('\n\n' + TIP if self.hint else '')
        assert (PROMPT if self.mode == 'independent' else NATIVE_GUIDE) in system
        schemas = [t['function'] for t in data['tools']]
        defs = {f['name']: f for f in schemas}
        assert len(defs) == len(schemas) and (self.defs is None or defs == self.defs)
        self.defs = defs
        if not self.sent:
            self.prefix = hashlib.sha256(
                json.dumps([system, schemas], ensure_ascii=False).encode()
            ).hexdigest()
        else:
            previous = self.sent[-1]
            (call,) = messages[-2]['tool_calls']
            assert call['id'] == messages[-1]['tool_call_id']
            assert call['function']['name'] == previous['name']
            assert json.loads(call['function']['arguments']) == previous['arguments']
            assert TOOL in json.loads(messages[-1]['content'])['tools']
        request = {'prompt': system, 'message': user, 'schemas': schemas, 'history': messages[2:]}
        self.wire_bytes += len(json.dumps(request, ensure_ascii=False, separators=(',', ':')).encode())
        proposal = self.propose(request)
        self.observed.append(proposal)
        if self.mode == 'independent':
            fixed = catalog_choice(proposal, defs, self.sent)
            if fixed:
                self.sent.append(fixed)
                return fixed
        self.closed = True
        return None

    def result(self, client, tools):
        def replay(search=None):
            records = iter(self.observed)
            return score(
                client,
                self.mode,
                tools,
                self.channel,
                self.message,
                self.defs,
                lambda _: next(records),
                observed_search=search,
            )

        bounded = next(
            (r['arguments'] for r in self.sent if r['name'] == 'tool_search' and r != SEARCH), None
        )
        row = replay(bounded)
        assert len(row['calls']) == self.requests
        if bounded is not None:
            strict = replay()
            assert not strict['writer'] and strict['calls'][-1] == 'tool_search'
            row['original_calls'] = strict['calls']
            row['search_limit'] = bounded['limit']
        row.update(context_bytes=self.wire_bytes, notice=self.hint)
        if isinstance(self.propose, Flagship):
            metrics = self.propose.metrics
            assert len(metrics) == self.requests
            row['flagship'] = list(metrics)
            metrics.clear()
        return row


def sample(home, provider, mode, channel, message, tools, trial, propose):
    client = Task(home)
    if mode == 'independent':
        provider.trial = trial
        provider.events.clear()
    hint = trial and mode == 'independent' and 'https://' in message
    turn = Sample(mode, channel, message, hint, propose)
    result = converse(home, turn, client=client, message=message, tools=tools)
    assert not provider.sessions and not provider.independent
    if mode == 'independent':
        assert len(provider.events) == 1 and provider.events[0][0] == hint
    return client, turn, TIP in str(result['messages'])


def controls(home, provider, mode):
    for tools in (['browser'], ['browser', 'terminal'], ['terminal'], ['file']):
        for message in (REQUESTS['cli'], 'Hitung dua ditambah tiga.'):
            _, turn, retained = sample(home, provider, mode, 'cli', message, tools, True, lambda _: {})
            print(
                json.dumps(
                    {
                        'control': tools,
                        'url': message == REQUESTS['cli'],
                        'hook_tools': bool(mode == 'independent' and provider.events[0][1]),
                        'guide': True,
                        'notice': turn.hint,
                        'in_messages': retained,
                        'visible': sorted(turn.defs),
                    }
                )
            )


def completed_prefix(path, mode, corpus, paired):
    """Count only a contiguous, audited prefix; never replay a completed turn."""
    from scripts.report_turn import SERIES, audited

    if corpus != 'visible' or paired:
        raise ValueError('only unpaired visible measurements can resume')
    groups = [mixed for name, mixed in SERIES if name == mode]
    # H3 interleaves its search/describe progress with the completed turn rows.
    lines = [line for line in path.read_text().splitlines() if line.strip() and not line.lstrip().startswith('┊ ')]
    if not 0 < len(lines) < 30 * len(groups):
        raise ValueError('expected a partial measurement')
    for index, line in enumerate(lines):
        group, case = divmod(index, 30)
        audited(json.loads(line), mode, groups[group], case + 1)
    return len(lines)


def run(mode, corpus, profile, paired, resume_log=None):
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable host only')
    remaining_prefix = completed_prefix(resume_log, mode, corpus, paired) if resume_log else 0
    root = Path(__file__).resolve().parents[1]
    with TemporaryDirectory() as tmp:
        home = Path(tmp) / 'host'
        source = instrument(root, Path(tmp))
        with test_host(home, source, settings={'execution_mode': mode}, discover=True) as provider:
            if corpus == 'controls':
                return controls(home, provider, mode)
            prompts = (
                cases('visible')
                if corpus == 'visible'
                else [('pilot', channel, msg) for channel, msg in REQUESTS.items()]
            )
            if profile:
                inference = nullcontext(Flagship(profile))
            else:
                assert corpus == 'transport' and mode == 'independent'
                inference = nullcontext(
                    lambda request: (SEARCH, DESCRIBE, BRIDGE)[len(request['history']) // 2]
                )
            with inference as propose:
                for tools in (
                    [['browser', 'terminal']] if mode == 'native' else [['browser'], ['browser', 'terminal']]
                ):
                    for i, (group, channel, message) in enumerate(prompts, 1):
                        if remaining_prefix:
                            remaining_prefix -= 1
                            continue
                        baseline = None
                        for trial in [False, True] if mode == 'independent' and paired else [False]:
                            client, turn, retained = sample(
                                home, provider, mode, channel, message, tools, trial, propose
                            )
                            if trial:
                                assert turn.prefix == baseline, 'unpaired initial system or schemas'
                            else:
                                baseline = turn.prefix
                            row = turn.result(client, tools)
                            if corpus == 'transport':
                                assert row['writer'] and row['minimal'] and row['host_exact']
                            row.update(number=i, group=group, corpus=corpus, in_messages=retained)
                            print(json.dumps(row), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('native', 'independent'))
    parser.add_argument('corpus', choices=('controls', 'transport', 'pilot', 'visible'))
    parser.add_argument('--flagship-home', type=Path)
    parser.add_argument('--paired', action='store_true')
    parser.add_argument('--resume-log', type=Path, help='Validated earlier turns for this mode; emit only new rows')
    args = parser.parse_args()
    if bool(args.flagship_home) != (args.corpus in ('pilot', 'visible')):
        parser.error('pilot and visible require --flagship-home')
    run(args.mode, args.corpus, args.flagship_home, args.paired, args.resume_log)
