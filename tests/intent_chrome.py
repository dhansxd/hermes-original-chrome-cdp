"""V11, V20. Four routing scopes and independent drafts with varied public parameters."""

import json
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from isolated_chrome import browser, server, Handler
from original_engine.task import Identity, Task
from original_engine.distribution import Distribution
from original_engine.jobs import review
from site_packages import PackageView, install_site


class Records(Handler):
    events = []
    parameter = ''

    def do_POST(self):
        if self.path in ('/draft', '/publish'):
            Records.events.append(self.path)
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        data = f"""<!doctype html><html lang="en">
        <header data-account="team">Synthetic example</header>
        <main data-item="record">
        <button id="save" onclick="change('draft')">Save draft</button>
        <button id="publish" onclick="change('publish')">Publish</button>
        <button onclick="result.innerText='Selected {self.parameter}'">Period {self.parameter}</button>
        <button onclick="result.innerText='Opened {self.parameter}'">Detail {self.parameter}</button>
        <button onclick="result.innerText='Ready'">Show</button>
        <output id="result" role="status"></output></main>
        <script>
        async function change(kind){{
           const reply=await fetch('/'+kind,{{method:'POST'}});
           if(reply.ok)result.innerText=kind==='draft'?'Draft ready':'Published';
        }}
        </script></html>""".encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def packages(root, url):
    for name, scope in [('exact', 'draft'), ('broader', 'submit'), ('named', None)]:
        src = root / name
        src.mkdir()
        control = dict(
            selectors=['#save'],
            account=dict(selector='header', attribute='data-account'),
            target=dict(selector='main', attribute='data-item'),
        )
        manifest = dict(
            format=2,
            id=name,
            version='1',
            origins=[url],
            paths=['/' + name],
            controls=dict(save_draft=control),
        )
        if scope:
            manifest['automations'] = ['save_draft']
            button = 'save' if scope == 'draft' else 'publish'
            (src / 'automation.py').write_text(f"""
def save_draft(context,inputs):
    if not context.active() or inputs['account']!='team' or inputs['target']!='record':
        return dict(status='inactive')
    context.js("document.getElementById('{button}').click()")
    return dict(status='dispatched')
""")
        (src / 'manifest.json').write_text(json.dumps(manifest))
        with PackageView(root).activate():
            install_site(lambda _: True, src)
        if scope:
            review(root, url, '/' + name, name, 'save_draft', scope)


def run(runtime):
    python = Distribution(runtime).python()
    with TemporaryDirectory() as folder, browser() as lab, server(Records) as url:
        root = Path(folder).resolve()
        packages(root, url)
        previous = lab.pages()
        routes = []
        with lab.task() as relay:
            task = Task(Identity(root, 'owner', 'route', 'local', 'Default'), python, relay)
            try:
                for page, route in [
                    ('exact', 'automation'),
                    ('broader', 'control'),
                    ('named', 'control'),
                    ('new', 'dom'),
                ]:
                    task.perform('open', url=url + '/' + page)
                    if page == 'new':
                        intent = dict(origin=url, action='show', label='Show', expect='Ready')
                    else:
                        intent = dict(
                            origin=url,
                            action='save_draft',
                            label='Save draft',
                            expect='Draft ready',
                            effect='draft',
                            account='team',
                            object='record',
                            event=page,
                        )
                    result = task.perform('act', intent=intent)
                    assert result['success'] and result['route'] == route, result
                    routes.append(result['route'])
                assert Records.events == ['/draft'] * 3
            finally:
                task.stop()
        params = []
        for i in range(3):
            parameter = Records.parameter = secrets.token_hex(10)
            params.append(parameter)
            with lab.task() as relay:
                task = Task(Identity(root, 'owner', f'journey-{i}', 'local', 'Default'), python, relay)
                try:
                    task.perform('open', url=url + '/fresh')
                    drafts = task.perform('capabilities')['drafts']
                    if i == 2:
                        assert drafts == [
                            [
                                {'action': 'period', 'parameter': 'step_0'},
                                {'action': 'detail', 'parameter': 'step_1'},
                            ]
                        ]
                        names = [item['action'] for item in drafts[0]]
                    else:
                        assert not drafts
                        names = ['period', 'detail']
                    for action in names:
                        label = action.capitalize() + ' ' + parameter
                        outcome = ('Selected ' if action == 'period' else 'Opened ') + parameter
                        result = task.perform(
                            'act', intent=dict(origin=url, action=action, label=label, expect=outcome)
                        )
                        assert result['success'] and parameter not in json.dumps(result), result
                    drafts = task.perform('capabilities')['drafts']
                    assert len(drafts) == int(i > 0)
                finally:
                    task.stop()
            for file in root.rglob('*'):
                if file.is_file():
                    assert all(token.encode() not in file.read_bytes() for token in params)
            assert not (root / 'scripts').exists() and not (root / 'cron').exists()
        assert Records.events == ['/draft'] * 3 and lab.pages() == previous
        print(
            json.dumps(
                dict(routes=routes, saved=3, published=0, journeys=3, drafts=1, values_on_disk=0, schedules=0)
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
