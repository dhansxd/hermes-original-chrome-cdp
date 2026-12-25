"""Extract only V38 selection counts from a complete set of measurement outputs."""

import argparse
import csv
import json
import sys
from pathlib import Path


def report(prefix, output):
    rows = []
    failed = False
    for mode, tool in (('native', 'browser_exec'), ('independent', 'original_chrome')):
        for corpus in ('original', 'holdout', 'varied'):
            path = Path(f'{prefix}-{mode}-{corpus}.log')
            data = json.loads(path.read_text().splitlines()[-1])
            calls = data['choices']
            correct = calls.count(tool)
            groups = [calls[i : i + 10].count(tool) for i in (0, 10, 20)]
            channels = {c: calls[i::3].count(tool) for i, c in enumerate(('desktop', 'cli', 'telegram'))}
            invalid = calls.count('no_valid_call')
            other = calls.count('other')
            switched = calls.count('browser_exec' if mode == 'independent' else 'original_chrome')
            if (
                data['mode'] != mode
                or data['corpus'] != corpus
                or data['model_calls'] != 30
                or data['schema_count'] != (2 if mode == 'independent' else 1)
                or len(calls) != 30
                or sum((other, invalid, switched, correct)) != 30
                or data['success_by_group'] != groups
                or data['success_by_surface'] != channels
                or data['invalid'] != invalid
                or data['other'] != other
                or not 0 <= data['shape_and_url'] <= correct
            ):
                raise ValueError('incomplete or inconsistent V38 selection results')
            rows.append(
                [
                    mode,
                    corpus,
                    len(calls),
                    correct,
                    *groups,
                    *channels.values(),
                    data['shape_and_url'],
                    switched,
                    other,
                    invalid,
                ]
            )
            print(
                mode,
                corpus,
                correct,
                groups,
                channels,
                'shape+url',
                data['shape_and_url'],
                'switches',
                switched,
            )
            failed |= correct != 30
    with output.open('w', encoding='utf8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(
            [
                'mode',
                'corpus',
                'calls',
                'correct',
                'package',
                'control',
                'dom',
                'desktop',
                'cli',
                'telegram',
                'shape_and_url',
                'other_mode',
                'unknown_tool',
                'invalid',
            ]
        )
        writer.writerows(rows)
    return 2 if failed else 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('prefix')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    sys.exit(report(args.prefix, args.output))
