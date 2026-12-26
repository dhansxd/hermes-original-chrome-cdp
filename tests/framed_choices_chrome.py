"""V41: exact owner-selected dialog in a first-party frame, never from a root preference."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from frame_decisions_chrome import INSTALL
from isolated_chrome import browser, server
from overlays_chrome import Site, blocked, evaluate, rules
from private_chrome import local_tls
from private_window import wait
from original_engine.distribution import Distribution
from original_engine.task import Identity, Task


def run(runtime):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable test home required')
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as site,
        server(Site, tls=tls) as foreign,
    ):
        before = lab.pages()
        report = dict(origin=site, action='reports.open', label='Report', expect='Report ready')
        base = dict(origin=site, action='dialog.choose', area='Cookies', label='Necessary', expect='Saved')
        choice = dict(base, frame='Notice')
        prefs = rules(site)
        prefs[site]['Cookies']['frame'] = 'Notice'
        with lab.task() as relay:
            task = Task(Identity(Path(tmp), 'owner', 'work', 'local', 'Default'), python, relay)

            def js(expr):
                return evaluate(lab, task, expr)

            def ready():
                wait(lambda: js("!!notice.contentDocument?.querySelector('section')"))

            def reload_child():
                assert js("notice.src='/changed';true")
                wait(lambda: js("!!notice.contentDocument?.querySelector('template')"))
                assert js("notice.src='/cookie';true")
                ready()

            def actions():
                return js('[actions,notice.contentWindow.actions,work.contentWindow.actions]')

            try:
                task.perform('open', url=site + '/changed')
                assert js(INSTALL)
                ready()
                wait(lambda: js('!!work.contentWindow.actions'))
                assert js("notice.style.height='258px';true")
                task.router.dialog_preferences = rules(site)
                blocked(task, 'dialog_needs_decision', 'act', intent=choice)
                blocked(task, 'dialog_pending', 'act', intent=report)
                task.router.dialog_preferences = prefs
                blocked(task, 'dialog_needs_decision', 'act', intent=base)
                blocked(task, 'dialog_needs_decision', 'act', intent=dict(choice, frame='Work'))
                assert task.perform('inspect')['state']['interruption'] == 'dialog_pending'
                assert actions() == [[], [], []]

                # Only the matching first-party document may supply either the button or its receipt.
                result = task.perform('act', intent=choice)
                assert result['success'] and result['status'] == 'verified', result
                assert actions() == [[], ['cookie'], []]
                assert task.perform('act', intent=choice)['status'] == 'verified'
                assert actions() == [[], ['cookie'], []]
                reload_child()

                checks = [
                    ("work.title='Notice'", "work.title='Work'"),
                    ("notice.title='Other'", "notice.title='Notice'"),
                    (
                        "notice.setAttribute('sandbox','allow-same-origin')",
                        "notice.removeAttribute('sandbox')",
                    ),
                    ("notice.style.transform='scale(0.9)'", "notice.style.transform=''"),
                    ("notice.style.padding='1px'", "notice.style.padding=''"),
                    (
                        "work.contentDocument.body.insertAdjacentHTML('beforeend','<input autocomplete=current-password>')",
                        "work.contentDocument.querySelector('input').remove()",
                    ),
                    (
                        "notice.contentDocument.querySelector('section button').disabled=true",
                        "notice.contentDocument.querySelector('section button').disabled=false",
                    ),
                    (
                        "notice.contentDocument.querySelector('h2').innerText='Saved'",
                        "notice.contentDocument.querySelector('h2').innerText=''",
                    ),
                    (
                        "document.body.append(document.querySelector('template').content.cloneNode(true))",
                        "document.querySelector('section').remove()",
                    ),
                    (
                        "work.contentDocument.body.append(work.contentDocument.querySelector('template').content.cloneNode(true))",
                        "work.contentDocument.querySelector('section').remove()",
                    ),
                    (
                        "notice.contentDocument.body.insertAdjacentHTML('beforeend','<input type=password>')",
                        "notice.contentDocument.querySelector('input').remove()",
                    ),
                    (
                        "document.body.insertAdjacentHTML('beforeend','<input autocomplete=one-time-code>')",
                        "document.querySelector('input').remove()",
                    ),
                    (
                        """(()=>{
                        const r=notice.contentDocument.querySelector('section button').getBoundingClientRect();
                        const b=notice.getBoundingClientRect();
                        const cover=document.createElement('div');
                        cover.id='cover';
                        cover.style='position:fixed;z-index:55;background:#333;width:24px;height:24px;left:'+
                           (b.x+notice.clientLeft+r.x+r.width/2-12)+'px;top:'+
                           (b.y+notice.clientTop+r.y+r.height/2-12)+'px';
                        document.body.append(cover);
                    })()""",
                        'cover.remove()',
                    ),
                ]
                for put, clear in checks:
                    assert js(put + ';true')
                    blocked(task, 'dialog_pending', 'act', intent=report)
                    assert actions() == [[], [], []], put
                    assert task.router.decisions.pending is None, put
                    assert js(clear + ';true')

                # An equally named surface in a nested document is not a direct child.
                assert js("""(()=>{
                    const d=notice.contentDocument;
                    window.nested=d.createElement('iframe');
                    nested.title='Notice'; nested.src='/cookie';
                    d.body.append(nested);
                    return true;
                })()""")
                wait(lambda: js("!!nested.contentDocument?.querySelector('section')"))
                blocked(task, 'dialog_pending', 'act', intent=report)
                assert actions() == [[], [], []] and js('nested.contentWindow.actions') == []
                assert js('nested.remove();true')
                assert js(
                    'notice.onload=()=>window.readyForeign=true;notice.src='
                    + json.dumps(foreign + '/cookie')
                    + ';true'
                )
                wait(lambda: js('window.readyForeign===true'))
                assert js('notice.contentDocument===null')
                blocked(task, 'frame_unavailable', 'act', intent=choice)
                assert js("notice.onload=null;notice.src='/cookie';true")
                ready()

                # A dialog in the parent with the same name is not a match for a frame rule.
                assert js(
                    'notice.hidden=true;document.body.append(document.querySelector("template").content.cloneNode(true));true'
                )
                blocked(task, 'dialog_pending', 'act', intent=report)
                assert js('document.querySelector("section").remove();notice.hidden=false;true')
                assert actions() == [[], [], []]
                # A stale selection cannot authorize a replacement with exactly the same label.
                original = task.engine.ui
                changed = []

                def replace(spec):
                    answer = original(spec)
                    if spec['mode'] == 'preference' and answer['status'] == 'matched' and not changed:
                        changed.append(True)
                        reload_child()
                    return answer

                task.engine.ui = replace
                try:
                    blocked(task, 'dialog_pending', 'act', intent=report)
                finally:
                    task.engine.ui = original
                assert changed and actions() == [[], [], []] and task.router.decisions.pending is None
                # The next fresh action is allowed after the frame choice. Never use a sibling receipt.
                result = task.perform('act', intent=report)
                assert result['success'] and result['decisions'] == 1, result
                assert actions() == [['report'], ['cookie'], []]
                reload_child()
                assert js("""(()=>{
                    const d=notice.contentDocument;
                    d.querySelector('section button').onclick=()=>{
                        notice.contentWindow.actions.push('local');
                        d.querySelector('section').remove();
                        proof.innerText='Saved';
                        work.contentDocument.querySelector('h2').innerText='Saved';
                    };
                    return true;
                })()""")
                blocked(task, 'dialog_outcome_pending', 'act', intent=choice)
                assert task.router.decisions.pending
                blocked(task, 'dialog_outcome_pending', 'new_tab', url=site + '/changed')
                assert actions() == [['report'], ['local'], []]
                assert js("notice.contentDocument.querySelector('h2').innerText='Saved';true")
                # A layer covering only the outcome is enough to keep the document held.
                assert js("""(()=>{
                    const r=notice.contentDocument.querySelector('h2').getBoundingClientRect();
                    const b=notice.getBoundingClientRect();
                    const mask=document.createElement('div');
                    mask.id='mask';
                    mask.style='position:fixed;z-index:56;background:#333;width:10px;height:10px;left:'+
                      (b.x+notice.clientLeft+r.x+r.width/2-5)+'px;top:'+
                      (b.y+notice.clientTop+r.y+r.height/2-5)+'px';
                    document.body.append(mask);
                    return true;
                })()""")
                blocked(task, 'dialog_outcome_pending', 'act', intent=choice)
                assert js('mask.remove();true')
                assert task.perform('act', intent=choice)['status'] == 'verified'
                assert actions() == [['report'], ['local'], []] and not task.router.decisions.pending
                # A reload after dispatch cannot clear the hold with a new document's proof.
                reload_child()
                assert js("""(()=>{
                    const d=notice.contentDocument;
                    d.querySelector('section button').onclick=()=>{
                        d.querySelector('section').remove();
                        window.pressCount=(window.pressCount||0)+1;
                    };
                    return true;
                })()""")
                blocked(task, 'dialog_outcome_pending', 'act', intent=choice)
                reload_child()
                assert js(
                    "notice.contentDocument.querySelector('section').remove();notice.contentDocument.querySelector('h2').innerText='Saved';true"
                )
                blocked(task, 'dialog_outcome_pending', 'act', intent=choice)
                assert js('pressCount') == 1 and actions() == [['report'], [], []]
            finally:
                task.stop()
        assert lab.pages() == before
    print(
        json.dumps(
            dict(
                explicit=1,
                automatic=1,
                holds=len(checks),
                stale=1,
                late_proof=1,
                nested=True,
                foreign=True,
                proof_obstructed=True,
                replacement_held=True,
                wrong_clicks=0,
                cleanup=True,
            )
        )
    )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
