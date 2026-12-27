"""Read-only PRD 1.3.1 release check. Never installs, activates jobs or requests user data."""

import json
import re
from collections import Counter
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / 'docs' / 'prd-1.3'
TASKS = {f'T{i:02}' for i in range(1, 44)}
CASES = {f'V{i:02}' for i in range(1, 45)}


def checklist(entries, expected):
    result = {}
    for row in entries:
        item, state = row
        if item in result:
            raise ValueError('duplicate identifier')
        result[item] = state
    if set(result) != expected:
        raise ValueError('missing or unexpected identifier')
    return result


def read(directory=DOCS):
    tasks = checklist(
        (
            (k, v == 'x')
            for v, k in re.findall(
                r'^- \[([ x])\] \*\*(T\d+)\*\*', (directory / 'STATUS.md').read_text(), re.M
            )
        ),
        TASKS,
    )
    scenarios = checklist(
        re.findall(
            r'^\| (V\d+) \| (LULUS|PARSIAL|TERHALANG|GAGAL) \| [^\n]+',
            (directory / 'VERIFICATION.md').read_text(),
            re.M,
        ),
        CASES,
    )
    return tasks, scenarios


def evaluate(tasks, scenarios):
    if set(tasks) != TASKS or set(scenarios) != CASES:
        raise ValueError('missing or unexpected identifier')
    open_tasks = sorted(k for k, v in tasks.items() if not v)
    # V40 includes post-activation observation; never use it to justify activating in the first place.
    gaps = sorted(k for k, v in scenarios.items() if v != 'LULUS' and k != 'V40')
    blocked = bool(gaps or set(open_tasks) - {'T41'})
    return dict(
        tasks_checked=len(tasks) - len(open_tasks),
        tasks_total=len(tasks),
        pending=open_tasks,
        scenarios=dict(Counter(scenarios.values())),
        scenarios_total=len(scenarios),
        G5='hold' if blocked else 'requires_review',
        G6='hold' if blocked or 'T41' in open_tasks or scenarios['V40'] != 'LULUS' else 'requires_review',
    )


if __name__ == '__main__':
    summary = evaluate(*read())
    print(json.dumps(summary, sort_keys=True))
    raise SystemExit(2 if 'hold' in (summary['G5'], summary['G6']) else 0)
