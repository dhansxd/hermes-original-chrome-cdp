"""V14: the isolated site receives a submit, but the real Harness client times out."""

import json
import sys
import time
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from isolated_chrome import Handler, browser, server
from original_engine.task import Identity, Task
from original_engine.harness import EngineError
from original_engine.distribution import Distribution
from site_packages import install_site


class Slow(Handler):
    submissions = 0
    answered = threading.Event()
    release = threading.Event()
    rendered = threading.Event()

    def reply(self, data):
        self.send_response(200)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Content-Type', 'text/html')
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != '/submit':
            return self.send_error(404)
        Slow.submissions += 1
        # Hold the actual site's synchronous event handler beyond the client time limit.
        time.sleep(2.5)
        self.reply(b'accepted')
        Slow.answered.set()

    def do_GET(self):
        if self.path == '/rendered':
            Slow.rendered.set()
            return self.reply(b'ok')
        if self.path == '/status':
            return self.reply(b'confirmed' if Slow.release.is_set() else b'pending')
        self.reply(b"""<!doctype html><html lang="en"><header data-account="team">Owner</header>
        <main data-item="record"><button id="save">Commit test record</button>
        <output role="status">Not submitted</output></main>
        <script>
        async function check(){
          if(await (await fetch('/status')).text()==='confirmed'){
            document.querySelector('output').innerText='Receipt confirmed';
            await fetch('/rendered');
          }else setTimeout(check,100);
        }
        document.getElementById('save').onclick=()=>{
          const req=new XMLHttpRequest();
          req.open('POST','/submit',false);
          req.send();
          check();
        };
        </script></html>""")


def run(runtime):
    with (
        TemporaryDirectory() as folder,
        browser() as lab,
        server(Slow) as url,
        lab.task() as first,
        lab.task() as second,
    ):
        root = Path(folder)
        python = Distribution(runtime).python()
        task = Task(Identity(root, 'chat', 'one', 'local', 'Default'), python, first)
        peer = Task(Identity(root, 'other', 'two', 'local', 'Default'), python, second)
        spec = dict(
            origin=url,
            action='record.commit',
            label='Commit test record',
            expect='Receipt confirmed',
            account='team',
            object='record',
            effect='submit',
            event='attempt-one',
        )
        try:
            source = root / 'package'
            source.mkdir()
            item = {
                'selectors': ['#save'],
                'account': {'selector': 'header', 'attribute': 'data-account'},
                'target': {'selector': 'main', 'attribute': 'data-item'},
            }
            manifest = dict(
                format=2, id='records', version='1', origins=[url], controls={spec['action']: item}
            )
            (source / 'manifest.json').write_text(json.dumps(manifest))
            with task.router.view.activate():
                install_site(lambda *_: True, source)
            target = task.perform('open', url=url)['target']
            peer.perform('open', url=url)
            task.engine.timeout = 1.2
            try:
                task.perform('act', intent=spec)
            except EngineError as e:
                assert str(e) == 'outcome_unknown'
            else:
                raise AssertionError('client did not time out')
            assert task.phase == 'unconfirmed' and task.engine.aborted.is_set()
            assert Slow.submissions == 1 and not Slow.answered.is_set()
            task.engine.timeout = 15
            assert Slow.answered.wait(5)
            for key in ('object', 'account', 'event', 'expect', 'label', 'action'):
                try:
                    task.perform('act', intent=dict(spec, **{key: 'other'}))
                except EngineError as exc:
                    assert str(exc) == 'task_unconfirmed'
                else:
                    raise AssertionError('changed receipt matched')
            other = peer.perform('act', intent=spec)
            assert other['status'] == 'held' and Slow.submissions == 1
            check = task.perform('act', intent=spec)
            assert check['status'] == 'held' and check['route'] == 'reconcile' and check['submits'] == 0, (
                check
            )
            assert task.phase == 'unconfirmed' and task.engine.target == target
            Slow.release.set()
            assert Slow.rendered.wait(4)
            done = task.perform('act', intent=spec)
            assert done['success'] and done['route'] == 'reconcile' and done['submits'] == 0, done
            assert task.phase == 'active' and task.engine.target == target
            assert peer.perform('act', intent=spec)['status'] == 'verified'
            assert Slow.submissions == 1
            print(
                json.dumps(
                    dict(
                        actual_client_timeout=True,
                        held=True,
                        blocked_changes=6,
                        peer_checked=True,
                        reconciled=True,
                        submissions=Slow.submissions,
                    )
                )
            )
        finally:
            task.stop()
            peer.stop()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
