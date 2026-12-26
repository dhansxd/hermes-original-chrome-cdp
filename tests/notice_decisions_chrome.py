"""T42/V41: unlabelled consent banners, actual in-page decisions in disposable Chrome."""

import json
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from frame_decisions_chrome import INSTALL
from isolated_chrome import browser, server
from overlays_chrome import Site, blocked, evaluate
from private_chrome import local_tls
from private_window import wait

from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.panel import Panel
from original_engine.preview import read_layout
from original_engine.private_session import prompt
from original_engine.task import Identity, Task

TEXT = 'Situs ini menggunakan kuki.'
NOTICE = """(d=>{
    const box=d.querySelector('section');
    box.removeAttribute('role');
    box.removeAttribute('aria-label');
    box.insertAdjacentHTML('afterbegin','<p>Situs ini menggunakan kuki.</p>');
    box.lastElementChild.innerText='Terima semua';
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
            'area': TEXT,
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

                    def js(expr):
                        return evaluate(lab, task, expr)

                    if path == '/cookie':
                        assert js(NOTICE + '(document)')
                        assert js("""window.box=document.querySelector('section');
                          window.sentence=box.firstElementChild;
                          window.option=box.querySelector('button');true""")
                    yield task, js
                finally:
                    task.stop()
            assert lab.pages() == before
            checked.append(name)

        def policy(task, **changes):
            rule = {'button': 'Necessary', 'expect': 'Saved', 'title_source': 'notice', **changes}
            task.router.dialog_preferences = {origin: {TEXT: rule}}
            return rule

        def held(task, js):
            state = task.perform('inspect')['state']
            assert TEXT not in json.dumps(state)
            blocked(task, 'dialog_pending', 'act', intent=report)
            assert state.get('interruption') == 'dialog_pending'
            assert not task.router.decisions.pending and js('actions') == []
            assert not task.router.catalog.list(origin)

        with page('plain') as (task, js):
            held(task, js)
            blocked(task, 'dialog_pending', 'new_tab', url=origin + '/changed')
            blocked(task, 'dialog_pending', 'capabilities')
            for source in ('heading', None):
                rule = policy(task, title_source=source)
                if source is None:
                    del rule['title_source']
                held(task, js)
                blocked(task, 'dialog_conflict', 'act', intent=choice)
            policy(task)
            result = task.perform('act', intent=report)
            assert result['success'] and result['decisions'] == 1
            assert js('actions') == ['cookie', 'report'] and TEXT not in json.dumps(result)
            assert not task.perform('inspect')['state'].get('interruption')

        for name, setup in {
            'sticky': "box.style.position='sticky'",
            'component': """const host=document.createElement('oc-consent');
               document.body.append(host);host.attachShadow({mode:'open'}).append(box);
               box.style='position:fixed;bottom:5px;right:6px;background:white'""",
            'span': "sentence.outerHTML='<span>'+sentence.innerText+'</span>'",
            'bare': 'sentence.replaceWith(sentence.firstChild)',
            'single': 'box.lastElementChild.remove()',
        }.items():
            with page(name) as (task, js):
                assert js(setup + ';true')
                held(task, js)
                policy(task)
                assert task.perform('act', intent=choice)['success']
                assert task.perform('act', intent=choice)['success']
                assert js('actions') == ['cookie']

        with page('frame', '/changed') as (task, js):
            assert js(INSTALL)
            wait(lambda: js("!!notice.contentDocument?.querySelector('section') && !!work.contentWindow.actions"))
            assert js("notice.style.height='325px';true")
            assert js(NOTICE + '(notice.contentDocument)')
            rule = policy(task)
            held(task, js)
            blocked(task, 'dialog_pending', 'act', intent=dict(report, frame='Work'))
            rule['frame'] = 'Notice'
            assert task.perform('act', intent=report)['success']
            assert js('[actions,notice.contentWindow.actions,work.contentWindow.actions]') == [
                ['report'], ['cookie'], [],
            ]

        for name, setup in {
            'passive': 'box.querySelectorAll("button").forEach(n=>n.remove())',
            'article': "box.style.position='static'",
            'menu': "sentence.innerText='Shopping cart'",
            'hidden': 'sentence.hidden=true',
            'help': """option.remove();box.lastElementChild.innerText='Read more'""",
            'link': """sentence.innerHTML='<a href="/privacy">Cookie policy</a>'""",
            'hidden-options': 'box.querySelectorAll("button").forEach(n=>n.hidden=true)',
        }.items():
            with page(name) as (task, js):
                assert js(setup + ';true')
                policy(task)
                assert task.perform('act', intent=report)['success'] and js('actions') == ['report']

        for name, setup in {
            'english': "sentence.innerText='We use cookies.';box.lastElementChild.innerText='Reject all'",
            'longer': "sentence.innerText+=' Lebih banyak.'",
            'aria': "box.setAttribute('aria-label',sentence.innerText)",
            'heading': """sentence.outerHTML='<h2>'+sentence.innerText+'</h2>'""",
            'reference': "sentence.setAttribute('aria-labelledby','out')",
            'two': 'sentence.after(sentence.cloneNode(true))',
            'disagrees': "option.setAttribute('aria-label','Accept all')",
            'other-content': "sentence.insertAdjacentHTML('afterend','<p>Also sign up.</p>')",
            'covered': """const cover=document.createElement('div');const r=sentence.getBoundingClientRect();
               cover.style='position:fixed;inset:0;background:white';cover.style.height=r.bottom+'px';
               document.body.append(cover)""",
            'covered-bare': """const text=sentence.firstChild;
               sentence.replaceWith(text);const r=document.createRange();r.selectNodeContents(text);
               const b=r.getBoundingClientRect(), cover=document.createElement('span');
               cover.style='position:fixed;background:white;left:'+b.x+'px;top:'+b.y+
                   'px;width:'+b.width+'px;height:'+b.height+'px';
               box.append(cover)""",
            'transformed': "sentence.style.textTransform='uppercase'",
            'form': "box.insertAdjacentHTML('beforeend','<input>')",
            'disabled': 'option.disabled=true',
        }.items():
            with page(name) as (task, js):
                assert js(setup + ';true')
                policy(task)
                held(task, js)

        with page('swapped') as (task, js):
            policy(task)
            ui = task.engine.ui
            sent = []

            def change(spec):
                if spec.get('press'):
                    sent.append(True)
                    assert js("sentence.outerHTML='<h2>'+sentence.innerText+'</h2>';true")
                return ui(spec)

            with patch.object(task.engine, 'ui', side_effect=change):
                blocked(task, 'dialog_outcome_pending', 'act', intent=report)
            assert sent == [True] and not js('actions.length') and task.router.decisions.pending

        with page('late', '/late') as (task, js):
            assert js(NOTICE + '(document)')
            policy(task)
            for _ in range(2):
                blocked(task, 'dialog_outcome_pending', 'act', intent=report)
            assert task.router.decisions.pending and js('actions') == ['cookie']
            assert js("proof.innerText='Saved';true")
            assert task.perform('act', intent=report)['success'] and js('actions') == ['cookie', 'report']

        with page('pause', '/changed') as (task, js):
            panel = Panel(task, 'owner', revoke=lambda _: None)
            ctl = panel.bind(100, 100)
            panel.view()

            def ask(action):
                return ctl.receive('owner', action, {'revision': panel.seq})

            assert ask('pause') == 'paused'
            assert js('document.body.append(document.querySelector("template").content.cloneNode(true));true')
            assert js(NOTICE + '(document)')
            assert read_layout(task.engine, task.engine.target, origin) is None
            assert ask('resume') == 'reconcile' and task.phase == 'paused'
            assert js("document.querySelector('section').remove();true")
            assert ask('resume') == 'resumed' and js('actions') == []

        with page('private') as (task, js):
            assert js("document.body.insertAdjacentHTML('afterbegin','<input type=password aria-label=Document>');true")

            def unexpected(_):
                raise AssertionError('private input offered behind a pending choice')

            try:
                prompt(
                    task, 'owner', {'origin': origin, 'field': 'Document', 'kind': 'password', 'purpose': 'document'},
                    unexpected,
                )
            except EngineError as error:
                assert str(error) in ('dialog_pending', 'private_field_unavailable'), str(error)
            else:
                raise AssertionError('expected a hold')
            assert js('actions') == []

        print(json.dumps({'cases': len(checked), 'passive': 7, 'wrong_clicks': 0, 'cleanup': True}))


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
