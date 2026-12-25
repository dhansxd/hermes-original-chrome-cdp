"""V09: the disposable Chrome survives loss of its task process or wire."""

import json
import multiprocessing
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import Lab, Handler, browser, server
from original_engine.task import Task, Identity
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.private_session import private_page


class Site(Handler):
    visits = 0

    def do_GET(self):
        if self.path == '/':
            Site.visits += 1
        super().do_GET()


def identity(root):
    return Identity(root, 'chat', 'task', 'local', 'Default')


def waiting(pipe, root, python, data, endpoint, url):
    lab = Lab(data, endpoint)
    try:
        with lab.task() as relay:
            task = Task(identity(root), python, relay)
            try:
                target = task.perform('open', url=url)['target']
                # Leave no subprocess behind when interrupting the worker.
                process = task.engine.proc
                with private_page(task):
                    pass
                assert process.poll() is not None and not relay.clients
                assert task.hold('waiting')
                pipe.send(target)
                pipe.recv()
            finally:
                task.stop()
    finally:
        lab.control.close()


def run(runtime):
    if 'HERMES_HOME' in os.environ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires standalone disposable home')
    with TemporaryDirectory() as folder, browser() as lab, server(Site) as url:
        initial = lab.pages()
        root = Path(folder)
        python = Distribution(runtime).python()
        ctx = multiprocessing.get_context('spawn')
        pipe, child = ctx.Pipe()
        proc = ctx.Process(target=waiting, args=(child, root, python, lab.data, lab.ws, url))
        proc.start()
        child.close()
        try:
            assert pipe.poll(40)
            previous = pipe.recv()
            proc.kill()
            proc.join(5)
            assert proc.exitcode == -9
        finally:
            pipe.close()
            if proc.is_alive():
                proc.terminate()
                proc.join(4)
        assert lab.pages() == initial | {previous} and Site.visits == 1
        with lab.task() as relay:
            task = Task(identity(root), python, relay)
            try:
                assert not task.resume('chat', 'waiting')
                for supplied, error in ((previous, 'open_site_first'), ('', 'invalid_inspection')):
                    try:
                        task.perform('inspect', target=supplied)
                    except EngineError as exc:
                        assert str(exc) == error
                    else:
                        raise AssertionError('lost target identity reused')
                assert not relay.ready and not relay.owned and task.engine.proc is None
                assert lab.pages() == initial | {previous} and Site.visits == 1
                # A separate explicit open may start a new task, never adopt the survivor.
                current = task.perform('open', url=url)['target']
                assert current != previous and previous not in relay.owned and Site.visits == 2
                assert task.hold('waiting')
                relay.wire.close()
                try:
                    task.resume('chat', 'waiting')
                except EngineError as exc:
                    assert str(exc) == 'relay_lost'
                else:
                    raise AssertionError('unexpected resume after relay loss')
                assert task.phase == 'waiting'
            finally:
                task.stop()
        assert lab.pages() == initial | {previous} and Site.visits == 2
        print(
            json.dumps(
                dict(
                    worker_killed=True,
                    old_tab_survived=True,
                    stale_resume=False,
                    blank_windows=0,
                    independent_explicit_opens=2,
                    page_requests=Site.visits,
                    disconnected_held=True,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
