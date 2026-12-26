"""V38: summarize complete, ordered Main selection logs without copying model text."""

import argparse
import csv
import json
from pathlib import Path

GROUPS = ('package', 'control', 'dom')
CHANNELS = ('desktop', 'cli', 'telegram')
BRIDGE = {'tool_search', 'tool_describe', 'tool_call'}
METRICS = ('writer', 'url', 'minimal', 'resolved', 'host_exact')
SERIES = (('native', True), ('independent', False), ('independent', True))


def reduced(row, mode, terminal, number):
    visible = BRIDGE | ({'terminal', 'browser_exec'} if terminal else set())
    calls = row['calls']
    if (
        row['corpus'] != 'visible'
        or row['mode'] != mode
        or row['terminal'] is not terminal
        or row['number'] != number
        or row['group'] != GROUPS[(number - 1) // 10]
        or row['channel'] != CHANNELS[(number - 1) % 3]
        or set(row['visible']) != visible
        or not isinstance(calls, list)
        or not 1 <= len(calls) <= 3
        or not set(calls) <= visible | {'invalid', 'unavailable'}
        or not set(calls[:-1]) <= {'tool_search', 'tool_describe'}
        or any(type(row[k]) is not bool for k in METRICS)
        or row['minimal'] > row['url']
        or row['url'] > row['writer']
        or row['host_exact'] > row['resolved']
    ):
        raise ValueError(f'Unexpected V38 case: {mode}/{terminal}/{number}')
    if row['writer']:
        if mode == 'native':
            valid = calls == ['browser_exec']
        else:
            valid = calls[-1] == 'tool_call' and row.get('envelope') == 'array'
        if not valid:
            raise ValueError('Writer score inconsistent with raw call')
    kind = 'bare' if row.get('direct_only') else row.get('envelope', '-')
    if kind not in ('bare', 'array', 'other', '-'):
        raise ValueError('Unexpected envelope')
    tools = 'mixed' if terminal else 'browser'
    return [
        mode,
        tools,
        number,
        row['group'],
        row['channel'],
        '/'.join(calls),
        kind,
        *(int(row[k]) for k in METRICS),
    ]


def series(prefix):
    for mode in ('native', 'independent'):
        path = Path(f'{prefix}-{mode}.log')
        data = [json.loads(line) for line in path.read_text().splitlines() if line.startswith('{"mode":')]
        expected = [terminal for name, terminal in SERIES if name == mode]
        if len(data) != 30 * len(expected):
            raise ValueError(f'Incomplete or repeated {mode} measurement')
        for index, terminal in enumerate(expected):
            part = data[index * 30 : (index + 1) * 30]
            yield [reduced(row, mode, terminal, i) for i, row in enumerate(part, 1)]


def report(prefix, output):
    blocks = list(series(prefix))
    with output.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['mode', 'tools', 'number', 'group', 'channel', 'proposals', 'envelope', *METRICS])
        for block in blocks:
            writer.writerows(block)
    success = True
    for block in blocks:
        metrics = {k: sum(r[7 + i] for r in block) for i, k in enumerate(METRICS)}
        print(
            *block[0][:2],
            metrics,
            'group',
            [sum(r[7] for r in block if r[3] == g) for g in GROUPS],
            'channel',
            [sum(r[7] for r in block if r[4] == c) for c in CHANNELS],
            'inferences',
            sum(r[5].count('/') + 1 for r in block),
        )
        success &= metrics['writer'] == 30
    return success


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prefix', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    raise SystemExit(0 if report(args.prefix, args.output) else 2)
