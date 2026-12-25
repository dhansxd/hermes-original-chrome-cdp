"""Decisions belong to a single task and document. Real disposable Google Chrome, loopback TLS."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import Handler, browser, server
from private_chrome import local_tls
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.task import Task, Identity
from original_engine.continuity import wait_for
from original_engine.private_session import prompt


class Site(Handler):
    def do_GET(self):
        html = """<!doctype html><meta charset="utf-8"><title>Decision</title>
           <style>aside,section{position:fixed;bottom:8px;right:16px;padding:8px;background:white}
           dialog{min-width:200px} dialog#base{width:280px} .one{left:5px;right:auto}</style>
           <script>window.actions=[];function mark(key){actions.push(key)}</script>
           <button onclick="mark('report');out.innerText='Report ready'">Report</button>
           <h1 id="out">Welcome</h1><h2 id="proof"></h2>
           <div role="status">Connected</div><div role="alert">Update available</div>"""
        if self.path == '/stack':
            html += """
                <dialog id="base" aria-label="Cookies">
                  <h2 id="saved"></h2>
                  <button onclick="mark('base');base.close();proof.innerText='Saved'">Necessary</button>
                </dialog>
                <dialog id="detail" aria-labelledby="title">
                  <h2 id="title">Privacy options</h2>
                  <button onclick="mark('detail');detail.close();saved.innerText='Reviewed'">Back</button>
                </dialog>
                <script>base.showModal();detail.showModal()</script>"""
        elif self.path == '/two':
            html += """
               <aside role="dialog" aria-label="Cookies" class="one">
                 <button onclick="mark('one')">Necessary</button></aside>
               <aside role="dialog" aria-label="Other">
                 <button onclick="mark('other')">OK</button></aside>"""
        elif self.path == '/passive':
            html += '<aside popover="manual" id="toast">Read only</aside><script>toast.showPopover()</script>'
        elif self.path in ('/cookie', '/sensitive', '/delayed', '/late', '/repeat', '/changed', '/after'):
            if self.path == '/sensitive':
                html += '<input type="password" aria-label="Document">'
            dismiss = """mark('cookie');this.parentElement.remove();proof.innerText='Saved'"""
            if self.path == '/delayed':
                dismiss = """mark('cookie');this.parentElement.remove();setTimeout(()=>proof.innerText='Saved',380)"""
            if self.path == '/late':
                dismiss = """mark('cookie');this.parentElement.remove()"""
            if self.path == '/repeat':
                dismiss = """mark('cookie')"""
            banner = f"""<section role="region" aria-label="Cookies">
               <button onclick="{dismiss}">Necessary</button>
               <button onclick="mark('wrong')">All</button></section>"""
            if self.path in ('/changed', '/after'):
                html += f'<template>{banner}</template>'
                if self.path == '/after':
                    html += """<script>document.querySelector('button').addEventListener('click',()=>{
                        document.body.append(document.querySelector('template').content.cloneNode(true))
                    })</script>"""
            else:
                html += banner
        elif self.path == '/permission':
            html += (
                '<aside role="alert" aria-label="Permission"><button onclick="mark(1)">Allow</button></aside>'
            )
        else:
            return self.send_error(404)
        body = html.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)


def evaluate(lab, task, js):
    wire = lab.control
    sid = wire.call('Target.attachToTarget', dict(targetId=task.engine.target, flatten=True))['sessionId']
    try:
        reply = wire.call('Runtime.evaluate', dict(expression=js, returnByValue=True), sid)
        assert 'exceptionDetails' not in reply
        return reply['result'].get('value')
    finally:
        wire.call('Target.detachFromTarget', dict(sessionId=sid))


def blocked(task, reason, action, **kwargs):
    try:
        state = task.perform(action, **kwargs)
    except EngineError as e:
        assert str(e) == reason, str(e)
    else:
        assert not state['success'] and state['status'] == reason, state


def rules(origin):
    return {
        origin: {
            'Privacy options': dict(button='Back', expect='Reviewed'),
            'Cookies': dict(button='Necessary', expect='Saved'),
        }
    }


def run(runtime):
    python = Distribution(runtime).python()
    with (
        TemporaryDirectory() as folder,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as origin,
    ):
        root = Path(folder).resolve()

        def make(name, relay):
            return Task(Identity(root, 'owner', name, 'local', 'Default'), python, relay)

        report = dict(origin=origin, action='reports.open', label='Report', expect='Report ready')
        base = dict(origin=origin, action='dialog.choose', area='Cookies', label='Necessary', expect='Saved')
        top = dict(base, area='Privacy options', label='Back', expect='Reviewed')
        before = lab.pages()
        with lab.task() as a, lab.task() as b:
            task, peer = make('main', a), make('peer', b)
            try:
                result = task.perform('open', url=origin + '/cookie')
                blocked(task, 'dialog_pending', 'act', intent=report)
                assert result['state']['interruption'] == 'dialog_pending'
                assert evaluate(lab, task, 'actions') == []
                assert peer.perform('open', url=origin + '/passive')['success']
                assert peer.perform('act', intent=report)['success']
                assert evaluate(lab, peer, 'actions') == ['report']
                blocked(task, 'dialog_pending', 'open', url=origin + '/passive')
                task.router.dialog_preferences = rules(origin)
                blocked(task, 'dialog_needs_decision', 'act', intent=dict(base, label='All'))
                assert task.perform('act', intent=base)['success']
                assert evaluate(lab, task, 'actions') == ['cookie']
                task.router.dialog_preferences = {}
                task.perform('open', url=origin + '/stack')
                task.router.dialog_preferences = rules(origin)
                blocked(task, 'dialog_conflict', 'act', intent=base)
                assert evaluate(lab, task, 'actions') == []
                first = task.perform('act', intent=top)
                assert first['success'] and first['interruption'] == 'dialog_pending', first
                assert evaluate(lab, task, 'actions') == ['detail']
                assert task.perform('act', intent=base)['success']
                assert task.perform('act', intent=base)['success']
                assert evaluate(lab, task, 'actions') == ['detail', 'base']
                task.perform('open', url=origin + '/two')
                blocked(task, 'ambiguous_dialog', 'act', intent=base)
                assert evaluate(lab, task, 'actions') == []
            finally:
                task.stop()
                peer.stop()
        for name in ('permission', 'sensitive'):
            with lab.task() as relay:
                task = make(name, relay)
                try:
                    task.perform('open', url=origin + '/' + name)
                    blocked(task, 'dialog_pending', 'act', intent=report)
                    if name == 'sensitive':

                        def present(_):
                            raise AssertionError('input before decision')

                        try:
                            prompt(
                                task,
                                'owner',
                                dict(origin=origin, field='Document', kind='password', purpose='document'),
                                present,
                            )
                        except EngineError as e:
                            assert str(e) in ('dialog_pending', 'private_field_unavailable'), str(e)
                        else:
                            raise AssertionError('unrelated decision ignored')
                    outcome = wait_for(task, dict(origin=origin, expect='Welcome', seconds=1), interval=0.1)
                    assert outcome['status'] == 'expired' and outcome['submits'] == 0, outcome
                    assert evaluate(lab, task, 'actions') == []
                finally:
                    task.stop()
        assert before == lab.pages()
        print(
            json.dumps(
                dict(
                    banner=True,
                    stack_actions=2,
                    replays=0,
                    ambiguous_denied=True,
                    peer=True,
                    passive=True,
                    private_blocked=True,
                    underlying_clicks=0,
                    cleanup=True,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
