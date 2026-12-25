"""Adversarial lifecycle checks with disposable, same-profile Chrome windows."""
import json
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from isolated_chrome import browser, server
from original_engine.harness import EngineError, Harness


def fails(status, function, *args):
    try:
        function(*args)
    except EngineError as error:
        assert str(error) == status, str(error)
        return
    raise AssertionError('unexpected success: ' + status)


def run(python):
    with browser() as lab, ExitStack() as stack:
        urls = [stack.enter_context(server()) for _ in range(5)]
        original = lab.pages()
        with lab.task() as peer, Harness(python, peer) as other:
            first = other.navigate(urls[0])
            with lab.task() as task, Harness(python, task) as engine:
                assert other.root != engine.root and other.proc.pid != engine.proc.pid
                tabs = [engine.navigate(url, new=bool(i))['target'] for i, url in enumerate(urls)]
                assert all(engine.inspect(t)['state']['elements'] == 1 for t in tabs)
                assert engine.inspect(tabs[1])['target'] == tabs[1]
                assert set(tabs) == task.owned_pages and len(set(tabs)) == 5
                windows = {lab.control.call('Browser.getWindowForTarget', {'targetId': t})['windowId']
                           for t in tabs}
                assert len(windows) == 1, len(windows)
                assert lab.pages() == original | set(tabs) | {other.target}
                fails('target_lost', engine.inspect, other.target)
                fails('target_lost', other.inspect, tabs[0])
                lab.control.call('Target.closeTarget', dict(targetId=tabs[1]))
                deadline = time.monotonic() + 3
                while tabs[1] in lab.pages() and time.monotonic() < deadline:
                    time.sleep(.01)
                fails('target_lost', engine.inspect)
                assert lab.pages() == original | (set(tabs) - {tabs[1]}) | {other.target}
                task.wire.close()
                fails('relay_lost', engine.inspect)
                assert other.inspect() == first
            assert engine.proc.poll() is not None and not engine.root.exists()
            assert lab.pages() == original | {other.target}
            with lab.task() as another, Harness(python, another) as engine:
                engine.navigate(urls[2])
                engine.proc.kill()
                engine.proc.wait()
                fails('engine_lost', engine.inspect)
            assert other.inspect() == first and other.proc.poll() is None
        assert lab.pages() == original and other.proc.poll() is not None
        print(json.dumps(dict(tasks=3, concurrent=2, primary_windows=1, tabs=5,
                              peer_preserved=True, lost_target=True, relay_drop=True,
                              no_respawn=True, residual_targets=0)))


if __name__ == '__main__':
    run(Path(sys.argv[1]).absolute())
