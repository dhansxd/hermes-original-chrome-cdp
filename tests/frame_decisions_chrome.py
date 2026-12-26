"""T42/V41: a reachable decision in an embedded document must not be ignored."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import browser, server
from overlays_chrome import Site, blocked, evaluate, rules
from private_chrome import local_tls
from private_window import wait
from original_engine.continuity import wait_for
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.private_session import prompt
from original_engine.task import Task, Identity


INSTALL = """(()=>{
  function add(root,title,url,side){
    const n=document.createElement('iframe');
    n.title=title;
    n.style='position:fixed;bottom:4px;width:282px;height:190px;'+side+':4px';
    n.src=url;
    root.append(n);
    return n;
  }
  window.work=add(document.body,'Work','/changed','left');
  const host=document.createElement('oc-embed');
  document.body.append(host);
  window.notice=add(host.attachShadow({mode:'open'}),'Notice','/cookie','right');
  return true;
})()"""


def run(runtime):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable test home required')
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as site,
    ):
        report = dict(origin=site, action='reports.open', label='Report', expect='Report ready')
        base = dict(origin=site, action='dialog.choose', area='Cookies', label='Necessary', expect='Saved')
        before = lab.pages()
        with lab.task() as relay, lab.task() as other:
            task = Task(Identity(Path(tmp), 'chat', 'main', 'local', 'Default'), python, relay)
            peer = Task(Identity(Path(tmp), 'chat', 'peer', 'local', 'Default'), python, other)

            def js(expr):
                return evaluate(lab, task, expr)

            try:
                task.perform('open', url=site + '/changed')
                peer.perform('open', url=site + '/changed')
                assert js(INSTALL)
                wait(
                    lambda: js(
                        '!!(work.contentWindow.actions && notice.contentDocument.querySelector("section"))'
                    )
                )
                blocked(task, 'dialog_pending', 'act', intent=report)
                assert task.perform('inspect')['state']['interruption'] == 'dialog_pending'
                task.router.dialog_preferences = rules(site)
                blocked(task, 'dialog_pending', 'act', intent=dict(report, frame='Work'))
                blocked(task, 'dialog_pending', 'new_tab', url=site + '/changed')
                assert peer.perform('act', intent=report)['success']
                assert evaluate(lab, peer, 'actions') == ['report']
                # The same label and preference on the main page cannot authorize the iframe.
                assert js(
                    'document.body.append(document.querySelector("template").content.cloneNode(true));true'
                )
                blocked(task, 'dialog_pending', 'act', intent=base)
                assert js('[actions,notice.contentWindow.actions,work.contentWindow.actions]') == [[], [], []]
                assert js('document.querySelector("section").remove();true')
                # State changes here come from the test site, not a browser decision or a click.
                assert js('notice.hidden=true;true')
                assert task.perform('act', intent=dict(report, frame='Work'))['success']
                assert js('work.contentWindow.actions') == ['report']
                assert js("""(()=>{
                  notice.hidden=false;
                  const d=notice.contentDocument;
                  d.querySelector('section').remove();
                  const n=d.createElement('iframe');
                  n.srcdoc='<div role="alert">Update available</div>';
                  d.body.append(n);
                  window.innerNotice=n;
                  return true;
                })()""")
                wait(lambda: js("!!innerNotice.contentDocument.querySelector('[role=alert]')"))
                assert not task.perform('inspect')['state'].get('interruption')
                assert js("""(()=>{
                  const d=innerNotice.contentDocument;
                  const inner=d.createElement('oc-inner');
                  d.body.append(inner);
                  inner.attachShadow({mode:'open'}).innerHTML=
                    '<div role="dialog" aria-label="Permission"><button>Allow</button></div>';
                  return true;
                })()""")
                assert task.perform('inspect')['state']['interruption'] == 'dialog_pending'
                blocked(task, 'dialog_pending', 'act', intent=report)
                assert js('[actions,notice.contentWindow.actions]') == [[], []]
                assert js("""document.body.insertAdjacentHTML('beforeend',
                    '<input type=password aria-label=Document>');true""")

                def unexpected(_):
                    raise AssertionError('private input offered behind an embedded dialog')

                try:
                    prompt(
                        task,
                        'owner',
                        dict(origin=site, field='Document', kind='password', purpose='document'),
                        unexpected,
                    )
                except EngineError as error:
                    assert str(error) in ('dialog_pending', 'private_field_unavailable'), str(error)
                else:
                    raise AssertionError('expected a hold')
                assert js("document.querySelector('input').remove();true")
                signals = []
                outcome = wait_for(
                    task,
                    dict(origin=site, expect='Welcome', seconds=1),
                    interval=0.1,
                    announce=signals.append,
                )
                assert (
                    outcome['status'] == 'expired'
                    and signals == ['dialog_pending']
                    and not outcome['submits']
                ), outcome
                assert js('[actions,notice.contentWindow.actions]') == [[], []]
            finally:
                task.stop()
                peer.stop()
        assert lab.pages() == before
    print(
        json.dumps(
            dict(
                behind_dialog=0,
                frame_choices=0,
                peer=True,
                sibling=True,
                nested=True,
                passive=True,
                proof_held=True,
                private_held=True,
                cleanup=True,
            )
        )
    )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
