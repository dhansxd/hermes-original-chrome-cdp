"""Installed step and scheduled job through the same isolated engine, no Hermes import."""

import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import browser, server
from catalog_chrome import Report
from original_engine.distribution import Distribution
from original_engine.task import Identity, Task
from original_engine.jobs import review, scheduled
from site_packages import PackageView, install_site, _change
from site_runner import bind_automation, _automation, bind_monitor, _active


class Site(Report):
    new = False

    def do_GET(self):
        if self.path != '/feed':
            return super().do_GET()
        body = b'<header data-id="team">Team</header><article data-author="peer" data-parent="thread" data-id="event">Item<button>Read</button></article><footer>End</footer>'
        if self.new:
            body = body.replace(
                b'<article ',
                b'<article data-author="peer" data-parent="thread" data-id="later">New</article><article ',
            )
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


MODULE = """
def report(context,inputs):
    if not callable(inputs['cdp']) or not context.active():
        return dict(status='inactive')
    if not inputs['cdp']('Browser.getVersion')['product'].startswith('Chrome/'):
        return dict(status='unconfirmed')
    context.js("document.getElementById('view').click()")
    return dict(status='completed')

def count(context,inputs):
    return context.browser('''
from site_packages import site_manifests
from site_runner import _Context
assert next(site_manifests(binding['origin']))['id']==package
_Context(None, package, key, version).check()
result=dict(status='completed',count=js("document.querySelectorAll('button').length"))
''')

def summarize(context, inputs):
    measured=count(context,inputs)
    response=context.complete('Summarize the numeric count.',dict(count=measured['count']))
    return dict(status='completed' if response=='two' else 'unconfirmed')
"""


def run(runtime):
    assert 'HERMES_HOME' not in os.environ
    python = Distribution(runtime).python()
    with TemporaryDirectory() as folder, browser() as lab, server(Site) as url:
        workspace = Path(folder).resolve()
        package = dict(
            format=2,
            id='reports',
            version='1',
            origins=[url],
            controls={},
            automations=['report', 'count', 'summarize'],
        )
        source = workspace / 'source'
        source.mkdir()
        (source / 'manifest.json').write_text(json.dumps(package))
        (source / 'automation.py').write_text(MODULE)
        view = PackageView(workspace)
        jobs = {}
        with view.activate():
            install_site(lambda _: True, source)
            feed = workspace / 'feed.json'
            feed.write_text(
                json.dumps(
                    dict(
                        format=1,
                        id='feed',
                        version='1',
                        origins=[url],
                        paths=['/feed'],
                        catalog={
                            'account': {'selector': 'header', 'attribute': 'data-id'},
                            'item': {'selector': 'article', 'attribute': 'data-id'},
                            'control': 'button',
                        },
                        observation=dict(
                            kind='dm', parent='data-parent', author='data-author', next='a.next', end='footer'
                        ),
                    )
                )
            )
            install_site(lambda _: True, feed)
            launcher = bind_monitor(
                'feed', 'feed', url=url + '/feed', device='local', profile='Default', account='team'
            )
            monitor = Path(launcher).stem.split('-')[-1]
            monitor_binding = _active('feed', monitor)
            for name in ('count', 'summarize'):
                script = bind_automation('reports', name, url=url, device='local', profile='Default')
                ident = Path(script).stem.split('-')[-1]
                jobs[name] = (ident, _automation('reports', ident)[0])
        review(workspace, url, '/', 'reports', 'report', 'navigate')
        review(workspace, url, '/', 'reports', 'summarize', 'scheduled', fields=['count'])
        calls = []

        def complete(messages):
            calls.append(1)
            assert json.loads(messages[1]['content']) == {'count': 2}
            return 'two'

        pages = lab.pages()
        for name in ('report', 'count', 'offline', 'summarize', 'paused'):
            with lab.task() as session:
                task = Task(Identity(workspace, 'owner', name, 'local', 'Default'), python, session)
                try:
                    if name == 'report':
                        task.perform('open', url=url)
                        intent = dict(origin=url, action='report', label='Report', expect='Report ready')
                        answer = task.perform('act', intent=intent)
                        assert answer['route'] == 'automation' and answer['success'], answer
                    else:
                        ident, binding = jobs['count' if name in ('count', 'paused') else 'summarize']
                        if name == 'paused':
                            with view.activate(), _change() as (_, index):
                                index['jobs']['reports'][ident]['paused'] = True
                        answer = scheduled(
                            task,
                            'automation',
                            'reports',
                            ident,
                            binding,
                            complete=None if name == 'offline' else complete,
                        )
                        if name == 'count':
                            assert answer == dict(status='completed', count=2) and not calls, answer
                        elif name == 'offline':
                            assert answer['status'] == 'model_unavailable' and not calls, answer
                        elif name == 'summarize':
                            assert answer['status'] == 'completed' and calls == [1], answer
                        else:
                            assert answer['status'] == 'inactive' and task.engine.proc is None, answer
                finally:
                    task.stop()
        for i, expected in enumerate((0, 1, 0)):
            Site.new = i > 0
            with lab.task() as session:
                task = Task(
                    Identity(workspace, 'owner', 'monitor' + str(i), 'local', 'Default'), python, session
                )
                try:
                    result = scheduled(task, 'monitor', 'feed', monitor, monitor_binding)
                    assert result['pages'] == 1 and result['new'] == expected, result
                finally:
                    task.stop()
        assert pages == lab.pages()
        assert 'hermes_cli' not in sys.modules
        print(
            json.dumps(
                dict(
                    automation=True,
                    cdp_callable=True,
                    monitor_replay=True,
                    embedded_script=True,
                    job_without_model=True,
                    model_calls=len(calls),
                    outage_held=True,
                    paused_no_chrome=True,
                    cleanup=True,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
