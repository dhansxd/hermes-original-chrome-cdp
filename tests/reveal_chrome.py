"""A scroll is never evidence of an action and must not authorize a second click."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import browser, Handler, server
from overlays_chrome import evaluate
from private_chrome import local_tls
from original_engine.distribution import Distribution
from original_engine.task import Task, Identity


class Site(Handler):
    def do_GET(self):
        body = b"""<!doctype html><meta charset=utf-8>
        <style>html{scroll-behavior:smooth}body{height:3000px}a{position:absolute;top:1500px}</style>
        <h1>Welcome</h1><a href="/catalogue" id="link">Catalogue</a>
        <script>
        window.counts=[0,0];
        const item=document.getElementById('link');
        const title=document.querySelector('h1');
        document.addEventListener('click',e=>{
          e.preventDefault();counts[1]++;title.innerText='Catalogue ready';
        });
        const kind=location.search.slice(1);
        if(kind==='external')item.href='https://other.example/';
        if(kind==='popup')item.target='_blank';
        if(kind==='disabled')item.setAttribute('aria-disabled','true');
        if(kind==='form'){
          const f=document.body.appendChild(document.createElement('form'));f.append(item);
        }
        if(kind==='inside')item.style.top='128px';
        const cover=()=>{
          const el=document.body.appendChild(document.createElement('div'));
          el.style='position:fixed;inset:0;background:white;z-index:9';
        };
        if(kind==='inside')cover();
        window.addEventListener('scroll',()=>{
          counts[0]++;
          if(kind==='moved')item.style.top='2500px';
          if(kind==='href')item.href='/other';
          if(kind==='route')history.replaceState({},'','?changed');
          if(kind==='covered')cover();
          if(kind==='dialog')document.body.insertAdjacentHTML('beforeend','<div role=dialog>Choice</div>');
          if(kind==='duplicate')item.after(item.cloneNode(true));
          if(kind==='missing')item.remove();
          if(kind==='effect')title.innerText='Catalogue ready';
        },{once:true});
        </script>"""
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(runtime):
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable home required')
    with (
        TemporaryDirectory() as tmp,
        local_tls() as (tls, pin),
        browser(local_cert_pin=pin) as lab,
        server(Site, tls=tls) as site,
    ):
        before = lab.pages()
        python = Distribution(runtime).python()
        intent = dict(
            origin=site, action='catalogue.view', label='Catalogue', role='link', expect='Catalogue ready'
        )
        no_scroll = ('inside', 'disabled', 'popup', 'form', 'external')
        changed = ('covered', 'moved', 'dialog', 'href', 'route', 'missing', 'effect', 'duplicate')
        cases = ('cold', 'warm') + no_scroll + changed
        for case in cases:
            with lab.task() as relay:
                task = Task(Identity(Path(tmp), 'owner', case, 'local', 'Default'), python, relay)
                try:
                    task.perform('open', url=site + '/start?' + case)
                    calls = []
                    original = task.engine.ui

                    def ui(spec):
                        reply = original(spec)
                        if spec['mode'] == 'act':
                            calls.append(reply['status'])
                            if reply['status'] == 'revealed':
                                assert '/catalogue' not in str(reply)
                        return reply

                    task.engine.ui = ui
                    result = task.perform('act', intent=intent)
                    counts = evaluate(lab, task, 'counts')
                    if case in ('cold', 'warm'):
                        assert result['success'] and result['route'] == (
                            'dom' if case == 'cold' else 'learned'
                        ), (case, result)
                        assert calls == ['revealed', 'dispatched'] and counts == [1, 1], (case, calls, counts)
                    else:
                        assert not result['success'] and 'learning' not in result, (case, result)
                        assert counts == [int(case in changed), 0], (case, calls, counts)
                        if case in changed:
                            assert len(calls) == 2 and calls[0] == 'revealed', (case, calls)
                    assert not task.popup()
                    if case == 'warm':
                        entries = task.router.catalog.list(site)
                        assert (
                            len(entries) == 1
                            and entries[0]['state'] == 'active'
                            and entries[0]['successes'] == 2
                        )
                finally:
                    task.stop()
            assert lab.pages() == before
    print(
        json.dumps(
            dict(
                cases=len(cases),
                verified=2,
                held_after_scroll=len(changed),
                no_scroll=len(no_scroll),
                unintended_clicks=0,
                cleanup=True,
            )
        )
    )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
