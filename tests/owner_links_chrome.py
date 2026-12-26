"""T44–45: one explicit owner link on the chosen tab, exact destination proof and handback."""

import json
import os
import secrets
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from isolated_chrome import Handler, browser, different_profile, server
from profiles import get_profile, live_profile
from private_chrome import local_tls
from private_window import wait
from reading_chrome import tab
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.panel import Panel
from original_engine.task import Identity, Task


class Links(Handler):
    marker = secrets.token_hex(18)
    hits = []

    def do_GET(self):
        path = self.path
        if path.startswith('/visit/'):
            Links.hits.append(path)
        if path == '/visit/redirect':
            self.send_response(302)
            self.send_header('Location', '/different')
            self.end_headers()
            return
        if path.startswith('/from/'):
            href = path.replace('/from/', '/visit/', 1)
            label = 'Help'
        else:
            href = '/home'
            label = 'Home'
        name = 'Other' if path == '/visit/wrong' else self.marker
        account = '' if 'public' in path else f'<p aria-label="Account">{name}</p>'
        overlay = '<dialog open>Waiting</dialog>' if path == '/visit/modal' else ''
        content = f"""<!doctype html><meta charset=utf-8><title>{self.marker}</title>
          <style>body{{padding:22px}}a{{display:inline-block;padding:12px}}</style>
          <main>{account}<h1>Laporan</h1><a id="go" href="{href}">{label}</a>
          <button onclick="window.other++">Help</button>{overlay}</main>
          <script>window.other=0;document.addEventListener('click',()=>sessionStorage.steps=1+Number(sessionStorage.steps||0),true)</script>""".encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html;charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(content)


def run(runtime):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires disposable test host')
    python = Distribution(runtime).python()
    cases = (
        'public',
        'direct',
        'secondary',
        'retained',
        'wrong',
        'redirect',
        'modal',
        'stale',
        'public-reload',
        'chain',
        'lost',
        'profile-change',
    )
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(initialized=True, local_cert_pin=pin) as lab,
        server(Links, tls=tls) as site,
    ):
        before = lab.pages()
        for case in cases:
            with (
                lab.task() as relay,
                patch(
                    'original_engine.reading._native_ready',
                    side_effect=lambda r, t, *, report=False: r is relay and t in relay.owned_pages,
                ),
            ):
                if case == 'profile-change':
                    relay.check_device = live_profile(get_profile('Default', lab.data), lab.data)
                task = Task(Identity(Path(tmp) / case, 'session', case, 'local', 'Default'), python, relay)
                try:
                    chosen = task.perform('open', url=site + '/from/' + case)['target']
                    agent = (
                        task.perform('new_tab', url=site + '/agent')['target']
                        if case in ('secondary', 'retained', 'lost')
                        else chosen
                    )
                    js = tab(lab, chosen)
                    start = js('Number(sessionStorage.steps||0)')
                    panel = Panel(task, '42', revoke=lambda _: None)
                    ctl = panel.bind(1, 1)
                    panel.view()

                    def cmd(kind, **kwargs):
                        return ctl.receive('42', kind, dict(revision=panel.seq, **kwargs))

                    def preview():
                        body = cmd('preview')
                        assert all(
                            s not in body
                            for s in ('/visit/', '/from/', Links.marker, chosen, 'salt', 'stamp')
                        )
                        return json.loads(body)

                    def offer():
                        frame = preview()
                        verbs = [v for v, _ in frame['choices']]
                        assert verbs.count('follow') == 1, verbs
                        return dict(revision=panel.seq, serial=frame['serial'], index=verbs.index('follow'))

                    def step(data):
                        return ctl.receive('42', 'read_step', data)

                    def held():
                        assert cmd('resume') == 'reconcile' and task.phase == 'paused'
                        try:
                            task.perform('inspect')
                        except EngineError as e:
                            assert str(e) == 'task_paused'
                        else:
                            raise AssertionError('agent writer was released')

                    assert cmd('pause') == 'paused'
                    if agent != chosen:
                        assert cmd('select', slot=panel.slots[chosen]) == 'selected'
                    assert cmd('takeover') == 'taken'
                    current = offer()
                    assert step(dict(current, url=site + '/other')) == 'stale'
                    assert ctl.receive('43', 'read_step', current) == 'not_authorized'
                    if case == 'profile-change':
                        # Reproduce a change during the last native window check,
                        # after the document has already been scoped for the step.
                        with ExitStack() as stack:

                            def changed(r, t, *, expected=chosen):
                                assert r is relay and t == expected
                                if probe.call_count == 1:
                                    stack.enter_context(different_profile(lab))
                                return True

                            with patch('original_engine.reading._native_ready', side_effect=changed) as probe:
                                result = step(current)
                            assert probe.called
                            assert result == 'reconcile' and task.phase == 'paused'
                            assert cmd('preview') == 'hidden'
                        assert step(current) == 'stale'
                        assert js('Number(sessionStorage.steps||0)') == start, 'owner link was clicked'
                        assert '/visit/profile-change' not in Links.hits
                        assert not task._handoff.visits and not task._handoff.views
                        assert cmd('resume') == 'resumed'
                        continue
                    if case == 'stale':
                        for expr in (
                            "go.href='/different'",
                            "go.target='_blank'",
                            "go.download='file'",
                            "go.setAttribute('ping','/track')",
                            "go.href='https://example.com/'",
                            "go.href='/visit/stale?secret=test'",
                            "go.setAttribute('onclick','return false')",
                            "go.setAttribute('aria-label','Other')",
                            "go.setAttribute('aria-disabled','true')",
                            "go.insertAdjacentHTML('afterend','<a href=/another>Help</a>')",
                            "document.querySelector('p').textContent='Changed'",
                            "document.body.insertAdjacentHTML('beforeend','<dialog open>Confirm</dialog>')",
                        ):
                            current = offer()
                            assert js(expr + ';true')
                            assert step(current) == 'reconcile', expr
                            assert step(current) == 'stale' and js('Number(sessionStorage.steps||0)') == start
                            js('window.oldDoc=true;location.reload();true')
                            wait(
                                lambda: js(
                                    "!window.oldDoc && document.readyState==='complete' && !!document.getElementById('go')"
                                )
                            )
                        assert not Links.hits.count('/visit/stale')
                        assert cmd('resume') == 'resumed'
                        continue
                    result = step(current)
                    assert step(current) == 'stale'
                    wait(
                        lambda: js(
                            "document.readyState==='complete' && !location.pathname.startsWith('/from/')"
                        )
                    )
                    assert (
                        Links.hits.count('/visit/' + case) == 1
                        and js('Number(sessionStorage.steps)') == start + 1
                    )
                    assert task.phase == 'paused' and task.engine.target == agent and js('other===0')
                    assert task.router.catalog.list(site) == []
                    if case in ('wrong', 'redirect', 'modal'):
                        assert result == 'reconcile', result
                        assert cmd('preview') == 'hidden'
                        held()
                        assert ctl.receive('42', 'cancel') == 'closed'
                        panel.close()
                        panel = Panel(task, '42', revoke=lambda _: None)
                        ctl = panel.bind(2, 2)
                        held()
                        if case == 'modal':
                            assert js('document.querySelector("dialog").close();true')
                            assert cmd('resume') == 'resumed'
                        else:
                            assert cmd('stop') == 'stopped'
                    else:
                        assert result == 'view_changed', result
                        assert panel.view()['change_slot'] == panel.slots[chosen] and panel.view()['followed']
                        assert Links.marker not in ctl.receive('42', 'status')
                        if case == 'public-reload':
                            js('window.oldDoc=true;location.reload();true')
                            wait(
                                lambda: js(
                                    "!window.oldDoc && document.readyState==='complete' && !!document.querySelector('h1')"
                                )
                            )
                            assert (
                                Links.hits.count('/visit/' + case) == 2
                                and js('Number(sessionStorage.steps)') == start + 1
                            )
                            held()
                            assert cmd('preview') == 'hidden'
                            assert cmd('stop') == 'stopped'
                            continue
                        if case == 'chain':
                            nxt = offer()
                            assert step(nxt) == 'view_changed' and step(nxt) == 'stale'
                            assert (
                                js("location.pathname==='/home'")
                                and js('Number(sessionStorage.steps)') == start + 2
                            )
                        if case == 'lost':
                            lab.control.call('Target.closeTarget', dict(targetId=chosen))
                            wait(lambda: chosen not in relay.owned_pages)
                            assert cmd('select', slot=panel.slots[agent]) == 'selected'
                            held()
                            assert cmd('stop') == 'stopped'
                            continue
                        if case == 'secondary':
                            assert tab(lab, agent)('location.pathname') == '/agent'
                            assert cmd('select', slot=panel.slots[agent]) == 'selected'
                            assert js("document.querySelector('p').textContent='Other';true")
                            held()
                            assert js(
                                "document.querySelector('p').textContent="
                                + json.dumps(Links.marker)
                                + ';true'
                            )
                        assert cmd('resume') == 'resumed'
                        count = len(Links.hits)
                        try:
                            task.perform('open', url=site + '/visit/' + case)
                        except EngineError as exc:
                            assert str(exc) == 'inspect_after_takeover'
                        else:
                            raise AssertionError('stale navigation admitted after handback')
                        assert len(Links.hits) == count
                        if case == 'retained':
                            # Retain the owner's other tab. That tab and the original
                            # agent tab must both survive the real Chrome readiness probe.
                            relay.kept_target = chosen
                            assert task.hold('parked', target=chosen) and panel.closed
                            assert task.resume('session', 'parked')
                            assert task.engine.target == agent and relay.kept_target == chosen
                        if case in ('secondary', 'retained'):
                            try:
                                task.perform('inspect', target=chosen)
                            except EngineError as exc:
                                assert str(exc) == 'inspect_after_takeover'
                            else:
                                raise AssertionError('cross-tab read consumed a pending handback')
                            assert task.engine.target == agent == panel.target and task._handback
                        reply = task.perform('inspect')
                        key = 'agent_tab' if chosen == agent else 'other_tabs'
                        assert reply['target'] == agent and reply['handback'] == {key: 'navigation_verified'}
                        assert 'handback' not in task.perform('inspect')
                        assert task._handoff is None
                        if case in ('secondary', 'retained'):
                            selected = task.perform('inspect', target=chosen)
                            assert selected['target'] == chosen and 'handback' not in selected
                            assert len(Links.hits) == count
                            if case == 'secondary':
                                assert panel.target == chosen
                            else:
                                assert task.panel is None and task.engine.target == chosen
                    assert Links.hits.count('/visit/' + case) == 1
                finally:
                    task.stop()
            assert lab.pages() == before
        assert lab.pages() == before
    print(
        json.dumps(
            dict(
                cases=len(cases),
                visits=len(Links.hits) - 1,
                deliberate_reload=1,
                second_link=1,
                cross_tab_held=2,
                switch_after_read=2,
                retained_handback=1,
                stale_changes=12,
                profile_changes_denied=1,
                submitted=0,
                duplicates=0,
                owner_only=True,
                cleanup=True,
            )
        )
    )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
