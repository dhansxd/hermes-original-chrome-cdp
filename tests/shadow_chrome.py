"""T42/V41: site choices inside open component trees; only disposable HTTPS documents."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import browser, server
from overlays_chrome import Site, blocked, evaluate, rules
from private_chrome import local_tls
from original_engine.continuity import wait_for
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.panel import Panel
from original_engine.preview import read_layout
from original_engine.private_session import prompt
from original_engine.task import Task, Identity


# Two nested open roots, aria-labelledby resolved against the inner root only.
# Neither the host nor the component obstructs the ordinary Report button.
ATTACH = """(()=>{
  const outer=document.querySelector('oc-shell').attachShadow({mode:'open'});
  const host=document.createElement('oc-choices'); outer.append(host);
  const root=host.attachShadow({mode:'open'});
  root.innerHTML=`<aside role="region" aria-labelledby="notice"
      style="position:fixed;bottom:8px;right:8px;padding:6px;background:white">
      <b id="notice">Cookies</b><button>Necessary</button><button>All</button>
    </aside>`;
  root.querySelector('button').onclick=()=>{
    mark('cookie');host.remove();proof.innerText='Saved';
  };
  root.querySelectorAll('button')[1].onclick=()=>mark('wrong');
  return true;
})()"""

HOST = """document.body.insertAdjacentHTML('beforeend',
  '<div id="notice">Unrelated</div><oc-shell></oc-shell>');true"""


def handoff(task, target, site, js, case):
    panel = Panel(task, 'owner', revoke=lambda _: None)
    ctl = panel.bind(100, 100)
    panel.view()

    def ask(action):
        result = ctl.receive('owner', action, dict(revision=panel.seq))
        assert 'Owner-entry' not in result
        return result

    if case == 'account':
        assert js("""document.querySelector('oc-shell').attachShadow({mode:'open'})
                    .innerHTML='<b aria-label="Akun">Owner-entry</b>';true""")
    assert ask('pause') == 'paused'
    if case == 'account':
        assert js("""document.querySelector('oc-shell').shadowRoot.firstChild.textContent='Other';true""")
        changed = ask('resume')
        assert changed == 'reconcile' and task.phase == 'paused', changed
        assert task._pause_identity[-1][0] == 'account'
        assert 'Owner-entry' not in str(task._pause_identity)
        assert js("""document.querySelector('oc-shell').shadowRoot.firstChild.textContent='Owner-entry';
            document.body.insertAdjacentHTML('beforeend','<span aria-label="Account">Owner-entry</span>');true""")
        assert ask('resume') == 'reconcile'
        assert js("""document.querySelector('span[aria-label=Account]').remove();true""")
    else:
        if case == 'field':
            assert js("""document.querySelector('oc-shell').attachShadow({mode:'open'})
                    .innerHTML='<input autocomplete="one-time-code">';true""")
            assert read_layout(task.engine, target, site) is None
        else:
            assert js(ATTACH)
        assert ask('resume') == 'reconcile' and task.phase == 'paused'
        assert js("document.querySelector('oc-shell').remove();true")
    assert ask('resume') == 'resumed' and task.phase == 'active'
    assert not js('actions')


def run(runtime):
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable test home required')
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as site,
    ):
        report = dict(origin=site, action='reports.open', label='Report', expect='Report ready')
        cookies = dict(origin=site, action='dialog.choose', area='Cookies', label='Necessary', expect='Saved')
        before = lab.pages()
        cases = (
            'account',
            'field',
            'late',
            'automatic',
            'covered',
            'two',
            'sensitive',
            'input',
            'passive',
            'pause',
            'wait',
            'slot',
            'disabled',
            'component_input',
            'conflict',
            'pending_otp',
            'proof_account',
        )
        for case in cases:
            with lab.task() as relay:
                task = Task(Identity(Path(tmp), 'chat', case, 'local', 'Default'), python, relay)

                def js(expr):
                    return evaluate(lab, task, expr)

                try:
                    target = task.perform(
                        'open', url=site + ('/cookie' if case == 'sensitive' else '/passive')
                    )['target']
                    assert js(HOST)
                    if case == 'sensitive':
                        assert js("""document.querySelector('oc-shell').attachShadow({mode:'open'})
                           .innerHTML='<input type="password" aria-label="Document">';true""")
                        task.router.dialog_preferences = rules(site)
                        blocked(task, 'dialog_pending', 'act', intent=report)
                        assert not js('actions')
                        assert read_layout(task.engine, target, site) is None
                        continue
                    assert read_layout(task.engine, target, site)
                    assert 'interruption' not in task.perform('inspect')['state']
                    if case == 'passive':
                        assert js("""document.querySelector('oc-shell').attachShadow({mode:'open'})
                           .innerHTML='<div role="status">Ready</div><div role="dialog" hidden></div>';true""")
                        assert task.perform('act', intent=report)['success']
                        assert js('actions') == ['report']
                        continue
                    if case in ('pause', 'field', 'account'):
                        handoff(task, target, site, js, case)
                        continue
                    if case in ('conflict', 'proof_account'):
                        assert js("""document.querySelector('oc-shell').attachShadow({mode:'open'})
                           .innerHTML='<b aria-label="Akun">Owner</b>';true""")
                        if case == 'conflict':
                            assert js("""document.body.insertAdjacentHTML('beforeend',
                                '<b aria-label="Account">Owner</b>');true""")
                        outcome = wait_for(
                            task,
                            dict(origin=site, expect='Welcome', account='Owner', seconds=2),
                            interval=0.1,
                        )
                        state = 'verified' if case == 'proof_account' else 'account_mismatch'
                        assert outcome['status'] == state and not js('actions'), outcome
                        assert 'Owner' not in str(outcome)
                        continue
                    if case == 'pending_otp':
                        assert js("""document.querySelector('oc-shell').attachShadow({mode:'open'})
                            .innerHTML='<input autocomplete="one-time-code">';true""")
                        assert read_layout(task.engine, target, site) is None
                        blocked(task, 'private_or_verification', 'act', intent=report)
                        notes = []
                        outcome = wait_for(
                            task,
                            dict(origin=site, expect='Welcome', seconds=1),
                            interval=0.1,
                            announce=notes.append,
                        )
                        assert outcome['status'] == 'expired' and notes == ['verification_pending'], outcome
                        assert outcome['submits'] == 0 and not js('actions')
                        continue
                    if case == 'slot':
                        assert js("""(()=>{
                          const shell=document.querySelector('oc-shell');
                          shell.innerHTML='<button slot="answer">Necessary</button>'+
                            '<button onclick="mark(1)">Necessary</button>';
                          shell.firstChild.onclick=()=>{mark('slot');shell.remove();proof.innerText='Saved'};
                          shell.attachShadow({mode:'open'}).innerHTML=
                            '<section aria-label="Cookies"><slot name="answer"></slot></section>';
                          return true;
                        })()""")
                        blocked(task, 'dialog_pending', 'act', intent=report)
                        assert not js('actions')
                        task.router.dialog_preferences = rules(site)
                        selected = task.perform('act', intent=cookies)
                        assert selected['success'] and js('actions') == ['slot'], selected
                        continue
                    assert js(ATTACH)
                    if case == 'late':
                        blocked(task, 'dialog_pending', 'act', intent=report)
                    assert task.perform('inspect')['state'].get('interruption') == 'dialog_pending', case
                    assert read_layout(task.engine, target, site) is None
                    if case in ('covered', 'two', 'disabled', 'component_input'):
                        task.router.dialog_preferences = rules(site)
                    if case == 'late':
                        blocked(task, 'dialog_pending', 'new_tab', url=site + '/passive')
                        blocked(task, 'dialog_needs_decision', 'act', intent=cookies)
                        task.router.dialog_preferences = rules(site)
                        blocked(task, 'dialog_needs_decision', 'act', intent=dict(cookies, label='All'))
                        assert not js('actions')
                        choice = task.perform('act', intent=cookies)
                        assert choice['success'], choice
                        assert js('actions') == ['cookie']
                        assert task.perform('act', intent=report)['success']
                        assert js('actions') == ['cookie', 'report']
                    elif case == 'automatic':
                        task.router.dialog_preferences = rules(site)
                        outcome = task.perform('act', intent=report)
                        assert (
                            outcome['success']
                            and outcome['decisions'] == 1
                            and js('actions') == ['cookie', 'report']
                        )
                    elif case == 'covered':
                        assert js("""document.body.insertAdjacentHTML('beforeend',
                          '<div style="position:fixed;right:0;bottom:0;width:360px;height:110px;z-index:5"></div>');true""")
                        blocked(task, 'obstructed', 'act', intent=cookies)
                        assert not js('actions')
                    elif case == 'two':
                        assert js("""document.body.insertAdjacentHTML('beforeend',
                         '<aside role="dialog" class="one" aria-label="Other"><button>OK</button></aside>');true""")
                        blocked(task, 'ambiguous_dialog', 'act', intent=cookies)
                        assert not js('actions')
                    elif case == 'disabled':
                        assert js(
                            "document.querySelector('oc-shell').setAttribute('aria-disabled','true');true"
                        )
                        blocked(task, 'obstructed', 'act', intent=cookies)
                        assert not js('actions')
                    elif case == 'component_input':
                        assert js("""(()=>{
                          const root=document.querySelector('oc-shell').shadowRoot.firstChild.shadowRoot;
                          const opts=document.createElement('oc-options');
                          root.querySelector('aside').append(opts);
                          opts.attachShadow({mode:'open'}).innerHTML='<input type="checkbox">';
                          return true;
                        })()""")
                        blocked(task, 'dialog_conflict', 'act', intent=cookies)
                        assert not js('actions')
                    elif case == 'input':
                        js("""document.body.insertAdjacentHTML('beforeend',
                          '<input type=password aria-label=Document>');true""")

                        def unexpected(_):
                            raise AssertionError('a private form was opened behind a dialog')

                        try:
                            prompt(
                                task,
                                'owner',
                                dict(origin=site, field='Document', kind='password', purpose='document'),
                                unexpected,
                            )
                        except EngineError as error:
                            assert str(error) in ('dialog_pending', 'private_field_unavailable')
                        else:
                            raise AssertionError('expected a hold')
                        assert not js('actions')
                    elif case == 'wait':
                        outcome = wait_for(task, dict(origin=site, expect='Welcome', seconds=1), interval=0.1)
                        assert (
                            outcome['status'] == 'expired' and outcome['submits'] == 0 and not js('actions')
                        )
                finally:
                    task.stop()
            assert lab.pages() == before
    print(
        json.dumps(
            dict(cases=len(cases), explicit=2, preference=1, handoff_holds=4, behind_dialog=0, cleanup=True)
        )
    )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
