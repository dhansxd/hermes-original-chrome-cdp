"""V47: ordinary Pause can return to unchanged public frames, never grant a frame view."""

import json
import os
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from frame_decisions_chrome import INSTALL
from isolated_chrome import browser, server
from overlays_chrome import Site, blocked, evaluate
from private_chrome import local_tls
from private_window import wait
from original_engine.distribution import Distribution
from original_engine.panel import Panel
from original_engine.task import Task, Identity


def run(runtime):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable test home required')
    python = Distribution(runtime).python()
    marker = secrets.token_hex(18)
    holds = 0
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as site,
        server(Site, tls=tls) as foreign,
    ):
        before = lab.pages()
        for case in ('public', 'reload', 'foreign', 'sandbox', 'nested'):
            with lab.task() as relay:
                task = Task(Identity(Path(tmp), 'chat', case, 'local', 'Default'), python, relay)

                def js(expr):
                    return evaluate(lab, task, expr)

                try:
                    target = task.perform('open', url=site + '/changed')['target']
                    assert js(INSTALL)
                    wait(
                        lambda: js(
                            '!!(work.contentWindow.actions && notice.contentDocument.querySelector("section"))'
                        )
                    )
                    assert js(
                        'work.contentWindow.history.replaceState(null,"","/changed?ref=' + marker + '");true'
                    )
                    if case in ('foreign', 'sandbox', 'nested'):
                        if case == 'foreign':
                            change = 'notice.src=' + json.dumps(foreign + '/changed')
                        elif case == 'sandbox':
                            change = 'notice.setAttribute("sandbox","");notice.src="/changed"'
                        else:
                            change = 'const n=notice.contentDocument.createElement("iframe");n.src="/changed";notice.contentDocument.body.append(n)'
                        source = 'n' if case == 'nested' else 'notice'
                        assert js(
                            '(()=>{'
                            + change
                            + ';'
                            + source
                            + '.onload=()=>window.finished=true;return true})()'
                        )
                        wait(lambda: js('window.finished===true'))
                    panel = Panel(task, 'owner', revoke=lambda _: None)
                    ctl = panel.bind(100, 100)
                    panel.view()

                    def ask(action):
                        return ctl.receive('owner', action, dict(revision=panel.seq))

                    def denied():
                        nonlocal holds
                        assert ask('resume') == 'reconcile' and task.phase == 'paused'
                        blocked(task, 'task_paused', 'inspect')
                        holds += 1

                    def hidden():
                        assert ask('preview') == 'hidden'
                        assert marker not in str(task._pause_identity)
                        assert marker not in str(ctl.receive('owner', 'status'))
                        with patch('original_engine.reading._native_ready', return_value=True):
                            assert ask('takeover') == 'reconcile' and not panel.handoff

                    assert ask('pause') == 'paused'
                    hidden()
                    denied()
                    if case in ('foreign', 'sandbox', 'nested'):
                        assert task._pause_identity is None
                        continue
                    assert js('notice.hidden=true;true')
                    if case == 'reload':
                        assert js(
                            'notice.onload=()=>window.reloaded=true;notice.contentWindow.location.reload();true'
                        )
                        wait(lambda: js('window.reloaded===true'))
                        denied()
                        continue
                    assert ask('resume') == 'resumed', 'an unchanged frame should not strand the task'
                    assert task.perform('inspect')['target'] == target
                    assert js('notice.hidden=false;true')
                    assert ask('pause') == 'paused' and task._pause_identity
                    denied()
                    assert js('notice.contentDocument.querySelector("section").remove();true')
                    hidden()
                    assert js('work.contentWindow.history.replaceState(null,"","/different");true')
                    denied()
                    assert js(
                        'work.contentWindow.history.replaceState(null,"","/changed?ref=' + marker + '");true'
                    )
                    for item in (
                        '<span aria-label="Account">Peer</span>',
                        '<input type=password>',
                        '<div role=dialog>Pending</div>',
                        '<textarea></textarea>',
                    ):
                        assert js(
                            'work.contentDocument.body.insertAdjacentHTML("beforeend",'
                            + json.dumps(item)
                            + ');true'
                        )
                        denied()
                        assert js('work.contentDocument.body.lastElementChild.remove();true')
                    assert ask('resume') == 'resumed'
                    assert task.perform('inspect')['target'] == target
                    assert js('[actions,work.contentWindow.actions,notice.contentWindow.actions]') == [
                        [],
                        [],
                        [],
                    ]
                finally:
                    task.stop()
            assert lab.pages() == before
        assert lab.pages() == before
    assert holds == 12, holds
    print(json.dumps(dict(held=holds, resumed=2, unsupported=3, previews=0, read_actions=0, cleanup=True)))


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
