"""V38: 10 intents x 5 origins (2 each), one cold, three warm documents."""

import json
from statistics import median
import sys
from pathlib import Path
from contextlib import ExitStack
from tempfile import TemporaryDirectory
from catalog_chrome import Report
from isolated_chrome import browser, server
from original_engine.task import Identity, Task
from original_engine.distribution import Distribution


def run(runtime):
    with browser() as lab, TemporaryDirectory() as root, ExitStack() as stack:
        sites = [stack.enter_context(server(Report)) for _ in range(5)]
        python = Distribution(runtime).python()
        rows = []
        for trial in range(4):
            with lab.task() as relay:
                task = Task(
                    Identity(Path(root), 'chat', 'round-' + str(trial), 'local', 'Default'), python, relay
                )
                try:
                    query = task.engine.ui

                    def measured(spec):
                        # DOM enumerates all controls on resolve/act without a locator, plus the
                        # mandatory final cardinality check on a learned act.
                        if spec['mode'] == 'act' or (spec['mode'] == 'resolve' and not spec.get('locator')):
                            counts['broad'] += 1
                        counts['all'] += 1
                        return query(spec)

                    task.engine.ui = measured
                    for origin in sites:
                        for path in ('weekly', 'monthly'):
                            counts = dict(broad=0, all=0)
                            task.perform('open', url=origin + '/' + path)
                            counts = dict(broad=0, all=0)
                            intent = dict(
                                origin=origin, action='reports.' + path, label='Report', expect='Report ready'
                            )
                            result = task.perform('act', intent=intent)
                            assert result['success'] and result['status'] == 'verified', result
                            rows.append(
                                dict(
                                    trial=trial,
                                    route=result['route'],
                                    counts=counts,
                                    output_bytes=len(json.dumps(result).encode()),
                                )
                            )
                finally:
                    task.stop()
        for phase, items in [('cold', rows[:10]), ('warm', rows[10:])]:
            print(
                json.dumps(
                    dict(
                        phase=phase,
                        total=len(items),
                        learned=sum(r['route'] == 'learned' for r in items),
                        broad=[r['counts']['broad'] for r in items],
                        ui=[r['counts']['all'] for r in items],
                        median_ui=median(r['counts']['all'] for r in items),
                        total_ui=sum(r['counts']['all'] for r in items),
                        output_bytes=sum(r['output_bytes'] for r in items),
                        model_calls=0,
                    )
                )
            )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
