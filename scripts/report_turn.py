"""V38: audit full-turn selection without merging it with synthetic prompt runs."""

import argparse
import csv
import json
from pathlib import Path

if __package__:
    from .report_visible import METRICS, SERIES, reduced
else:
    from report_visible import METRICS, SERIES, reduced


def audited(row, mode, mixed, number):
    base = reduced(row, mode, mixed, number)
    calls = row['calls']
    usage = row['flagship']
    if (
        'other_writer' not in row
        or row['notice'] is not False
        or row['in_messages'] is not False
        or len(usage) != len(calls)
        or not 1 <= len(usage) <= 3
        or not all(
            type(size) is int
            and size > 0
            and (tokens is None or type(tokens) is int and tokens > 0)
            and type(count) is int
            and count >= 0
            and type(truncated) is bool
            for size, tokens, count, truncated in usage
        )
        or any(count != 1 and name != 'invalid' for (_, _, count, _), name in zip(usage, calls, strict=True))
    ):
        raise ValueError('Incomplete or mixed Flagship measurement')
    limit = row.get('search_limit')
    legacy = int(row['writer'])
    if limit is not None:
        if (
            type(limit) is not int
            or not 1 <= limit <= 25
            or mode != 'independent'
            or 'tool_search' not in calls[:-1]
            or row['original_calls'] != calls[: calls.index('tool_search') + 1]
        ):
            raise ValueError('Unexpected optional catalog parameter')
        legacy = 0
    elif 'original_calls' in row or 'search_limit' in row:
        raise ValueError('Missing limit')
    tokens = [item[1] for item in usage]
    return [
        *base,
        limit,
        legacy,
        len(usage),
        sum(u[0] for u in usage),
        None if None in tokens else sum(tokens),
        sum(u[3] for u in usage),
    ]


def report(prefix, output):
    rows = []
    for mode in ('native', 'independent'):
        data = [
            json.loads(line)
            for line in Path(f'{prefix}-{mode}.log').read_text().splitlines()
            if line.startswith('{"mode":')
        ]
        groups = [mixed for name, mixed in SERIES if name == mode]
        if len(data) != 30 * len(groups):
            raise ValueError(f'Incomplete or repeated run: {mode}')
        for i, mixed in enumerate(groups):
            block = [audited(row, mode, mixed, j + 1) for j, row in enumerate(data[30 * i : 30 * i + 30])]
            rows.extend(block)
    columns = [
        'mode',
        'tools',
        'number',
        'group',
        'channel',
        'proposals',
        'envelope',
        *METRICS,
        'other_writer',
        'search_limit',
        'legacy_writer',
        'requests',
        'body_bytes',
        'reported_tokens',
        'length_stops',
    ]
    with output.open('x', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(columns)
        writer.writerows(rows)
    for i in range(0, len(rows), 30):
        block = rows[i : i + 30]
        print(
            *block[0][:2],
            {
                k: (sum(vals) if None not in vals else None)
                for k, vals in zip(columns, zip(*block, strict=True), strict=True)
                if k in (*METRICS, *columns[-5:])
            },
            'other',
            sum(r[12] != '-' for r in block),
        )
    return all(row[7] and row[12] == '-' for row in rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prefix', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    raise SystemExit(0 if report(args.prefix, args.output) else 2)
