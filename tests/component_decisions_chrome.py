"""V41: resolve only the foremost component and verify distinct, visible evidence."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import browser, server
from overlays_chrome import Site, blocked, evaluate, rules
from private_chrome import local_tls
from original_engine.distribution import Distribution
from original_engine.task import Task, Identity


COMPONENTS = """(mode=>{
  const make=(node,title,key,label)=>{
    const host=document.createElement('oc-box');
    node.append(host);
    const root=host.attachShadow({mode:'open'});
    root.innerHTML='<div role="dialog" style="position:fixed;bottom:32px;right:32px;'+
      'width:240px;height:132px;background:white;z-index:'+key+'" aria-label="'+title+
      '"><button>'+label+'</button></div>';
    return root.firstChild;
  };
  const outer=make(document.body,'Cookies',20,'Necessary');
  const box=document.createElement('oc-proof');
  outer.append(box);
  const result=box.attachShadow({mode:'open'});
  result.innerHTML='<div role="status"></div>';
  const message=result.firstChild;
  if(mode==='existing')message.innerText='Saved';
  if(mode==='stack'||mode==='apart'||mode==='nested'||mode==='automatic'){
    const inner=make(mode==='nested'?outer:document.body,'Privacy options',30,'Back');
    if(mode==='apart'){inner.style.right='auto';inner.style.left='8px'}
    inner.querySelector('button').onclick=()=>{
      mark('detail');inner.remove();message.innerText='Reviewed';
    };
  }
  outer.querySelector('button').onclick=()=>{
    mark('base');
    outer.replaceWith(box);
    if(mode==='duplicate')proof.innerText='Saved';
    if(mode==='hidden')box.hidden=true;
    if(mode==='covered'){
      const cover=document.createElement('div');
      cover.style='position:fixed;inset:0;background:white;z-index:60';
      document.body.append(cover);
    }
    message.innerText='Saved';
  };
  return true;
})"""


def run(runtime):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable test home required')
    python = Distribution(runtime).python()
    cases = ('existing', 'duplicate', 'hidden', 'covered', 'local', 'stack', 'nested', 'apart', 'automatic')
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as site,
    ):
        report = dict(origin=site, action='reports.open', label='Report', expect='Report ready')
        base = dict(origin=site, action='dialog.choose', area='Cookies', label='Necessary', expect='Saved')
        detail = dict(base, area='Privacy options', label='Back', expect='Reviewed')
        before = lab.pages()
        for case in cases:
            with lab.task() as relay:
                task = Task(Identity(Path(tmp) / case, 'chat', case, 'local', 'Default'), python, relay)

                def js(expr):
                    return evaluate(lab, task, expr)

                try:
                    task.perform('open', url=site + '/changed')
                    assert js("document.querySelector('h1').innerText==='Welcome' && !actions.length")
                    assert js(COMPONENTS + '(' + json.dumps(case) + ')')
                    assert task.perform('inspect')['state']['interruption'] == 'dialog_pending'
                    blocked(task, 'dialog_pending', 'act', intent=report)
                    task.router.dialog_preferences = rules(site)
                    if case == 'automatic':
                        result = task.perform('act', intent=report)
                        assert result['success'] and result['decisions'] == 2, result
                        assert js('actions') == ['detail', 'base', 'report']
                    elif case in ('apart', 'existing'):
                        blocked(task, 'ambiguous_dialog', 'act', intent=base)
                        assert not js('actions')
                    elif case in ('duplicate', 'hidden', 'covered'):
                        blocked(task, 'dialog_outcome_pending', 'act', intent=base)
                        blocked(task, 'dialog_outcome_pending', 'act', intent=report)
                        assert js('actions') == ['base']
                    else:
                        if case != 'local':
                            blocked(task, 'dialog_conflict', 'act', intent=base)
                            assert not js('actions')
                            result = task.perform('act', intent=detail)
                            assert result['success'] and result.get('interruption') == 'dialog_pending', (
                                result
                            )
                            assert js('actions') == ['detail']
                        result = task.perform('act', intent=base)
                        assert result['success'], result
                        assert task.perform('act', intent=base)['success']
                        assert task.perform('act', intent=report)['success']
                        expected = [] if case == 'local' else ['detail']
                        assert js('actions') == expected + ['base', 'report']
                finally:
                    task.stop()
            assert lab.pages() == before
    print(json.dumps(dict(cases=len(cases), automatic_layers=2, unproven_held=3, replays=0, cleanup=True)))


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
