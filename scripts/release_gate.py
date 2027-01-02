"""Read-only PRD 1.3.1 release check. Never installs, activates jobs or requests user data."""

import argparse
import csv
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / 'docs' / 'prd-1.3'
TASKS = {f'T{i:02}' for i in range(1, 44)}
CASES = {f'V{i:02}' for i in range(1, 45)}
ACTIVE_TASKS = TASKS | {'T46', 'T47'}
ACTIVE_CASES = CASES | {'V48', 'V49', 'V50'}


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


def evaluate(tasks, scenarios, *, current=False):
    expected_tasks = ACTIVE_TASKS if current else TASKS
    expected_cases = ACTIVE_CASES if current else CASES
    if set(tasks) != expected_tasks or set(scenarios) != expected_cases:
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


def read_active(directory, verdicts=None, *, revision=None):
    """Read the active checklist. Matrix 14 labels evidence; they are not test verdicts."""
    retired = {'V45', 'V46', 'V47'}
    backlog = (directory / '04-Backlog.md').read_text(encoding='utf-8-sig')
    tasks = checklist(
        ((item, mark == 'x') for mark, item in
         re.findall(r'^- \[([ x])\] \*\*(T\d+)\b', backlog, re.M)),
        ACTIVE_TASKS,
    )
    criteria = checklist(
        re.findall(r'^\| (V\d+) \| ([^|\n]+)\|', (directory / '05-Verifikasi.md').read_text(
            encoding='utf-8-sig'), re.M),
        ACTIVE_CASES | retired,
    )
    with (directory / '14-Matriks-Audit.csv').open(encoding='utf-8-sig', newline='') as source:
        records = checklist(
            ((row['ID'], row['Status bukti (bukan skor produk)'].strip()) for row in csv.DictReader(source)),
            ACTIVE_CASES | retired,
        )
    for case, label in records.items():
        if (not label or (case in retired) != criteria[case].strip().startswith('Ditarik:')
                or (case in retired) != (label == 'Ditarik')):
            raise ValueError('invalid evidence or withdrawal status: ' + case)
    # A worksheet or historical audit is not a run against this candidate.
    if verdicts is None:
        states = {k: 'UNASSESSED' for k in ACTIVE_CASES}
    else:
        with verdicts.open(encoding='utf-8-sig', newline='') as source:
            results = list(csv.DictReader(source))
        if revision is not None and any(row.get('revision') != revision for row in results):
            raise ValueError('candidate results must identify this exact Git revision')
        states = checklist(((r['ID'], r['status']) for r in results), ACTIVE_CASES)
        if not set(states.values()) <= {'LULUS', 'PARSIAL', 'TERHALANG', 'GAGAL', 'UNASSESSED'}:
            raise ValueError('unexpected candidate verdict')
    return dict(evaluate(tasks, states, current=True), source='active-prd', withdrawn=sorted(retired),
                audit_evidence=dict(Counter(records[k] for k in ACTIVE_CASES)),
                failed_in_audit=sorted(k for k in ACTIVE_CASES if records[k].startswith('Gagal')),
                candidate_verdicts=verdicts is not None and revision is not None, revision=revision)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prd', type=Path, help='Active PRD with checklist 04, criteria 05 and audit matrix 14')
    parser.add_argument('--archive', action='store_true', help='Read the frozen in-repository matrix')
    parser.add_argument('--results', type=Path, help='Candidate CSV with ID,status,revision (full Git SHA) for every active scenario')
    args = parser.parse_args()
    if (args.prd or args.results) and args.archive:
        parser.error('select only one checklist source')
    active_prd = DOCS.parents[1] / 'PRD-Original-Chrome'
    if args.prd or (not args.archive and active_prd.is_dir()):
        revision = None
        if args.results:
            try:
                revision = subprocess.check_output(
                    ['git', 'rev-parse', '--verify', 'HEAD'], cwd=DOCS.parents[1], text=True).strip()
            except (OSError, subprocess.CalledProcessError):
                parser.error('candidate results require a Git checkout')
        try:
            summary = read_active(args.prd or active_prd, args.results, revision=revision)
        except ValueError as error:
            parser.error(str(error))
    else:
        if args.results:
            parser.error('--results needs the active PRD')
        summary = dict(source='archive', **evaluate(*read()))
    print(json.dumps(summary, sort_keys=True))
    raise SystemExit(2 if 'hold' in (summary['G5'], summary['G6']) else 0)
