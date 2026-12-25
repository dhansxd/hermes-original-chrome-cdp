"""Named same-origin embed and SPA scope; unknown, duplicate and foreign frames stay inactive."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from isolated_chrome import browser, Handler, server
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.task import Identity, Task


class Site(Handler):
    foreign = None

    def do_GET(self):
        if self.path.startswith('/child'):
            lang = 'id' if 'locale' in self.path else 'en'
            one = 'false' if 'changed' in self.path else 'true'
            other = 'true' if one == 'false' else 'false'
            html = f"""<html lang="{lang}"><nav>
            <button role="tab" aria-selected="{one}">Today</button>
            <button role="tab" aria-selected="{other}">Yesterday</button></nav>
            <button onclick="document.querySelector('output').innerText='Ready'">Calculate</button>
            <output role="status"></output></html>"""
        else:
            url = self.foreign if self.path == '/foreign' else '/child' + self.path
            html = f'<iframe title="Chart" src="{url}"></iframe>'
            if self.path == '/duplicate':
                html += html
        body = ('<!doctype html>' + html).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(runtime):
    with (
        browser() as lab,
        server() as foreign,
        server(Site) as origin,
        TemporaryDirectory() as root,
        lab.task() as relay,
    ):
        Site.foreign = foreign
        task = Task(
            Identity(Path(root), 'chat', 'frames', 'local', 'Default'), Distribution(runtime).python(), relay
        )
        intent = dict(origin=origin, frame='Chart', label='Calculate', action='report.run', expect='Ready')
        try:
            for path, route in [
                ('/summary', 'dom'),
                ('/summary', 'learned'),
                ('/summary?changed', 'dom'),
                ('/summary?locale', 'dom'),
                ('/archive', 'dom'),
                ('/summary', 'learned'),
            ]:
                task.perform('open', url=origin + path)
                result = task.perform('act', intent=intent)
                assert result['success'] and result['route'] == route, (path, result)
            for path in ['/duplicate', '/foreign']:
                task.perform('open', url=origin + path)
                try:
                    task.perform('act', intent=intent)
                except EngineError as e:
                    assert str(e) == 'frame_unavailable', str(e)
                else:
                    raise AssertionError('unidentified frame')
            print(
                json.dumps(
                    dict(
                        same_origin=True,
                        section=True,
                        locale=True,
                        route=True,
                        reuse=2,
                        foreign_denied=True,
                        ambiguous_denied=True,
                    )
                )
            )
        finally:
            task.stop()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
