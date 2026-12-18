"""Read a synthetic one-to-one conversation in the native Chrome task."""
import json
import os
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from live_site_reader import Page
from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys


def message(key, side, body, *, avatar=False):
    badge = '<a role="link" href="/@peer"><img></a>' if avatar else ''
    return f"""<div data-virtualized><div data-message-id="{key}">
      <div style="display:flex;justify-content:center"><span dir="auto">Today</span></div>
      <div style="justify-content:flex-{side}">
        <div role="button"><span dir="auto">quoted preview</span></div>
        <div style="display:flex;justify-content:{side}">{badge}{body}</div>
        <div></div>
      </div>
    </div></div>"""


class ThreadsContext(unittest.TestCase):
    def test_current_thread_only(self):
        self.addCleanup(verify_cleanup, window_keys(), 10)
        root = Path(__file__).resolve().parents[1]
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'profile'
        self.enterContext(test_host(home, root))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(home)))
        config = home / 'config.yaml'
        config.write_text(config.read_text().replace('browser:', 'browser:\n  allow_private_urls: true'))
        site = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Page))
        site.visits, site.effects = 0, []
        site.html = """<script>history.replaceState({}, '', '/messages/t/42/')</script>
          <nav role="navigation"><a role="link" href="/@shop"><svg></svg></a>
            <a role="link" href="/messages/t/42/" aria-current="page"><svg></svg></a></nav>
          <a role="link" href="/messages/t/42/"><span dir="auto">peer</span>
            <time datetime="2026-12-17T01:00:00Z"></time></a>
          <main><a role="link" href="/@peer"><img><span dir="auto">peer</span></a>
          <div><div role="grid"><div>""" + ''.join([
            message('mid.1', 'start', '<span dir="auto">question</span>', avatar=True),
            message('mid.2', 'end', '<img>'),
            message('mid.3', 'end', '<span dir="auto">answer</span>'),
            message('mid.4', 'start', '<span dir="auto">follow-up</span>'),
            message('mid.5', 'start', '<span dir="auto">details</span>', avatar=True),
        ]) + """</div></div></div>
          <div role="textbox" contenteditable="true" data-lexical-editor>private draft</div></main>"""
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.shutdown)
        origin = f'http://127.0.0.1:{site.server_port}'
        shutil.copytree(root / 'docs/examples/threads', home / 'threads')
        manifest = home / 'threads/manifest.json'
        manifest.write_text(json.dumps(dict(json.loads(manifest.read_text()), origins=[origin])))
        task = Task(home)
        self.addCleanup(task.end)
        task.select('Default')
        task.run(f"""
import os, sys, time
from pathlib import Path
sys.path.insert(0, {str(root)!r})
from site_packages import install_site, disable_site
from site_runner import run_site_step
goto_url({origin!r} + '/')
for _ in range(100):
    if js('location.pathname') == '/messages/t/42/' and js('document.readyState') == 'complete':
        break
    time.sleep(.05)
install_site(js, Path(os.environ['HERMES_HOME']) / 'threads')
""" + """
def read(account='/@shop', target='/messages/t/42/'):
    return run_site_step(js, 'threads', 'baca_percakapan', dict(account=account, target=target))

sample = read()
assert sample['status'] == 'ok', sample['status']
assert sample['peer'] == '/@peer' and sample['target'] == '/messages/t/42/'
assert [m['id'] for m in sample['messages']] == ['mid.1','mid.2','mid.3','mid.4','mid.5']
assert [m['sender'] for m in sample['messages']] == ['/@peer','/@shop','/@shop','/@peer','/@peer']
assert [m['direction'] for m in sample['messages']] == ['incoming','outgoing','outgoing','incoming','incoming']
assert [m.get('text') for m in sample['messages']] == ['question', None, 'answer', 'follow-up', 'details']
assert sample['messages'][1]['kind'] == 'media'
assert sample['trailing_incoming'] == ['mid.4','mid.5']
assert read() == sample
assert 'private draft' not in str(sample) and 'quoted preview' not in str(sample)
js('document.querySelector("nav").hidden=true')
assert read() == dict(status='account_unconfirmed')
js('document.querySelector("nav").hidden=false')
assert read() == sample
js('document.querySelector("nav").after(document.querySelector("nav").cloneNode(true))')
assert read() == dict(status='account_ambiguous')
js('document.querySelector("nav").remove()')
assert read(account='/@other') == dict(status='account_mismatch')
assert read(target='/messages/t/43/') == dict(status='target_mismatch')
js('document.querySelector("body > a").after(document.querySelector("body > a").cloneNode(true))')
js('document.querySelector("body > a").href="/messages/t/43/"')
assert read() == sample  # same label, different target
js('document.querySelector("body > a").href="/messages/t/42/"')
js('document.querySelector("body > a span").textContent="other"')
assert read() == dict(status='peer_unconfirmed')
js('document.querySelector("body > a").remove()')
js('document.querySelector("[role=grid] a").href="/@other"')
assert read() == dict(status='peer_unconfirmed')
js('document.querySelector("[role=grid] a").href="/@peer"')
js('document.querySelector("[data-message-id] > div:last-child").style.justifyContent="flex-end"')
assert read() == dict(status='direction_unconfirmed')
js('document.querySelector("[data-message-id] > div:last-child").style.justifyContent="flex-start"')
assert read() == sample
js('document.querySelector("main > a").href="/@other"')
assert 'messages' not in read()
js('document.querySelector("main > a").href="/@peer"')
js('document.querySelector("div[role=grid] > div").lastElementChild.remove()')
assert 'messages' not in read()  # last incoming bubble has no visible author yet
js('document.querySelector("div[role=grid] > div").lastElementChild.remove()')
assert read()['trailing_incoming'] == []
js('document.querySelector("[data-message-id]").dataset.messageId="mid.2"')
assert 'messages' not in read()
assert js('document.querySelector("[role=textbox]").innerText') == 'private draft'
disable_site('threads')
assert read() == dict(status='inactive')
""")
        self.assertEqual(site.visits, 1)
        self.assertFalse(site.effects)
