"""Exercise warm fixed requests, private release, and failed client ownership in a real browser."""

import json
import sys
import tempfile
from pathlib import Path
from isolated_chrome import browser, server
from original_engine.task import Task, Identity
from original_engine.harness import EngineError
from original_engine.private_session import private_page
from original_engine.distribution import Distribution


def run(runtime):
    python = Distribution(runtime).python()
    with tempfile.TemporaryDirectory() as tmp, browser() as lab, server() as origin:
        before = lab.pages()

        def start(name, relay):
            return Task(Identity(Path(tmp), name, name, 'local', 'Default'), python, relay)

        with lab.task() as a, lab.task() as b:
            task = start('a', a)
            other = start('b', b)
            try:
                first = task.perform('open', url=origin)
                second = other.perform('open', url=origin)
                main = task.engine.fixed.process
                peer = other.engine.fixed.process
                assert main.pid != peer.pid and first['target'] != second['target']
                for _ in range(10):
                    assert task.perform('inspect') == first
                    assert task.engine.fixed.process is main
                    assert other.perform('inspect') == second
                    assert other.engine.fixed.process is peer
                assert first['target'] == task.engine.target
                with private_page(task):
                    assert main.poll() is not None and not a.clients
                    assert other.perform('inspect') == second and peer.poll() is None
                assert task.engine.fixed is None
                assert task.perform('inspect') == first
                replacement = task.engine.fixed.process
                assert replacement is not main
                replacement.kill()
                replacement.wait(3)
                try:
                    task.perform('open', url=origin)
                except EngineError as exc:
                    assert str(exc) == 'engine_lost', str(exc)
                else:
                    raise AssertionError('unexpected relaunch')
                assert task.phase == 'unconfirmed' and task.engine.fixed.process is replacement
                assert other.perform('inspect') == second and other.engine.fixed.process is peer
            finally:
                task.stop()
                other.stop()
            assert main.poll() is not None and peer.poll() is not None
        assert lab.pages() == before
        print(
            json.dumps(dict(workers=2, warm_calls=20, private_retired=True, killed_held=True, cleanup=True))
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
