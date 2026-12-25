"""V38: validate and reduce the local reversible draft trials. No raw logs or identifiers."""

import argparse
import csv
import json
import math
import statistics
from pathlib import Path
import sys


SOURCES = ('github-b445451', 'installed-f923cc99', 'measure-e2f6220', 'native', 'independent')
FIELDS = ('ready', 'first', 'read', 'save')


def load(path, mode):
    data = json.loads(path.read_text().splitlines()[-1])
    count = data['n']
    if (
        not isinstance(count, int)
        or count < 30
        or data['mode'] != mode
        or data['model_calls'] != 0
        or data['posts'] != data['rollbacks']
        or data['posts'] != 2 * count
    ):
        raise ValueError('incomplete trial')
    rows = data['rows']
    if [(r['sample'], r['phase']) for r in rows] != [
        (i, p) for i in range(1, count + 1) for p in ('cold', 'warm')
    ]:
        raise ValueError('unpaired measurements')
    for row in rows:
        if (
            row['tabs'] != 1
            or row['windows'] != 1
            or any(not math.isfinite(row[f]) or row[f] <= 0 for f in FIELDS)
            or abs(row['ready'] + row['read'] - row['first']) > 0.011
        ):
            raise ValueError('invalid measurement')
    return rows


def stats(values):
    data = sorted(values)
    return (statistics.median(data), data[math.ceil(len(data) * 0.95) - 1], statistics.pstdev(data))


def run(prefix, output):
    rows = {}
    summary = {}
    for label in SOURCES:
        mode = 'independent' if label in ('measure-e2f6220', 'independent') else 'native'
        entries = load(Path(prefix + '-' + label + '.log'), mode)
        rows[label] = entries
        summary[label] = {}
        for phase in ('cold', 'warm'):
            by_phase = [e for e in entries if e['phase'] == phase]
            series = {f: stats([e[f] for e in by_phase]) for f in FIELDS}
            summary[label][phase] = series
            print(
                '|',
                label,
                '|',
                phase,
                '|',
                ' | '.join(' / '.join(f'{v:.2f}' for v in series[f]) for f in FIELDS),
                '|',
            )
    if len({len(items) for items in rows.values()}) != 1:
        raise ValueError('different sample sizes')
    with output.open('w', encoding='utf8', newline='') as stream:
        out = csv.writer(stream, lineterminator='\n')
        out.writerow(['revision', 'sample', 'phase', *(k + '_ms' for k in FIELDS), 'windows', 'tabs'])
        for name, entries in rows.items():
            for row in entries:
                out.writerow([name] + [row[k] for k in ('sample', 'phase', *FIELDS, 'windows', 'tabs')])
    failed = False
    for candidate in ('native', 'independent'):
        for base in SOURCES[:2]:
            for metric in ('ready', 'first'):
                ratio = summary[candidate]['warm'][metric][1] / summary[base]['warm'][metric][1]
                print(candidate, base, metric, 'p95', f'{100 * ratio:.2f}%')
                failed |= ratio > 1.15
    return 2 if failed else 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('prefix')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    sys.exit(run(args.prefix, args.output))
