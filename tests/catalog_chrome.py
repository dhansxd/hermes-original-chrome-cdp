"""Real DOM navigation, repair and outcome checks without host, profile or cloud."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import browser, server, Handler
from original_engine.task import Task, Identity
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from site_packages import install_site, disable_site


class Report(Handler):
    def do_GET(self):
        mode = self.path.partition('?')[2]
        body = (
            """<!doctype html><html lang="en"><title>Report</title>
            <header data-account="team"></header><main data-item="record">
            <output role="status"></output>"""
            + ('<span>Layout changed</span><button>Other</button>' if mode in ('moved', 'duplicate') else '')
            + """<button id="view" onclick="document.querySelector('output').innerText='Report ready'">Report</button>
            <button id="save" onclick="document.querySelector('output').innerText='Draft ready'">Save draft</button>"""
            + ('<button>Report</button>' if mode == 'duplicate' else '')
            + ('<div role="dialog">Choose options</div>' if mode == 'popup' else '')
            + """</main></html>"""
        ).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(runtime):
    python = Distribution(runtime).python()
    with TemporaryDirectory() as folder, browser() as lab, server(Report) as url:
        workspace = Path(folder).resolve()
        intent = dict(origin=url, action='reports.open', label='Report', expect='Report ready')
        previous = lab.pages()
        with lab.task() as relay:
            task = Task(Identity(workspace, 'owner', 'first', 'local', 'Default'), python, relay)
            try:
                for version, route, state in [
                    ('first', 'dom', 'candidate'),
                    ('again', 'learned', 'active'),
                    ('moved', 'dom_repair', 'candidate'),
                ]:
                    task.perform('open', url=url + '/?' + version)
                    answer = task.perform('act', intent=intent)
                    assert answer['success'] and answer['route'] == route and answer['learning'] == state, (
                        answer
                    )
                task.perform('open', url=url + '/?duplicate')
                duplicate = task.perform('act', intent=intent)
                assert duplicate['status'] == 'ambiguous_control', duplicate
                entries = task.perform('capabilities')['learned']
                assert [e['state'] for e in entries] == ['stale', 'quarantined'], entries
                task.perform('open', url=url + '/?popup')
                try:
                    task.perform('act', intent=intent)
                except EngineError as error:
                    assert str(error) == 'dialog_pending'
                else:
                    raise AssertionError('dialog ignored')
            finally:
                task.stop()
        with lab.task() as relay:
            task = Task(Identity(workspace, 'owner', 'second', 'local', 'Default'), python, relay)
            try:
                task.perform('open', url=url)
                package = {
                    'format': 2,
                    'id': 'reports',
                    'version': '1',
                    'origins': [url],
                    'controls': {
                        'reports.open': {'selectors': ['#view']},
                        'save_draft': {
                            'selectors': ['#save'],
                            'account': {'selector': 'header', 'attribute': 'data-account'},
                            'target': {'selector': 'main', 'attribute': 'data-item'},
                        },
                    },
                }
                src = workspace / 'package'
                src.mkdir()
                (src / 'manifest.json').write_text(json.dumps(package))
                with task.router.view.activate():
                    install_site(lambda _: True, src)
                result = task.perform('act', intent=intent)
                assert result['success'] and result['route'] == 'control', result
                save = dict(
                    origin=url,
                    action='save_draft',
                    label='Save draft',
                    expect='Draft ready',
                    effect='draft',
                    account='team',
                    object='record',
                    event='draft-1',
                )
                rejected = task.perform('act', intent=dict(save, account='other'))
                assert rejected['status'] == 'account_mismatch', rejected
                result = task.perform('act', intent=save)
                assert result['success'] and result['route'] == 'control', result
                task.perform('open', url=url)
                assert task.perform('act', intent=save)['status'] == 'verified'
                check = task.engine.ui(dict(mode='proof', page=task.router.page(), expect='Draft ready'))
                assert check['status'] == 'ready', check  # no second click
                with task.router.view.activate():
                    disable_site('reports')
                try:
                    task.perform('act', intent=save)
                except EngineError as error:
                    assert str(error) == 'package_inactive_or_changed'
                else:
                    raise AssertionError('revocation ignored')
            finally:
                task.stop()
        assert lab.pages() == previous
        print(
            json.dumps(
                dict(
                    dom=True,
                    learned=True,
                    repair=True,
                    ambiguity_held=True,
                    dialog_held=True,
                    named=True,
                    account_guard=True,
                    verified_single_draft=True,
                    revocation=True,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
