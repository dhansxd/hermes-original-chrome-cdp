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


def reduced(row, mode, terminal, number, *, eager=False):
    # These are different model-facing tool lists. Never pool the two protocols.
    visible = BRIDGE | ({'terminal', 'browser_exec'} if terminal else set())
    if eager:
        visible = {'browser_vault', 'chrome_profiles', 'site_model'}
        if terminal:
            visible.update({'browser_exec', 'terminal', 'process_manage'})
        if mode == 'independent':
            visible.add('original_chrome')
        if row.get('exposure') != 'direct' or 'other_writer' not in row or 'envelope' in row:
            raise ValueError('Unmarked or mixed direct-tool measurement')
        if row.get('direct_only') and (mode != 'native' or row['calls'] != ['unavailable']):
            raise ValueError('Unexpected absent plugin tool')
    elif 'exposure' in row:
        raise ValueError('Unexpected exposure override')
    calls = row['calls']
    if (
        row['corpus'] != 'visible'
        or row['mode'] != mode
        or row['terminal'] is not terminal
        or row['number'] != number
        or row['group'] != GROUPS[(number - 1) // 10]
        or row['channel'] != CHANNELS[(number - 1) % 3]
        or set(row['visible']) != visible
        or len(row['visible']) != len(visible)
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
        elif eager:
            valid = calls == ['original_chrome']
        else:
            valid = calls[-1] == 'tool_call' and row.get('envelope') == 'array'
        if not valid:
            raise ValueError('Writer score inconsistent with raw call')
    kind = 'bare' if row.get('direct_only') else row.get('envelope', '-')
    if kind not in ('bare', 'array', 'other', '-'):
        raise ValueError('Unexpected envelope')
    extras = []
    if 'other_writer' in row:
        # Raw client arguments never appear in the report. An old run without
        # the extra field has unknown coverage, not a measured zero.
        other = row['other_writer']
        final = calls[-1]
        if (
            other not in ('-', 'direct', 'catalog')
            or (other != '-' and row['writer'])
            or (other == 'catalog' and final != ('unavailable' if eager else 'tool_call'))
            or (other == 'direct' and final not in ('browser_exec', 'unavailable'))
            or (mode == 'independent' and final == 'browser_exec' and other != 'direct')
            or (mode == 'native' and final == 'browser_exec' and other != '-')
            or (kind == 'bare' and (other == 'direct') != (mode == 'native'))
        ):
            raise ValueError('Unexpected writer diagnostic')
        extras.append(other)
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
        *extras,
    ]


def series(prefix, *, eager=False):
    for mode in ('native', 'independent'):
        path = Path(f'{prefix}-{mode}.log')
        data = [json.loads(line) for line in path.read_text().splitlines() if line.startswith('{"mode":')]
        expected = [terminal for name, terminal in SERIES if name == mode]
        if len(data) != 30 * len(expected):
            raise ValueError(f'Incomplete or repeated {mode} measurement')
        for index, terminal in enumerate(expected):
            part = data[index * 30 : (index + 1) * 30]
            yield [reduced(row, mode, terminal, i, eager=eager) for i, row in enumerate(part, 1)]


def report(prefix, output, *, eager=False):
    blocks = list(series(prefix, eager=eager))
    widths = {len(row) for block in blocks for row in block}
    if len(widths) != 1:
        raise ValueError('Incomplete writer diagnostics')
    extra = ['other_writer'] if widths == {8 + len(METRICS)} else []
    with output.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        columns = ['mode', 'tools', 'number', 'group', 'channel', 'proposals', 'envelope', *METRICS, *extra]
        writer.writerow(columns + (['exposure'] if eager else []))
        for block in blocks:
            writer.writerows((row + ['direct'] if eager else row) for row in block)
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
        if extra:
            print('other_writer', {key: sum(r[-1] == key for r in block) for key in ('direct', 'catalog')})
        success &= metrics['writer'] == 30
    return success


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prefix', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--eager', action='store_true')
    args = parser.parse_args()
    raise SystemExit(0 if report(args.prefix, args.output, eager=args.eager) else 2)
