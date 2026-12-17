"""Exercise the optional Threads package through real no_agent runs on loopback."""
import json
import shutil
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from live_site_actions import ActionFixture, PLUGIN_ID
from live_site_no_agent import RECEIPT, SETUP
from live_threads_context import message


def row(number, minute=0):
    return (f'<a role="link" href="/messages/t/{number}/"><span dir="auto">peer</span>private-preview-canary'
            f'<time datetime="2026-12-01T01:{minute:02}:00Z"></time></a>')


class ThreadsMonitor(ActionFixture):
    def setUp(self):
        fixture = self
        self.account = "/@shop"
        self.requests_account = "/@shop"
        self.incomplete = True
        self.minute = 0
        self.other_minute = 0
        self.chats = {}
        self.opened = []
        self.requests = '<span>Belum ada permintaan pesan</span>'

        class Pages(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path == '/slow-image':
                    time.sleep(8)
                    self.send_response(204)
                    self.end_headers()
                    return
                if self.path == '/messages':
                    owner = fixture.account
                    # Scroll to load one overlapping batch and the end of the list.
                    page = f"""
                    <a href="/messages/requests">Permintaan</a>
                    <div style="height:90px;overflow-y:auto" id="scroll">
                      <div id="rows">{row(100, fixture.minute)}{row(200)}<div>Loading</div></div>
                    </div>
                    <script>
                    document.getElementById('scroll').addEventListener('scroll', () => {{
                      setTimeout(() => document.getElementById('rows').innerHTML =
                        '{row(200)}{row(300, fixture.other_minute)}<div></div>', 80);
                    }}, {{once:true}});
                    </script>"""
                    if fixture.incomplete:
                        fixture.incomplete = False
                        page = ('<img src="/slow-image"><a href="/messages/requests">Permintaan</a><div>' + row(100) +
                                '<a role="link" href="/messages/t/200/">...</a><div></div></div>')
                elif self.path == '/messages/requests':
                    owner = fixture.requests_account
                    page = '<a href="/messages/hidden">Tersembunyi</a>' + fixture.requests
                elif self.path in fixture.chats:
                    fixture.opened.append(self.path)
                    owner, entry, bubbles = fixture.chats[self.path]
                    page = f"""{entry}
                    <main><a role="link" href="/@peer"><img><span dir="auto">peer</span></a>
                    <div><div role="grid">{bubbles}</div></div>
                    <div role="textbox" contenteditable="true">private draft</div></main>"""
                else:
                    if self.path != '/favicon.ico':
                        fixture.effects.append(self.path)
                    return self.send_error(404)
                self.send_response(200)
                self.send_header('Content-Type', 'text/html')
                self.end_headers()
                self.wfile.write(f"""<style>a[role=link]{{display:block;height:60px}}</style>
                    <nav role="navigation">
                      <a hidden role="link" href="/@other"><svg></svg></a>
                      <a role="link" href="{owner}"><svg height="15"></svg></a>
                      <a href="/messages/">Pesan</a>
                    </nav>{page}""".encode())

        self.handler = Pages
        super().setUp()
        root = Path(__file__).resolve().parents[1]
        scripts = self.home / 'plugins' / PLUGIN_ID / 'scripts'
        scripts.mkdir()
        shutil.copy2(root / 'scripts/site_monitor_host.py', scripts)
        shutil.copytree(root / 'docs/examples/threads', self.home / 'threads')
        manifest = self.home / 'threads/manifest.json'
        data = json.loads(manifest.read_text())
        data['origins'] = [(self.home / 'origin').read_text()]
        manifest.write_text(json.dumps(data))

    def test_monitor(self):
        model = self.model(lambda _: self.fail('Unexpected model request'))
        self.driver(SETUP + """
from site_packages import install_site
from site_runner import bind_automation
install_site(lambda _: True, home / 'threads')
create(bind_automation('threads', 'pantau_pesan', url=(home / 'origin').read_text() + '/messages',
                       device='local', profile='Default', account='/@shop'))
""")

        def sample(expected):
            self.driver(SETUP + RECEIPT + f'job, = list_jobs()\ncheck(job, {expected!r})')

        def ok(observed, changed=0, baseline=False):
            return dict(status='ok', observed=observed, changed=changed, baseline=baseline)

        sample(dict(status='ok', inbox=ok(3, baseline=True), requests=ok(0, baseline=True)))
        self.requests = '<div><div>' + row(400) + '<div></div></div></div>'
        self.minute = 1
        sample(dict(status='ok', inbox=ok(3, 1), requests=ok(1, 1)))
        sample(dict(status='ok', inbox=ok(3), requests=ok(1)))
        self.requests_account = '/@other'
        self.minute = 2
        sample(dict(status='account_mismatch'))
        self.requests_account = self.account
        self.requests = '<div role="progressbar"></div>'
        sample(dict(status='partial', inbox=ok(3, 1), requests=dict(status='unconfirmed')))
        self.account = '/@other'
        sample(dict(status='account_mismatch'))
        self.driver(SETUP + RECEIPT + """
from site_packages import disable_site
disable_site('threads')
job, = list_jobs()
check(job, dict(status='inactive'))
""")
        self.assertFalse(self.effects)
        self.assertFalse(model.requests)

    def test_changed_conversations(self):
        self.incomplete = False
        model = self.model(lambda _: self.fail('Unexpected model request'))
        self.driver(SETUP + """
from site_packages import install_site
from site_runner import bind_automation
install_site(lambda _: True, home / 'threads')
create(bind_automation('threads', 'pantau_percakapan', url=(home / 'origin').read_text() + '/messages',
                       device='local', profile='Default', account='/@shop'))
""")

        def sample(*, baseline=False, changed=0, requests=0, incoming=0, outgoing=0, candidates=0, unresolved=0):
            status = 'partial' if unresolved else 'ok'
            expected = dict(status=status,
                            inbox=dict(status='ok', observed=3, baseline=baseline, changed=changed),
                            requests=dict(status='ok', observed=int(not baseline), baseline=baseline, changed=requests),
                            conversations=dict(incoming_last=incoming, outgoing_last=outgoing,
                                               reply_candidates=candidates, unresolved=unresolved))
            self.driver(SETUP + RECEIPT + f'job, = list_jobs()\ncheck(job, {expected!r})')

        target = '/messages/t/100/'
        text = '<span dir="auto">private-body-canary</span>'
        sent = message('mid.1', 'end', text)
        received = sent + message('mid.2', 'start', text) + message('mid.3', 'start', text, avatar=True)
        sample(baseline=True)
        self.assertFalse(self.opened)
        self.requests = '<div><div>' + row(400) + '<div></div></div></div>'
        self.minute = 1
        self.chats[target] = ('/@other', row(100, 1), received)
        self.driver(SETUP + RECEIPT + """
job, = list_jobs()
check(job, dict(status='account_mismatch'))
""")
        self.chats[target] = (self.account, row(100, 1), received)
        sample(changed=1, requests=1, incoming=1, candidates=1)
        sample()
        self.assertEqual(self.opened, [target, target])
        self.minute = 2
        self.chats[target] = (self.account, row(100, 2), received)
        sample(changed=1, incoming=1)  # updated timestamp, same last message
        self.minute = 3
        self.other_minute = 1
        other = '/messages/t/300/'
        self.chats[other] = (self.account, row(300, 1), sent)
        sample(changed=2, outgoing=1, unresolved=1)  # first conversation still shows older activity
        self.chats[target] = (self.account, row(100, 3), received + message('mid.4', 'end', text))
        sample(changed=1, outgoing=1)  # retry, already answered
        self.assertEqual(self.opened, [target] * 4 + [other, target])
        self.assertFalse(self.effects)
        self.assertFalse(model.requests)
