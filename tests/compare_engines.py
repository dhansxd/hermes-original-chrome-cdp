"""Run both official CLI entrypoints in order on the exact same relay."""
import json
import sys
import time
from pathlib import Path
from isolated_chrome import browser, server
from original_engine.harness import Harness


class HistoricalHarness(Harness):
    """The old comparison arm only, not an executor used by the plugin."""
    _entry = 'from browser_harness.run import main; raise SystemExit(main())'


def compare(harness, cli):
    with browser() as lab, server() as url:
        previous = lab.pages()
        print(lab.control.call('Browser.getVersion')['product'])
        with lab.task() as session:
            session._start()
            initial = session.initial_target
            for kind, path in ((HistoricalHarness, harness), (Harness, cli)):
                start = time.perf_counter()
                with kind(Path(path).absolute(), session) as engine:
                    ready = time.perf_counter()
                    action = engine.navigate(url)
                    navigated = time.perf_counter()
                    assert action['state']['elements'] == 1
                    assert action['target'] == initial
                    again = engine.inspect()
                    assert again == action
                    assert session.owned_pages == {initial}
                    assert lab.pages() == previous | {initial}
                    print(json.dumps(dict(engine=kind.__name__, ready_ms=round((ready-start)*1000),
                                          first_ms=round((navigated-start)*1000),
                                          warm_ms=round((time.perf_counter()-navigated)*1000),
                                          dom=True, single_target=True)), flush=True)
                assert not engine.root.exists() and engine.proc.poll() is not None
        assert lab.pages() == previous


if __name__ == '__main__':
    compare(*sys.argv[1:])
