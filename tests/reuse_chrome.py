"""T15/T18/V38: mutate a disposable page just before dispatch of a learned navigation."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from catalog_chrome import Report
from isolated_chrome import browser, server
from overlays_chrome import evaluate
from original_engine.distribution import Distribution
from original_engine.task import Identity, Task

# These are all mutations after the page guard, before the final check inside Chrome.
CASES = {
    'unchanged': ('', 'verified', 1),
    'ready': ("view.remove();document.querySelector('output').innerText='Report ready'", 'verified', 0),
    'unclear': (
        """view.remove(); document.body.insertAdjacentHTML('beforeend',
              '<h1>Report ready</h1><h2>Report ready</h2>')""",
        'ambiguous_result',
        0,
    ),
    'changed': ("history.replaceState({}, '', '/other')", 'document_changed', 0),
    'component': (
        """document.body.appendChild(document.createElement('oc-popup')).attachShadow({mode:'open'})
           .innerHTML='<section aria-label="Cookies"><button>All</button></section>'""",
        'dialog_pending',
        0,
    ),
    'disabled': ('view.disabled=true', 'disabled', 0),
    'disabled_slot': (
        """document.querySelector('main').attachShadow({mode:'open'})
           .innerHTML='<div aria-disabled="true"><slot></slot></div>'""",
        'disabled',
        0,
    ),
    'external_form': (
        """document.body.insertAdjacentHTML('beforeend','<form id="new-form"></form>');
           view.setAttribute('form','new-form')""",
        'form_scope_required',
        0,
    ),
    'obstructed': (
        """document.body.insertAdjacentHTML('beforeend',
            '<div style="position:fixed;inset:0;z-index:9;background:white"></div>')""",
        'obstructed',
        0,
    ),
    'duplicate': ('view.after(view.cloneNode(true))', 'ambiguous_control', 0),
    'stale': ("view.before(document.createElement('button'))", 'verified', 1),
    'no_receipt': ('view.onclick=()=>{}', 'unconfirmed', 1),
}


def run(runtime):
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('isolated home required')
    python = Distribution(runtime).python()
    with TemporaryDirectory() as tmp, browser() as lab, server(Report) as site:
        before = lab.pages()
        intent = dict(origin=site, action='reports.open', label='Report', expect='Report ready')
        clicks = 0
        for case, (mutation, expected, count) in CASES.items():
            with lab.task() as relay:
                task = Task(Identity(Path(tmp), 'owner', case, 'local', 'Default'), python, relay)
                try:
                    url = site + '/' + case
                    task.perform('open', url=url)
                    first = task.perform('act', intent=intent)
                    assert first['success'] and first['learning'] == 'candidate', first
                    task.perform('open', url=url)
                    trace = []
                    query = task.engine.ui

                    def measured(spec):
                        trace.append(spec['mode'])
                        if spec['mode'] == 'act' and spec.get('locator'):
                            assert trace == ['page', 'act'], trace
                            evaluate(
                                lab,
                                task,
                                """window.fires=0;document.addEventListener('click',()=>++fires,true);"""
                                + mutation
                                + ';true',
                            )
                        return query(spec)

                    task.engine.ui = measured
                    result = task.perform('act', intent=intent)
                    assert result['status'] == expected, (case, result)
                    assert result['route'] == ('dom_repair' if case == 'stale' else 'learned'), result
                    actual = evaluate(lab, task, 'window.fires')
                    assert actual == count, (case, actual)
                    clicks += actual
                    if case == 'unchanged':
                        assert trace == ['page', 'act', 'proof'] and result['learning'] == 'active'
                    elif case == 'stale':
                        assert trace == ['page', 'act', 'resolve', 'act', 'proof'], trace
                        assert result['learning'] == 'candidate'
                    elif case == 'no_receipt':
                        assert task.phase == 'unconfirmed' and trace.count('act') == 1
                        assert set(trace[2:]) == {'proof'} and 'learning' not in result
                    else:
                        assert trace == ['page', 'act'] and 'learning' not in result, (trace, result)
                finally:
                    task.stop()
            assert lab.pages() == before
    print(json.dumps(dict(cases=len(CASES), clicks=clicks, replay=0, cleanup=True)))


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
