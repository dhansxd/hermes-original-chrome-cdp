"""V38: one plugin checkout per process. Readiness and count, no website network variance."""

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from hermes_agent.compat import install

install()

from isolated_chrome import browser, TestSession
from native_host import test_host, Task
from tools.terminal_tool import set_approval_callback

READY = """assert js("document.readyState") == "complete"; print("OC_READY")"""
FIRST = """assert js("document.querySelectorAll('button,a,input').length") == 0; print("OC_COUNT")"""


def present(code, description, **kwargs):
    return 'once' if code in {"browser_exec <<'PY'\n" + c + '\nPY' for c in (READY, FIRST)} else 'deny'


def run(args):
    independent = args.mode == 'independent'
    settings = (
        dict(execution_mode=args.mode, engine_runtime=str(args.runtime.resolve())) if independent else {}
    )
    rows = []
    with (
        TemporaryDirectory() as folder,
        browser(initialized=True) as lab,
        patch.dict(os.environ, HERMES_INTERACTIVE='1'),
    ):
        home = Path(folder) / 'host'
        with test_host(home, args.source.resolve(), settings=settings) as provider:
            provider.data = lab.data
            module = sys.modules[type(provider).__module__]
            original = module.ChromeSession

            class Session(original):
                _open_seed = TestSession._open_seed
                _identity = TestSession._identity
                _recover_mac_cleanup = TestSession._recover_mac_cleanup

            def factory(data, profile, **kwargs):
                assert data == lab.data and profile == 'Default' and kwargs.get('desktop') is None
                session = Session(data, profile, **kwargs)
                session.lab = lab
                return session

            before = lab.pages()
            with patch.object(module, 'ChromeSession', factory):
                set_approval_callback(present)
                try:
                    for _ in range(args.count):
                        task = Task(home)
                        try:
                            row = []
                            for phase in ('cold', 'warm'):
                                start = time.perf_counter()
                                if independent:
                                    state = task.call('original_chrome', action='inspect')['state']
                                    assert state['ready'] == 'complete'
                                else:
                                    assert 'OC_READY' in task.run(READY)
                                ready = time.perf_counter()
                                if independent:
                                    assert (
                                        task.call('original_chrome', action='inspect')['state']['elements']
                                        == 0
                                    )
                                else:
                                    assert 'OC_COUNT' in task.run(FIRST)
                                end = time.perf_counter()
                                row.extend([round(1000 * (ready - start), 2), round(1000 * (end - start), 2)])
                            assert len(provider.sessions) == 1 and len(lab.pages() - before) == 1
                            rows.append(row)
                        finally:
                            task.end()
                        assert not provider.sessions and lab.pages() == before
                finally:
                    set_approval_callback(None)
    print(
        json.dumps(
            dict(
                n=len(rows),
                mode=args.mode,
                rows=rows,
                summary={
                    name: dict(
                        median=round(statistics.median(v), 2),
                        p95=sorted(v)[(95 * len(v) - 1) // 100],
                        sd=round(statistics.pstdev(v), 2),
                    )
                    for name, v in zip(('cold_ready', 'cold_first', 'warm_ready', 'warm_first'), zip(*rows))
                },
            )
        )
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runtime', type=Path)
    parser.add_argument('source', type=Path)
    parser.add_argument('mode', choices=['native', 'independent'])
    parser.add_argument('--count', type=int, default=30)
    run(parser.parse_args())
