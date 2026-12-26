"""Reduce local Main conversation checks. No model text, session IDs or browser data."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

HOSTS = {'main': 'H1', 'main-new': 'H2', 'main-frozen': 'H3', 'release': 'H4'}
CHANNELS = ('cli', 'desktop', 'telegram')
READS = ('tool_search', 'tool_describe')
NAMES = (*READS, 'browser_exec', 'original_chrome', 'tool_call', 'terminal', 'invalid', 'other')
FIELDS = (
    'host',
    'source',
    'exposure',
    'mode',
    'tools',
    'channel',
    'proposals',
    'route',
    'requests',
    'verified',
    'cleanup',
)


def expected(mode, eager, fixed):
    for mixed in [True] if mode == 'native' else [False, True]:
        for channel in CHANNELS:
            if fixed and mode == 'independent' and not eager:
                yield mixed, channel, 'bridge'
                yield mixed, channel, 'host_routed'
            else:
                yield mixed, channel, 'direct' if fixed else None


def reduce_case(data, mode, eager, mixed, channel, fixed_route):
    fixed = fixed_route is not None
    ok = data.get('verified')
    route, calls = data.get('route'), data.get('proposals')
    if (
        set(data)
        != {
            'mode',
            'channel',
            'mixed',
            'eager',
            'fixed',
            'route',
            'proposals',
            'verified',
            'requests',
            'cleanup',
        }
        or data['mode'] != mode
        or data['mixed'] is not mixed
        or data['channel'] != channel
        or data['fixed'] is not fixed
        or data['eager'] is not eager
        or data['cleanup'] is not True
        or type(ok) is not bool
        or not isinstance(calls, list)
        or not 1 <= len(calls) <= 3
        or not all(c in NAMES for c in calls)
        or type(data['requests']) is not int
        or data['requests'] != len(calls) + int(ok)
    ):
        raise ValueError('Unexpected conversation evidence')
    catalog = mode == 'independent' and not eager
    if len(calls) > 1 and (not catalog or len(set(calls[:-1]) & set(READS)) != len(calls) - 1):
        raise ValueError('Unreviewed intermediate step')
    paths = (
        {'tool_call': 'bridge', 'original_chrome': 'host_routed'}
        if catalog
        else {'original_chrome' if mode == 'independent' else 'browser_exec': 'direct'}
    )
    if ok and (calls[-1] not in paths or route != paths[calls[-1]]):
        raise ValueError('No matching navigation path')
    if not ok and route is not None:
        raise ValueError('Rejected proposal with route')
    if fixed and (not ok or route != fixed_route or calls[:-1] != (list(READS) if route == 'bridge' else [])):
        raise ValueError('Incomplete fixed control')
    return (
        mode,
        'mixed' if mixed else 'browser',
        channel,
        '/'.join(calls),
        route or '-',
        data['requests'],
        int(ok),
        1,
    )


def series(path, mode, eager, fixed):
    raw = path.read_text()
    if any(x in raw for x in ('Exception in thread', 'unraisable', 'Bad file descriptor', 'Traceback')):
        raise ValueError('Background or main thread failure')
    data = [json.loads(line) for line in raw.splitlines() if line.startswith('{"mode":')]
    return [
        reduce_case(row, mode, eager, *spec)
        for row, spec in zip(data, expected(mode, eager, fixed), strict=True)
    ]


def report(prefix, output):
    results = []
    for host, pin in HOSTS.items():
        for model in ('control', 'qwen', 'qwen4b') if pin == 'H3' else ('control',):
            for style in ('catalog', 'direct'):
                checked = []
                for mode in ('native', 'independent'):
                    path = Path(f'{prefix}-{host}-{model}-{style}-{mode}.log')
                    checked.extend(series(path, mode, style == 'direct', model == 'control'))
                print(pin, model, style, 'paths', dict(Counter(r[4] for r in checked)), 'total', len(checked))
                results.extend((pin, model, style, *row) for row in checked)
    with output.open('x', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(FIELDS)
        writer.writerows(results)
    return all(row[-2] for row in results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prefix', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    raise SystemExit(0 if report(args.prefix, args.output) else 2)
