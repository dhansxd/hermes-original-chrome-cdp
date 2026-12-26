"""Owner reading on disposable HTTPS pages only. No desktop or production Telegram session."""

import json
import os
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from isolated_chrome import Handler, browser, server
from private_chrome import local_tls
from private_window import wait
from original_engine.task import Task, Identity
from original_engine.distribution import Distribution
from original_engine.panel import Panel
from original_engine.harness import EngineError


class Page(Handler):
    marker = secrets.token_hex(22)

    def do_GET(self):
        body = f"""<!doctype html><meta charset="utf-8"><title>{self.marker}</title>
        <style>body{{margin:32px;font:18px system-ui}}summary{{padding:8px}}
          section{{height:160vh}}</style>
        <main><p aria-label="Akun">{self.marker}</p><h1>Laporan</h1>
        <details id="report"><summary>Detail</summary><h2>Ringkasan</h2></details>
        <details><summary>{self.marker}</summary></details>
        <section><button>Berikutnya</button></section><h2>Hasil</h2></main>
        <script>window.presses=0;window.openings=0;
        document.addEventListener('click',()=>presses++,true);
        report.addEventListener('toggle',()=>{{if(report.open)openings++}});
        window.scrollBy=()=>{{throw Error('page world')}}</script>""".encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html;charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def tab(lab, target):
    wire = lab.control
    sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']

    def js(expression):
        data = wire.call('Runtime.evaluate', dict(expression=expression, returnByValue=True), sid)
        assert 'exceptionDetails' not in data
        return data['result'].get('value')

    return js


def run(runtime):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable test host required')
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Page, tls=tls) as site,
        server(Page, tls=tls) as other,
        lab.task() as relay,
    ):
        task = Task(
            Identity(Path(tmp), 'session', 'read', 'local', 'Default'), Distribution(runtime).python(), relay
        )
        try:
            selected = task.perform('open', url=other + '/' + Page.marker)['target']
            agent = task.perform('new_tab', url=site + '/current')['target']
            panel = Panel(task, '42', revoke=lambda p: None)
            ctl = panel.bind(100, 100)
            panel.view()
            js = tab(lab, selected)
            current = tab(lab, agent)
            state = 'JSON.stringify([scrollY,report.open,presses,openings])'
            original = current(state)

            def cmd(name, **params):
                return ctl.receive('42', name, dict(revision=panel.seq, **params))

            def sample():
                raw = cmd('preview')
                assert Page.marker not in raw and selected not in raw and agent not in raw
                assert 'stamp' not in raw and 'salt' not in raw
                return json.loads(raw)

            def offer(name):
                frame = sample()
                assert frame['site'] == other and frame['choices']
                index = next(i for i, op in enumerate(frame['choices']) if op[0] == name)
                return dict(revision=frame['revision'], serial=frame['serial'], index=index)

            def apply(data):
                return ctl.receive('42', 'read_step', data)

            assert cmd('takeover') == 'reconcile' and task.phase == 'active'
            assert cmd('pause') == 'paused'
            assert cmd('select', slot=panel.slots[selected]) == 'selected'
            # Headless has no AX identity. The real guard must refuse, even when the DOM is clean.
            assert cmd('takeover') == 'reconcile'
            assert 'choices' not in sample()

            def clear_window(session, target, *, report=False):
                return session is relay and target in (agent, selected) and target in relay.owned_pages

            with patch('original_engine.reading._native_ready', side_effect=clear_window):
                assert cmd('takeover') == 'taken' and panel.view()['takeover']
                data = offer('expand')
                assert ctl.receive('43', 'read_step', data) == 'not_authorized'
                assert apply(dict(data, index=True)) == 'stale'
                assert apply(dict(data, target=agent)) == 'stale'
                assert apply(dict(data, index=-1)) == 'stale'
                assert apply(dict(data, serial=0)) == 'stale'
                assert apply(data) == 'view_changed'
                assert apply(data) == 'stale'
                wait(lambda: js('report.open && openings===1'))
                assert panel.view()['changed'] and panel.view()['change_slot'] == panel.slots[selected]
                assert current(state) == original
                assert apply(offer('collapse')) == 'view_changed' and not js('report.open')
                assert apply(offer('down')) == 'view_changed' and js('scrollY>0')
                assert apply(offer('up')) == 'view_changed' and js('scrollY===0')
                assert js('presses===0 && openings===1')
                assert current(state) == original and task.engine.target == agent
                assert task.router.catalog.list(site) == [] and task.router.catalog.list(other) == []
                try:
                    task.perform('inspect')
                except EngineError as e:
                    assert str(e) == 'task_paused'
                else:
                    raise AssertionError('agent still had the writer')
                data = offer('expand')
                assert cmd('select', slot=panel.slots[agent]) == 'selected'
                assert apply(data) == 'stale' and not current('report.open')
                assert cmd('select', slot=panel.slots[selected]) == 'selected'
                data = offer('expand')
                assert apply(offer('expand') | {'serial': data['serial']}) == 'stale'
                data = offer('expand')
                with patch('original_engine.reading._native_ready', return_value=False):
                    assert apply(data) == 'reconcile' and cmd('preview') == 'hidden'
                assert not js('report.open')
                for html in (
                    '<input type=password>',
                    '<dialog open>Dialog</dialog>',
                    '<iframe></iframe>',
                    '<div style="position:fixed;inset:0;z-index:10"></div>',
                    '<details><summary>Detail</summary></details>',
                ):
                    data = offer('expand')
                    js("document.body.insertAdjacentHTML('beforeend'," + json.dumps(html) + ');true')
                    assert apply(data) == 'reconcile'
                    assert not js('report.open') and apply(data) == 'stale'
                    js('document.body.lastElementChild.remove();true')
                for query in (js, current):
                    data = offer('expand')
                    query("document.querySelector('p').textContent='Other';true")
                    assert apply(data) == 'reconcile' and not js('report.open')
                    query("document.querySelector('p').textContent=" + json.dumps(Page.marker) + ';true')
                data = offer('expand')
                js("history.replaceState({},'', '/changed');true")
                assert apply(data) == 'reconcile' and not js('report.open')
                data = offer('expand')
                assert cmd('resume') == 'resumed' and task.phase == 'active'
                assert apply(data) == 'stale' and not panel.view()['takeover']
                assert task.perform('inspect')['target'] == agent
                assert current(state) == original
                assert cmd('pause') == 'paused' and cmd('takeover') == 'taken'
                data = offer('expand')
                assert ctl.receive('42', 'cancel') == 'closed' and task.phase == 'paused'
                assert apply(data) == 'stale'
                ctl = panel.bind(101, 101)
                assert 'choices' not in sample()
                assert cmd('takeover') == 'taken'
                data = offer('expand')
                lab.control.call('Target.closeTarget', dict(targetId=selected))
                wait(lambda: selected not in relay.owned_pages)
                assert apply(data) == 'stale' and cmd('preview') == 'hidden'
                assert cmd('resume') == 'reconcile' and panel.view()['selection_lost']
                assert current(state) == original and task.phase == 'paused'
                assert cmd('stop') == 'stopped' and apply(data) == 'stale'
                assert task.phase == 'stopped' and task.engine.aborted.is_set()
                # The relay owner performs final cleanup, not a panel action.
                assert relay.close() and not relay.owned_pages
            print(
                json.dumps(
                    dict(
                        changes=4,
                        html_clicks=0,
                        agent_actions=0,
                        owner_only=True,
                        scope_holds=9,
                        stale_denied=True,
                        original_target=True,
                        native_interlock='test',
                        cleanup=True,
                    )
                )
            )
        finally:
            task.stop()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
