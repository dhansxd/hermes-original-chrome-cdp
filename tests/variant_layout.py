"""V16: disjoint routes, origins, icon names, responsive layouts and a changed SPA view."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from isolated_chrome import browser, server, Handler
from original_engine.task import Task, Identity
from original_engine.distribution import Distribution


class Toolbar(Handler):
    def do_GET(self):
        change = self.path.partition('?')[2]
        icon = 'Graph' if change == 'rename' else 'Chart'
        button = f"""<button aria-label="{icon}" onclick="document.querySelector('output').innerText='Ready'"><svg width="12" height="12"><circle cx="6" cy="6" r="5"/></svg></button>"""
        if change == 'moved':
            button = '<section>' + button + '</section>'
        if change == 'duplicate':
            button += button
        html = f"""<!doctype html><html lang="en">
        <nav><button role="tab" aria-selected="true">First</button>
        <button role="tab" aria-selected="false">Second</button></nav>
        <main>{button}</main><output role="status"></output></html>""".encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(html)))
        self.end_headers()
        self.wfile.write(html)


def run(runtime):
    with (
        TemporaryDirectory() as folder,
        browser() as lab,
        server(Toolbar) as site,
        server(Toolbar) as peer,
        lab.task() as relay,
    ):
        task = Task(
            Identity(Path(folder), 'owner', 'layout', 'local', 'Default'),
            Distribution(runtime).python(),
            relay,
        )
        path = '/items/13204'
        intent = dict(origin=site, action='charts.open', label='Chart', expect='Ready')

        def discover(route, *, label='Chart', origin=site):
            result = task.perform('act', intent=dict(intent, origin=origin, label=label))
            assert result.get('success') and result.get('route') == route, result

        def visit(where):
            return task.perform('open', url=site + where)['target']

        def entries():
            return task.perform('capabilities')['learned']

        try:
            target = visit(path)
            sid = lab.control.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']

            def layout(width):
                lab.control.call(
                    'Emulation.setDeviceMetricsOverride',
                    dict(width=width, height=740, deviceScaleFactor=1, mobile=False),
                    sid,
                )

            layout(930)
            discover('dom')
            visit(path)
            discover('learned')
            (first,) = entries()
            assert first['state'] == 'active'
            layout(420)
            visit(path)
            discover('dom')
            visit(path + '?moved')
            discover('dom_repair')
            visit(path + '?duplicate')
            blocked = task.perform('act', intent=intent)
            assert blocked['status'] == 'ambiguous_control', blocked
            assert [item['state'] for item in entries()] == ['active', 'stale', 'quarantined']
            layout(930)
            visit(path)
            discover('learned')
            visit(path + '?rename')
            discover('dom', label='Graph')
            visit('/items/87201')
            discover('dom')
            visit(path)
            discover('learned')
            # A view change with the same target, URL and document cannot reuse the first view.
            lab.control.call(
                'Runtime.evaluate',
                dict(
                    expression="""
               document.querySelector('output').innerText='';
               document.querySelectorAll('[role=tab]').forEach((x,i)=>x.setAttribute('aria-selected',i?'true':'false'));
            """
                ),
                sid,
            )
            discover('dom')
            assert entries()[0]['state'] == 'active'
            task.perform('open', url=peer + path)
            assert not entries()
            assert task.perform('act', intent=intent)['status'] == 'origin_changed'
            discover('dom', origin=peer)
            assert len(entries()) == 1
            print(
                json.dumps(
                    dict(
                        layouts=2,
                        icon_names=2,
                        origins=2,
                        routes=2,
                        spa_in_place=True,
                        quarantined=True,
                        previous_preserved=True,
                        wrong_origin_rejected=True,
                    )
                )
            )
        finally:
            task.stop()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
