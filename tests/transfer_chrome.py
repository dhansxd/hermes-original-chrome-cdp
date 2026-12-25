"""Verify the installed workflow path using only a generated text file in isolated Chrome."""

import json
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import browser, Handler, server
from original_engine.distribution import Distribution
from original_engine.jobs import scheduled, review
from original_engine.task import Identity, Task
from site_packages import PackageView, install_site
from site_runner import bind_automation, _automation


class Transfer(Handler):
    sample = b'Original Chrome - public transfer test'
    received = 0
    sent = 0

    def reply(self, body, kind):
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        if self.path == '/result':
            self.send_header('Content-Disposition', 'attachment; filename="checked.txt"')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/result' and Transfer.received == 1:
            Transfer.sent += 1
            return self.reply(self.sample, 'application/octet-stream')
        if self.path != '/':
            return self.send_error(404)
        self.reply(
            b"""<!doctype html><input type=file><output></output><a href="/result" download>Export</a>
        <script>document.querySelector('input').onchange=async event=>{
          const r=await fetch('/import',{method:'POST',body:event.target.files[0]});
          if(r.ok)document.querySelector('output').innerText='Imported';
        };</script>""",
            'text/html',
        )

    def do_POST(self):
        if (
            self.path != '/import'
            or self.headers.get('Content-Length') != str(len(self.sample))
            or self.rfile.read(len(self.sample)) != self.sample
        ):
            return self.send_error(400)
        Transfer.received += 1
        self.reply(b'OK', 'text/plain')


STEP = """
def exchange(context,inputs):
    return context.browser('''
upload_file('input[type=file]',inputs['file'])
end=time.monotonic()+4
while js("document.querySelector('output').innerText")!='Imported':
    if time.monotonic()>=end: raise RuntimeError('Not confirmed')
    time.sleep(.05)
js("document.querySelector('a').click()")
result=dict(status='completed')
''')
"""


def run(runtime):
    with TemporaryDirectory() as tmp, browser() as lab, server(Transfer) as origin, lab.task() as relay:
        workspace = Path(tmp).resolve()
        out = workspace / 'output'
        out.mkdir()
        lab.control.call('Browser.setDownloadBehavior', dict(behavior='allow', downloadPath=str(out)))
        text = workspace / 'transfer.txt'
        text.write_bytes(Transfer.sample)
        source = workspace / 'package'
        source.mkdir()
        package = dict(format=2, id='exchange', version='1', origins=[origin], automations=['exchange'])
        (source / 'manifest.json').write_text(json.dumps(package))
        (source / 'automation.py').write_text(STEP)
        with PackageView(workspace).activate():
            install_site(lambda _: True, source)
            script = bind_automation(
                'exchange',
                'exchange',
                url=origin,
                device='local',
                profile='Default',
                inputs=dict(file=str(text)),
            )
            identifier = Path(script).stem.split('-')[-1]
            binding = _automation('exchange', identifier)[0]
        review(workspace, origin, '/', 'exchange', 'exchange', 'scheduled')
        task = Task(
            Identity(workspace, 'owner', 'transfer', 'local', 'Default'),
            Distribution(runtime).python(),
            relay,
        )
        try:
            result = scheduled(task, 'automation', 'exchange', identifier, binding)
            assert result['status'] == 'completed', (result['status'], Transfer.received, Transfer.sent)
            deadline = time.monotonic() + 5
            downloaded = out / 'checked.txt'
            while not downloaded.is_file() and time.monotonic() < deadline:
                time.sleep(0.04)
            assert downloaded.read_bytes() == Transfer.sample
            assert Transfer.received == Transfer.sent == 1 and str(text) not in json.dumps(result)
            print(json.dumps(dict(upload=1, download=1, content_verified=True, public_site=False)))
        finally:
            task.stop()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
