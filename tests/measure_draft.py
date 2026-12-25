"""V38: unchanged Hermes dispatcher, test user opens one local report, reversible draft site.

Use a separate process for each pin. A caller may supply only a plugin checkout,
a pinned runtime, a count and an execution mode; no arbitrary URLs or scripts.
"""

import argparse
import json
import os
import re
import sys
import threading
import time

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from measure_start import READY, Task, TestSession, browser, set_approval_callback, test_host
from isolated_chrome import Handler, server
from private_window import wait


class Reports(Handler):
    guard = threading.Lock()
    writes = undone = 0
    has_draft = False

    def answer(self, content, code=200):
        data = content.encode()
        self.send_response(code)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path != '/report':
            return self.answer('', 404)
        self.answer("""<!doctype html><html lang="en"><title>Reports</title>
          <header data-account="team">Demo team</header><main data-item="record">
          <button id="read">Report</button><button id="save" disabled>Save draft</button>
          <output role="status">Not viewed</output></main>
          <script>
          const receipt=document.querySelector('output');
          const read=document.querySelector('#read'),save=document.querySelector('#save');
          window.views=0;
          read.onclick=()=>{window.views++;receipt.innerText='Report ready';save.disabled=false};
          save.onclick=async()=>{
             save.disabled=true;
             const result=await fetch('/draft',{method:'POST'});
             if(result.status===201)receipt.innerText='Draft ready';
          }
          </script></html>""")

    def do_POST(self):
        if self.path != '/draft':
            return self.answer('', 404)
        with Reports.guard:
            Reports.writes += 1
            if Reports.has_draft:
                return self.answer('', 409)
            Reports.has_draft = True
        self.answer('created', 201)

    def do_DELETE(self):
        if self.path != '/draft':
            return self.answer('', 404)
        with Reports.guard:
            if not Reports.has_draft:
                return self.answer('', 404)
            Reports.has_draft = False
            Reports.undone += 1
        self.answer('', 204)


def native_steps(origin):
    assert re.fullmatch(r'http://127[.]0[.]0[.]1:[0-9]+', origin)

    def step(button, prior, expected):
        expression = f"""(()=>{{
          if(location.origin!=={json.dumps(origin)}||location.pathname!=='/report'||
            document.querySelector('header').dataset.account!=='team'||
            document.querySelector('main').dataset.item!=='record'||
            document.querySelector('output').innerText!=={json.dumps(prior)})return false;
          const button=document.querySelectorAll('#{button}');
          if(button.length!==1||button[0].disabled)return false;
          button[0].click();
          return true
        }})()"""
        return f"""import time

assert js({expression!r})
deadline=time.monotonic()+3
while js("document.querySelector('output').innerText")!={expected!r}:
    assert time.monotonic()<deadline
    time.sleep(0.05)
print('OC_CHECKED')"""

    return step('read', 'Not viewed', 'Report ready'), step('save', 'Report ready', 'Draft ready')


def bind_package(provider, origin, root, run_js):
    package = {
        'format': 2,
        'id': 'reports',
        'version': '1',
        'origins': [origin],
        'controls': {
            'reports.open': {'selectors': ['#read']},
            'save_draft': {
                'selectors': ['#save'],
                'account': {'selector': 'header', 'attribute': 'data-account'},
                'target': {'selector': 'main', 'attribute': 'data-item'},
            },
        },
    }
    path = root / 'reports'
    path.mkdir()
    (path / 'manifest.json').write_text(json.dumps(package))
    (task,) = provider.independent.values()
    view = task.router.view
    with view.activate():
        sys.modules[type(view).__module__].install_site(run_js, path)


def trial(args, provider, lab, home, origin):
    rows = []
    before = lab.pages()
    independent = args.mode == 'independent'
    read_code, save_code = native_steps(origin)
    approved = {"browser_exec <<'PY'\n" + body + '\nPY' for body in (READY, read_code, save_code)}

    def approved_read_and_save(code, description, **kwargs):
        return 'once' if code in approved else 'deny'

    def readout(client, verb, event):
        if not independent:
            assert 'OC_CHECKED' in client.run(read_code if verb == 'read' else save_code)
            return
        if verb == 'read':
            intent = dict(origin=origin, action='reports.open', label='Report', expect='Report ready')
        else:
            intent = dict(
                origin=origin,
                action='save_draft',
                label='Save draft',
                expect='Draft ready',
                account='team',
                object='record',
                event=event,
                effect='draft',
            )
        result = client.call('original_chrome', action='act', intent=intent)
        assert result['route'] == 'control' and result['status'] == 'verified', result.get('status')

    wire = lab.control
    set_approval_callback(approved_read_and_save)
    try:
        for sample in range(args.count):
            client = Task(home)
            target = None
            window = None
            try:
                for phase in ('cold', 'warm'):
                    start = time.perf_counter()
                    if independent:
                        reply = client.call('original_chrome', action='inspect')
                        assert reply['state']['ready'] == 'complete'
                    else:
                        assert 'OC_READY' in client.run(READY)
                    ready = time.perf_counter() - start
                    # Outside the timed tool steps: the test operator opens a controlled report.
                    (session,) = provider.sessions.values()
                    if phase == 'cold':
                        (target,) = (p['targetId'] for p in session._inventory() if p['type'] == 'page')
                    assert target and lab.pages() == before | {target}
                    if independent:
                        assert reply['target'] == target
                        (task,) = provider.independent.values()
                        code = Path(sys.modules[type(task).__module__].__file__).resolve()
                        assert code.is_relative_to(args.source.resolve())

                    sid = wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
                    try:

                        def probe(expression):
                            response = wire.call(
                                'Runtime.evaluate',
                                dict(expression=expression, returnByValue=True, awaitPromise=True),
                                sid,
                                timeout=4,
                            )
                            assert 'exceptionDetails' not in response
                            return response['result'].get('value')

                        event = f'{sample}-{phase}'
                        page = origin + '/report'
                        wire.call('Page.navigate', dict(url=page), sid)
                        wait(lambda: probe("document.readyState==='complete' && window.views===0"))
                        if not sample and phase == 'cold' and independent:
                            bind_package(provider, origin, home.parent, probe)
                        t0 = time.perf_counter()
                        readout(client, 'read', event)
                        t1 = time.perf_counter()
                        readout(client, 'save', event)
                        t2 = time.perf_counter()
                        assert probe("[views,document.querySelector('output').innerText]") == [
                            1,
                            'Draft ready',
                        ]
                        assert probe("fetch('/draft',{method:'DELETE'}).then(r=>r.status)") == 204
                        pages = lab.pages() - before
                        assert pages == {target}
                        win = wire.call('Browser.getWindowForTarget', dict(targetId=target))['windowId']
                        if window is None:
                            window = win
                        assert win == window and target in session.owned_pages
                        rows.append(
                            dict(
                                sample=sample + 1,
                                phase=phase,
                                ready=round(ready * 1000, 2),
                                read=round((t1 - t0) * 1000, 2),
                                save=round((t2 - t1) * 1000, 2),
                                first=round((ready + t1 - t0) * 1000, 2),
                                windows=1,
                                tabs=len(pages),
                            )
                        )
                    finally:
                        wire.call('Target.detachFromTarget', dict(sessionId=sid))
            finally:
                client.end()
            assert not provider.sessions and lab.pages() == before
    finally:
        set_approval_callback(None)
    return rows


def run(args):
    if os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires isolated test HOME')
    settings = (
        dict(execution_mode=args.mode, engine_runtime=str(args.runtime.resolve()))
        if args.mode == 'independent'
        else {}
    )
    with (
        TemporaryDirectory() as folder,
        browser(initialized=True) as lab,
        server(Reports) as origin,
        patch.dict(os.environ, HERMES_INTERACTIVE='1'),
    ):
        home = Path(folder) / 'host'
        with test_host(home, args.source.resolve(), settings=settings) as provider:
            # Enable the host's supported local development setting only in this newly
            # created, disposable test home. Only reviewed scripts for our own server
            # are accepted, Chrome has no external DNS, and no model is connected.
            assert re.fullmatch(r'http://127[.]0[.]0[.]1:[0-9]+', origin)
            config_path = home / 'config.yaml'
            config = config_path.read_text()
            assert config.startswith('browser:\n')
            config_path.write_text(config.replace('browser:\n', 'browser:\n  allow_private_urls: true\n', 1))
            provider.data = lab.data
            module = sys.modules[type(provider).__module__]
            assert Path(module.__file__).resolve().is_relative_to(args.source.resolve())

            class Session(module.ChromeSession):
                _open_seed = TestSession._open_seed
                _identity = TestSession._identity
                _recover_mac_cleanup = TestSession._recover_mac_cleanup

            def factory(data, profile, **kwargs):
                assert data == lab.data and profile == 'Default' and kwargs.get('desktop') is None
                session = Session(data, profile, **kwargs)
                session.lab = lab
                return session

            with patch.object(module, 'ChromeSession', factory):
                rows = trial(args, provider, lab, home, origin)
            assert (
                len(rows) == args.count * 2
                and Reports.writes == Reports.undone == len(rows)
                and not Reports.has_draft
            )
            print(
                json.dumps(
                    dict(
                        mode=args.mode,
                        n=args.count,
                        posts=Reports.writes,
                        rollbacks=Reports.undone,
                        model_calls=0,
                        rows=rows,
                    )
                )
            )


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('runtime', type=Path)
    parser.add_argument('source', type=Path)
    parser.add_argument('mode', choices=['native', 'independent'])
    parser.add_argument('--count', type=int, default=30)
    run(parser.parse_args())
