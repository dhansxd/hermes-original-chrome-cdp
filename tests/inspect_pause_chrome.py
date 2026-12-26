"""V44: pause after a real inspect or capabilities dispatch but before collecting its reply."""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from handoff_chrome import Site
from isolated_chrome import browser, server
from overlays_chrome import blocked, evaluate
from private_chrome import local_tls

from original_engine.distribution import Distribution
from original_engine.panel import Panel
from original_engine.task import Identity, Task


def exercise(case, lab, task, site, pool):
    other = task.perform('open', url=site + '/anonymous')['target']
    target = task.perform('new_tab', url=site + '/main')['target']
    panel = Panel(task, 'owner', revoke=lambda _: None)
    ctl = panel.bind(100, 100)
    panel.view()

    def ask(action, **extra):
        return ctl.receive('owner', action, dict(revision=panel.seq, **extra))

    assert ask('select', slot=panel.slots[other]) == 'selected'
    sent, release = Event(), Event()
    client = task.engine.fixed
    receive = client.communicate

    def delayed(*args, **kwargs):
        sent.set()
        assert release.wait(8)
        return receive(*args, **kwargs)

    operation = 'capabilities' if case.startswith('capabilities') else 'inspect'
    changed = case in ('changed', 'capabilities_changed')
    requested = {'changed': target, 'other': other}.get(case)
    with (
        patch.object(client, 'communicate', delayed),
        patch.object(client, 'send', wraps=client.send) as send,
    ):
        future = pool.submit(task.perform, operation, target=requested)
        try:
            assert sent.wait(3)
            assert ask('pause') == 'paused' and not future.done()
            assert not panel.view()['may_take'] and ask('preview') == 'hidden'
            assert ask('takeover') == 'reconcile'
            assert ask('resume') == 'reconcile' and task.phase == 'paused'
            blocked(task, 'task_paused', 'inspect')
            if changed:
                assert evaluate(lab, task, "document.querySelector('p').textContent='peer';true")
        finally:
            release.set()
        result = future.result(timeout=5)
        if operation == 'capabilities':
            assert result['status'] == 'available' and task.engine.target == target
        else:
            assert result['target'] == (requested or target)
        assert send.call_count == 1
    if case == 'other':
        assert not task._pause_identity and ask('resume') == 'reconcile'
        assert not panel.view()['connected'] and task.phase == 'paused'
        return
    if changed:
        assert ask('resume') == 'reconcile' and task.phase == 'paused'
        blocked(task, 'task_paused', 'inspect')
        assert evaluate(
            lab,
            task,
            "document.querySelector('p').textContent=" + json.dumps(Site.marker) + ';true',
        )
    resume = {'revision': panel.seq}
    assert ctl.receive('owner', 'resume', resume) == 'resumed', case
    assert ctl.receive('owner', 'resume', resume) == 'stale'
    assert task.phase == 'active' and not task._pause_identity
    assert task.perform('inspect')['target'] == target


def run(runtime):
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires disposable host')
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as site,
        ThreadPoolExecutor(1) as pool,
    ):
        before = lab.pages()
        for case in ('same', 'changed', 'other', 'capabilities', 'capabilities_changed'):
            with lab.task() as relay:
                task = Task(Identity(Path(tmp), 'session', case, 'local', 'Default'), python, relay)
                try:
                    exercise(case, lab, task, site, pool)
                finally:
                    task.stop()
            assert lab.pages() == before
    print(
        json.dumps(
            {'in_flight': 5, 'resumed': 4, 'mismatched': 2, 'switched': 1, 'repeat_sends': 0, 'cleanup': True}
        )
    )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
