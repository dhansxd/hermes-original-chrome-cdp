"""Test-only seeding in two regular Chrome profiles on one disposable data root."""

import json
import secrets
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path

from isolated_chrome import TestSession, connect
from private_window import wait
from private_outcome_chrome import Site
from profiles import list_profiles


class Window:
    def __init__(self, lab, profile, anchor, context):
        self.data, self.ws, self.control = lab.data, lab.ws, lab.control
        self.profile, self.anchor, self.context = profile, anchor, context

    def pages(self):
        return {
            t['targetId']
            for t in self.control.call('Target.getTargets')['targetInfos']
            if t['type'] == 'page' and t['browserContextId'] == self.context
        }


def discover(lab):
    # Only called at startup on the two blank test windows under tests.isolated_chrome.
    assert lab.data.parent.name.startswith('oc-chrome-') and lab.data.parent.parent == Path('/tmp').resolve()
    profiles = {p.id for p in list_profiles(lab.data)}
    assert profiles == {'Default', 'Profile 1'}
    wait(lambda: len(lab.pages()) == 2)
    roots = {}
    wire = lab.control.call
    for target in lab.pages():
        info = wire('Target.getTargetInfo', dict(targetId=target))['targetInfo']
        assert info['url'] in ('chrome://newtab/', 'about:blank')
        sid = wire('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']
        try:

            def path():
                return wire(
                    'Runtime.evaluate',
                    dict(
                        expression='document.getElementById("profile_path")?.textContent', returnByValue=True
                    ),
                    sid,
                )['result'].get('value')

            wire('Page.navigate', dict(url='chrome://version/'), sid)
            wait(path)
            actual = Path(path()).resolve()
            assert actual.parent == lab.data and actual.name in profiles and actual.name not in roots
            roots[actual.name] = Window(lab, actual.name, target, info['browserContextId'])
            wire('Page.navigate', dict(url='about:blank'), sid)
            wait(
                lambda: (
                    wire('Target.getTargetInfo', dict(targetId=target))['targetInfo']['url'] == 'about:blank'
                )
            )
        finally:
            wire('Target.detachFromTarget', dict(sessionId=sid))
    assert set(roots) == profiles and len({w.context for w in roots.values()}) == 2
    return roots


class SharedSession(TestSession):
    def _open_seed(self):
        # Target.createTarget does not address a second regular profile reliably.
        # Use its *test controller's* blank opener, never a browsing or task page.
        view = self.lab
        assert self.profile == view.profile and view.anchor in view.pages()
        wire = view.control.call
        info = wire('Target.getTargetInfo', dict(targetId=view.anchor))['targetInfo']
        assert info['url'] == 'about:blank' and info['browserContextId'] == view.context
        sid = wire('Target.attachToTarget', dict(targetId=view.anchor, flatten=True))['sessionId']
        self.seed_url = 'about:blank#' + secrets.token_hex(18)
        try:
            frame = wire('Page.getFrameTree', {}, sid)['frameTree']['frame']['id']
            world = wire('Page.createIsolatedWorld', dict(frameId=frame), sid)['executionContextId']
            wire(
                'Runtime.evaluate',
                dict(
                    contextId=world,
                    userGesture=True,
                    expression='window.open('
                    + json.dumps(self.seed_url)
                    + ", '_blank', 'popup,noopener');void 0",
                ),
                sid,
            )
            wait(
                lambda: any(
                    t['type'] == 'page'
                    and t.get('url') == self.seed_url
                    and t.get('browserContextId') == view.context
                    for t in wire('Target.getTargets')['targetInfos']
                )
            )
        finally:
            wire('Target.detachFromTarget', dict(sessionId=sid))
        return connect(view.ws, proxy=None, logger=self.logger, max_size=64 * 1024 * 1024)


class FamilySite(Site):
    def do_GET(self):
        if self.path not in ('/entry/0', '/entry/1', '/entry/2'):
            return super().do_GET()
        expected = 20 + int(self.path[-1])
        body = f"""<!doctype html><h1>Entry</h1>
          <p aria-label="Account">Example</p>
          <form method="post"><input type=password aria-label="Primary"></form>
          <script>
            const field=document.querySelector('input');
            let seen=0;
            field.oninput=()=>{{
              ++seen;
              setTimeout(()=>location.replace(seen===1 && field.value.length==={expected}
                  ? '/done' : '/wrong'),220);
            }};
          </script>""".encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)


def check_inputs(tasks, control, origin):
    # Actual owner-private callback, no value in tool arguments. Synthetic markers
    # differ by length so any swapped or duplicated delivery fails the site proof.
    module = sys.modules[type(tasks[0]).__module__.rsplit('.', 1)[0] + '.private_session']
    ready = Barrier(3, timeout=8)
    answers = ['' for _ in tasks]

    def drive(i):
        task = tasks[i]
        owner = task.identity.conversation
        marker = secrets.token_hex(12)[: 20 + i]

        def present(request):
            assert request.destination.target == task.engine.target
            assert request.destination.profile == task.identity.profile
            ready.wait()
            assert (
                request.receive(tasks[(i + 1) % 3].identity.conversation, 'use', marker) == 'not_authorized'
            )
            control.call('Target.activateTarget', dict(targetId=tasks[(i + 1) % 3].engine.target))
            ready.wait()
            assert request.receive(owner, 'use', marker) == 'used'
            assert request.receive(owner, 'use', marker) == 'inactive'

        result = module.prompt(
            task,
            owner,
            dict(origin=origin, account='Example', field='Primary', purpose='login', kind='password'),
            present,
            proof=dict(origin=origin, account='Example', expect='Dashboard', seconds=7),
        )
        assert result['success'] and result['site_result'] == 'verified' and result['submits'] == 0, result
        assert result['storage'] == 'not_requested'
        answers[i] = json.dumps(result)
        return marker

    with ThreadPoolExecutor(max_workers=3) as pool:
        markers = list(pool.map(drive, range(3)))
    workspace = tasks[0].identity.workspace
    for marker in markers:
        assert all(marker not in reply for reply in answers)
        assert not any(marker.encode() in p.read_bytes() for p in workspace.rglob('*') if p.is_file())


def changed_during_request(task, control, origin):
    module = sys.modules[type(task).__module__.rsplit('.', 1)[0] + '.private_session']
    owner = task.identity.conversation
    sid = control.call('Target.attachToTarget', dict(targetId=task.engine.target, flatten=True))['sessionId']

    def evaluate(expr):
        return control.call('Runtime.evaluate', dict(expression=expr, returnByValue=True), sid)['result'][
            'value'
        ]

    marker = secrets.token_hex(10)

    def present(request):
        assert evaluate("""(() => {
          const account=document.querySelector('[aria-label=Account]');
          if (account.textContent!=='Example')return false;
          account.textContent='Someone else';
          return true;
        })()""")
        assert request.receive(owner, 'use', marker) == 'destination_changed'

    try:
        result = module.prompt(
            task,
            owner,
            dict(origin=origin, account='Example', field='Primary', purpose='login', kind='password'),
            present,
            proof=dict(origin=origin, account='Example', expect='Dashboard', seconds=5),
        )
        assert not result['success'] and result['status'] == 'destination_changed'
        assert task.phase == 'unconfirmed' and marker not in json.dumps(result)
        assert evaluate("document.querySelector('input').value.length === 0")
    finally:
        control.call('Target.detachFromTarget', dict(sessionId=sid))
