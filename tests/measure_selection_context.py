"""V38: count local selection input tokens. No weights, browser actions or generated calls.

Replay only the exact read-only discovery steps accepted by probe_visible. A direct
session has no discovery round. No output token or production billing estimate.
"""

import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def count(directory):
    from mlx_lm.utils import load_tokenizer

    if not directory.is_dir() or os.environ.get('HF_HUB_OFFLINE') != '1':
        raise ValueError('requires local tokenizer')
    tokenizer = load_tokenizer(str(directory))
    lengths = []
    for request in json.load(sys.stdin):
        # Exact chat layout of tests/local_choice.py, including history and BOS handling in mlx_lm.generate.
        messages = [
            dict(role='system', content=request['prompt']),
            dict(role='user', content=request['message']),
        ]
        tools = [dict(type='function', function=s) for s in request['schemas']]
        prompt = tokenizer.apply_chat_template(
            messages + request['history'],
            tools=tools,
            add_generation_prompt=True,
            tokenize=False,
            enable_thinking=False,
        )
        special = tokenizer.bos_token is None or not prompt.startswith(tokenizer.bos_token)
        lengths.append(len(tokenizer.encode(prompt, add_special_tokens=special)))
    print(json.dumps(lengths))


def rounds(rows, mode, terminal, eager, corpus):
    if eager:
        return [()] * 30
    series = [r for r in rows if r['mode'] == mode and r['tools'] == ('mixed' if terminal else 'browser')]
    if len(series) != 30:
        raise ValueError('incomplete catalog trace')
    result = []
    for i, row in enumerate(series, 1):
        steps = tuple(row['proposals'].split('/')[:-1])
        if (
            int(row['number']) != i
            or (row['group'], row['channel']) != corpus[i - 1][:2]
            or row.get('exposure')
            or (steps and mode != 'independent')
            or len(set(steps)) != len(steps)
            or not set(steps) <= {'tool_search', 'tool_describe'}
        ):
            raise ValueError('unrecognized catalog history')
        result.append(steps)
    return result


def collect(root, mode, eager, rows):
    from probe_visible import (
        ROUTES,
        TOOL,
        Task,
        cases,
        clear_session_vars,
        measure,
        set_session_vars,
        test_host,
    )

    records = []
    prompts = []
    corpus = cases('visible')
    fixed = {
        'tool_search': dict(name='tool_search', arguments={'queries': [TOOL]}),
        'tool_describe': dict(name='tool_describe', arguments={'names': [TOOL]}),
    }
    with TemporaryDirectory() as tmp:
        home = Path(tmp) / 'host'
        with test_host(
            home, root, settings=dict(execution_mode=mode), discover=True, eager=eager
        ) as provider:
            for terminal in [True] if mode == 'native' else [False, True]:
                surfaces = ['browser', 'terminal'] if terminal else ['browser']
                histories = rounds(rows, mode, terminal, eager, corpus)
                for i, ((group, channel, message), prefix) in enumerate(
                    zip(corpus, histories, strict=True), 1
                ):

                    def inspect(request):
                        # measure extends history in place; freeze the history sent on this round.
                        n = len(request['history']) // 2
                        assert n <= len(prefix) and request['prompt']
                        prompts.append(dict(request, history=list(request['history'])))
                        return fixed[prefix[n]] if n < len(prefix) else {}

                    client = Task(home)
                    token = set_session_vars(session_id=client.id, session_key=client.id, **ROUTES[channel])
                    try:
                        row = measure(client, mode, surfaces, inspect, channel, message)
                        assert ('tool_call' in row['visible']) != eager
                        assert (TOOL in row['visible']) == (eager and mode == 'independent')
                        assert row['calls'] == [*prefix, 'invalid'] and not row['writer']
                    finally:
                        clear_session_vars(token)
                        client.end()
                    assert not provider.sessions and not provider.independent
                    records.append(
                        dict(
                            exposure='direct' if eager else 'catalog',
                            mode=mode,
                            tools='mixed' if terminal else 'browser',
                            number=i,
                            group=group,
                            channel=channel,
                            steps=1 + len(prefix),
                        )
                    )
    return records, prompts


def run(python, directory, trace, output):
    root = Path(__file__).resolve().parents[1]
    with trace.open() as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 90:
        raise ValueError('expected one complete catalog run')
    records = []
    prompts = []
    for eager in (False, True):
        for mode in ('native', 'independent'):
            info, inputs = collect(root, mode, eager, rows)
            records.extend(info)
            prompts.extend(inputs)
    assert len(records) == 180
    env = {key: os.environ[key] for key in ('HOME', 'TMPDIR', 'PATH', 'LANG', 'OC_DISPOSABLE_TEST')}
    env.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false')
    child = subprocess.run(
        [python, '-IB', Path(__file__).resolve(), '--count', directory],
        input=json.dumps(prompts),
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=True,
    )
    totals = json.loads(child.stdout)
    assert len(totals) == len(prompts) and all(type(n) == int and n > 0 for n in totals)
    offset = 0
    for row in records:
        steps = row['steps']
        row['first'] = totals[offset]
        row['input_total'] = sum(totals[offset : offset + steps])
        offset += steps
    assert offset == len(totals)
    with output.open('x', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=records[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)
    for i in range(0, 180, 30):
        segment = records[i : i + 30]
        print(
            *[segment[0][k] for k in ('exposure', 'mode', 'tools')],
            *(sum(r[k] for r in segment) for k in ('steps', 'first', 'input_total')),
        )


if __name__ == '__main__':
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('isolated test home required')
    if sys.argv[1:2] == ['--count']:
        count(Path(sys.argv[2]))
    else:
        parser = argparse.ArgumentParser()
        for key in ('python', 'directory', 'trace', 'output'):
            parser.add_argument(key, type=Path)
        run(**vars(parser.parse_args()))
