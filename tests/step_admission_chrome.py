"""V08/V13/V14/V41: change the page between workflow selection and worker admission."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from intent_chrome import Records, packages
from isolated_chrome import browser, server
from overlays_chrome import blocked, evaluate

from original_engine.distribution import Distribution
from original_engine.task import Identity, Task


def exercise(lab, python, url, event, change):
    with TemporaryDirectory() as folder, lab.task() as relay:
        root = Path(folder).resolve()
        packages(root, url)
        task = Task(Identity(root, 'owner', event, 'local', 'Default'), python, relay)
        intent = {
            'origin': url, 'action': 'save_draft', 'label': 'Save draft', 'expect': 'Draft ready',
            'effect': 'draft', 'account': 'team', 'object': 'record', 'event': event, 'area': 'Editor',
        }
        arrivals = []
        dispatch = task.engine._call

        def transition(operation, **options):
            if operation == 'installed':
                arrivals.append(operation)
                assert evaluate(lab, task, change + ';true')
            return dispatch(operation, **options)

        def open_editor():
            task.perform('open', url=url + '/exact')
            assert evaluate(lab, task, """window.presses=0;
                const form=document.querySelector('main'), region=document.createElement('section');
                region.setAttribute('aria-label','Editor');
                region.append(...form.childNodes);
                form.append(region);
                for(const id of ['save','publish'])
                    document.getElementById(id).addEventListener('click',()=>presses++);
                true""")

        try:
            open_editor()
            with patch.object(task.engine, '_call', transition):
                result = task.perform('act', intent=intent)
            assert arrivals == ['installed'] and result['route'] == 'automation'
            presses = evaluate(lab, task, 'presses')
            if event == 'modal':
                blocked(task, 'dialog_pending', 'open', url=url + '/exact')
                # Only the test site clears the dialog, not the workflow.
                assert evaluate(lab, task, "document.querySelector('dialog').close();presses===0")
            # On a fresh document the same recorded event may reconcile, never submit again.
            open_editor()
            with patch.object(task.engine, '_call', transition):
                again = task.perform('act', intent=intent)
            assert arrivals == ['installed'] and again['status'] == result['status']
            assert evaluate(lab, task, 'presses') == 0
            return result['status'], presses
        finally:
            task.stop()


def run(runtime):
    python = Distribution(runtime).python()
    cases = {
        'account': "document.querySelector('header').dataset.account='other'",
        'account_duplicate': "document.body.append(document.querySelector('header').cloneNode(true))",
        'target': "document.querySelector('main').dataset.item='other'",
        'target_duplicate': "document.body.append(document.querySelector('main').cloneNode(false))",
        'modal': """document.body.insertAdjacentHTML('beforeend','<dialog open>Choice</dialog>')""",
        'private': """document.body.insertAdjacentHTML('beforeend','<input type=password>')""",
        'area': "document.querySelector('section').setAttribute('aria-label','Other')",
        'receipt_duplicate': """document.querySelector('section').insertAdjacentHTML('beforeend',
            '<h2>Draft ready</h2><h2>Draft ready</h2>')""",
        'receipt': "document.getElementById('result').innerText='Draft ready'",
        'unchanged': 'true',
    }
    with browser() as lab, server(Records) as url:
        initial = lab.pages()
        outcomes = {name: exercise(lab, python, url, name, change) for name, change in cases.items()}
        assert lab.pages() == initial
    print(json.dumps({
        'cases': outcomes, 'drafts': Records.events.count('/draft'),
        'published': Records.events.count('/publish'), 'no_replay': len(outcomes),
    }))
    for name, outcome in outcomes.items():
        expected = 'verified' if name in ('unchanged', 'receipt') else 'held'
        assert outcome == (expected, int(name == 'unchanged')), (name, outcome)
    assert Records.events == ['/draft']


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
