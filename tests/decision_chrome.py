"""Preference use and late outcomes in the independent browser; no real consent or credentials."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from overlays_chrome import Site, blocked, evaluate, rules
from isolated_chrome import browser, server
from private_chrome import local_tls
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.task import Task, Identity
from original_engine.private_session import private_page


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as origin,
    ):
        root = Path(folder).resolve()
        report = dict(origin=origin, action='reports.open', label='Report', expect='Report ready')
        base = dict(origin=origin, action='dialog.choose', area='Cookies', label='Necessary', expect='Saved')
        before = lab.pages()

        def new(name, relay):
            t = Task(Identity(root, 'owner', name, 'local', 'Default'), python, relay)
            t.router.dialog_preferences = rules(origin)
            return t

        for name in ('delayed', 'stack', 'changed', 'after', 'permission', 'sensitive'):
            with lab.task() as relay:
                task = new(name, relay)
                try:
                    result = task.perform('open', url=origin + '/' + name)
                    assert result['success']
                    if name in ('delayed', 'stack'):
                        expected = ['detail', 'base'] if name == 'stack' else ['cookie']
                        assert evaluate(lab, task, 'actions') == expected, name
                        assert 'interruption' not in result['state'] and result['decisions'] == len(
                            expected
                        ), result
                        assert task.perform('act', intent=report)['success']
                        assert evaluate(lab, task, 'actions') == expected + ['report']
                    if name == 'after':
                        outcome = task.perform('act', intent=report)
                        assert outcome['success'] and outcome['decisions'] == 1, outcome
                        assert evaluate(lab, task, 'actions') == ['report', 'cookie']
                    if name == 'changed':
                        evaluate(
                            lab,
                            task,
                            "document.body.append(document.querySelector('template').content.cloneNode(true)); true",
                        )
                        assert task.perform('inspect')['state']['interruption'] == 'dialog_pending'
                        assert evaluate(lab, task, 'actions') == []
                        outcome = task.perform('act', intent=report)
                        assert outcome['success'] and outcome['decisions'] == 1, outcome
                        assert evaluate(lab, task, 'actions') == ['cookie', 'report']
                    if name in ('permission', 'sensitive'):
                        assert result['state']['interruption'] == 'dialog_pending'
                        blocked(task, 'dialog_pending', 'act', intent=report)
                        assert evaluate(lab, task, 'actions') == []
                finally:
                    task.stop()

        for name in ('late', 'repeat'):
            with lab.task() as relay:
                task = new(name, relay)
                try:
                    result = task.perform('open', url=origin + '/' + name)
                    assert result['state']['interruption'] == 'dialog_outcome_pending', result
                    assert evaluate(lab, task, 'actions') == ['cookie']
                    blocked(task, 'dialog_outcome_pending', 'act', intent=report)
                    blocked(task, 'dialog_outcome_pending', 'open', url=origin + '/passive')
                    try:
                        with private_page(task):
                            raise AssertionError('private release before proof')
                    except EngineError as exc:
                        assert str(exc) == 'dialog_outcome_pending', str(exc)
                    assert not task.perform('act', intent=base)['success']
                    assert evaluate(lab, task, 'actions') == ['cookie']
                    if name == 'late':
                        evaluate(lab, task, "proof.innerText='Saved'")
                        assert task.perform('act', intent=base)['success']
                        assert task.perform('act', intent=report)['success']
                        assert evaluate(lab, task, 'actions') == ['cookie', 'report']
                    else:
                        # Another document with the same origin and result cannot confirm the first one.
                        evaluate(lab, task, "location.replace('/passive')")
                        from private_window import wait

                        wait(
                            lambda: evaluate(
                                lab,
                                task,
                                "location.pathname==='/passive' && !!document.querySelector('#proof')",
                            )
                        )
                        evaluate(lab, task, "proof.innerText='Saved'")
                        blocked(task, 'dialog_outcome_pending', 'act', intent=report)
                        assert evaluate(lab, task, 'actions') == []
                finally:
                    task.stop()

        assert before == lab.pages()
        print(
            json.dumps(
                dict(
                    cases=8,
                    auto_layers=2,
                    late_banner=True,
                    ignored_passive=True,
                    repeat_clicks=0,
                    foreign_proof_accepted=0,
                    sensitive_actions=0,
                    cleanup=True,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
