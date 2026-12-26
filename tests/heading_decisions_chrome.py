"""T42/V41: in-page cookie choices in disposable Chrome, never on the owner's profile."""

import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from frame_decisions_chrome import INSTALL
from isolated_chrome import browser, server
from overlays_chrome import Site, blocked, evaluate, rules
from private_chrome import local_tls
from private_window import wait

from original_engine.distribution import Distribution
from original_engine.panel import Panel
from original_engine.preview import read_layout
from original_engine.task import Identity, Task

HEADING = """(d=>{
    const node=d.querySelector('section');
    node.removeAttribute('role');
    node.removeAttribute('aria-label');
    node.insertAdjacentHTML('afterbegin','<h2>Cookies</h2>');
    return true;
})"""


def run(runtime):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable test home required')
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as origin,
    ):
        report = {'origin': origin, 'action': 'reports.open', 'label': 'Report', 'expect': 'Report ready'}
        choice = {
            'origin': origin,
            'action': 'dialog.choose',
            'area': 'Cookies',
            'label': 'Necessary',
            'expect': 'Saved',
        }
        before = lab.pages()
        checked = []

        @contextmanager
        def page(name, path='/cookie'):
            with lab.task() as relay:
                task = Task(Identity(Path(tmp) / name, 'owner', name, 'local', 'Default'), python, relay)
                try:
                    task.perform('open', url=origin + path)
                    task.router.dialog_preferences = rules(origin)

                    def js(expr):
                        return evaluate(lab, task, expr)

                    assert js("""window.box=document.querySelector('section');
                        window.option=box?.querySelector('button');true""")
                    yield task, js
                finally:
                    task.stop()
            assert lab.pages() == before
            checked.append(name)

        def opt_in(task):
            rule = task.router.dialog_preferences[origin]['Cookies']
            rule['title_source'] = 'heading'
            return rule

        def hold(task, js):
            assert task.perform('inspect')['state']['interruption'] == 'dialog_pending'
            blocked(task, 'dialog_pending', 'act', intent=report)
            assert not task.router.decisions.pending and js('actions') == []

        with page('plain') as (task, js):
            assert js(HEADING + '(document)')
            old = task.router.dialog_preferences
            task.router.dialog_preferences = {}
            hold(task, js)
            blocked(task, 'dialog_pending', 'open', url=origin + '/changed')
            blocked(task, 'dialog_pending', 'capabilities')
            task.router.dialog_preferences = old
            hold(task, js)
            blocked(task, 'dialog_conflict', 'act', intent=choice)
            opt_in(task)
            result = task.perform('act', intent=report)
            assert result['success'] and result['decisions'] == 1
            assert js('actions') == ['cookie', 'report']
            assert not task.perform('inspect')['state'].get('interruption')

        with page('named') as (task, js):
            opt_in(task)
            hold(task, js)
            blocked(task, 'dialog_conflict', 'act', intent=choice)
            task.router.dialog_preferences = rules(origin)
            assert task.perform('act', intent=choice)['success'] and js('actions') == ['cookie']

        for name, setup in {
            'sticky': "box.style.position='sticky'",
            'role': "box.firstChild.outerHTML='<div role=heading>Cookies</div>'",
            'h6': "box.firstChild.outerHTML='<h6>Cookies</h6>'",
            'component': """const host=document.createElement('oc-notice');
              document.body.append(host);host.attachShadow({mode:'open'}).append(box);
              box.style='position:fixed;bottom:5px;right:6px;background:white'""",
            'div': """const node=document.createElement('div');
              node.style='position:fixed;bottom:6px;right:6px';node.append(...box.children);box.replaceWith(node)""",
        }.items():
            with page(name) as (task, js):
                assert js(HEADING + '(document)') and js(setup + ';true')
                hold(task, js)
                opt_in(task)
                assert task.perform('act', intent=choice)['success']
                assert task.perform('act', intent=choice)['success']
                assert js('actions') == ['cookie']

        with page('frame', '/changed') as (task, js):
            assert js(INSTALL)
            wait(
                lambda: js(
                    "!!notice.contentDocument?.querySelector('section') && !!work.contentWindow.actions"
                )
            )
            assert js("notice.style.height='320px';true")
            assert js(HEADING + '(notice.contentDocument)')
            rule = opt_in(task)
            hold(task, js)
            assert js('notice.contentWindow.actions') == []
            rule['frame'] = 'Notice'
            assert task.perform('act', intent=report)['success']
            assert js('[actions,notice.contentWindow.actions,work.contentWindow.actions]') == [
                ['report'],
                ['cookie'],
                [],
            ]

        with page('pause', '/changed') as (task, js):
            task.router.dialog_preferences = {}
            panel = Panel(task, 'owner', revoke=lambda _: None)
            ctl = panel.bind(100, 100)
            panel.view()

            def ask(action):
                return ctl.receive('owner', action, {'revision': panel.seq})

            assert ask('pause') == 'paused'
            assert js('document.body.append(document.querySelector("template").content.cloneNode(true));true')
            assert js(HEADING + '(document)')
            assert read_layout(task.engine, task.engine.target, origin) is None
            assert ask('resume') == 'reconcile' and task.phase == 'paused'
            assert js("document.querySelector('section').remove();true")
            assert ask('resume') == 'resumed' and js('actions') == []

        for name, setup in {
            'passive': 'box.querySelectorAll("button").forEach(n=>n.remove())',
            'article': "box.style.position='static'",
            'navigation': "box.firstChild.innerText='Menu'",
            'hidden': 'box.firstChild.hidden=true',
        }.items():
            with page(name) as (task, js):
                assert js(HEADING + '(document)') and js(setup + ';true')
                opt_in(task)
                assert task.perform('act', intent=report)['success'] and js('actions') == ['report']

        for name, setup in {
            'option': """option.setAttribute('aria-label','Necessary');option.innerText='Accept all';
                option.onclick=()=>{mark('wrong');box.remove();proof.innerText='Saved'}""",
            'second': "box.lastElementChild.setAttribute('aria-label','Necessary')",
            'option-ref': "option.setAttribute('aria-labelledby','out')",
            'missing-ref': "option.setAttribute('aria-labelledby','missing')",
            'duplicate-id': """box.removeAttribute('aria-label');box.setAttribute('aria-labelledby','title');
                box.insertAdjacentHTML('afterbegin','<b id=title>Cookies</b><b id=title>Other</b>')""",
            'wrong-area': "box.setAttribute('aria-labelledby','out')",
            'old-receipt': "proof.innerText='Not saved';proof.setAttribute('aria-label','Saved')",
            'title-conflict': "box.firstChild.setAttribute('aria-label','Marketing')",
            'title-many': "box.insertAdjacentHTML('beforeend','<h3>Options</h3>')",
            'title-labelled': "box.setAttribute('aria-labelledby','missing')",
            'title-cover': """const cover=document.createElement('div');const r=box.firstChild.getBoundingClientRect();
                cover.style='position:fixed;inset:0;background:white';cover.style.height=r.bottom+'px';
                document.body.append(cover)""",
        }.items():
            with page(name) as (task, js):
                if name.startswith('title-'):
                    assert js(HEADING + '(document)')
                    opt_in(task)
                assert js(setup + ';true')
                hold(task, js)

        with page('replace') as (task, js):
            assert js(HEADING + '(document)')
            opt_in(task)
            ui = task.engine.ui

            def replace(spec):
                if spec.get('press'):
                    assert js("box.setAttribute('aria-label','Cookies');true")
                return ui(spec)

            with patch.object(task.engine, 'ui', replace):
                blocked(task, 'dialog_outcome_pending', 'act', intent=report)
            assert task.router.decisions.pending and js('actions') == []

        with page('receipt') as (task, js):
            assert js("""option.onclick=()=>{mark('cookie');box.remove();proof.innerText='Not saved';
                proof.setAttribute('aria-label','Saved')};true""")
            blocked(task, 'dialog_outcome_pending', 'act', intent=report)
            blocked(task, 'dialog_outcome_pending', 'act', intent=report)
            assert task.router.decisions.pending and js('actions') == ['cookie']
            assert js("proof.innerText='Saved';true")
            assert task.perform('act', intent=report)['success']
            assert not task.router.decisions.pending and js('actions') == ['cookie', 'report']
        print(json.dumps({'cases': len(checked), 'wrong_clicks': 0, 'cleanup': True}))


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
