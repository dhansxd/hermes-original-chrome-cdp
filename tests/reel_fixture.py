"""Local Reel editors in a disposable Hermes profile, using native browser_exec."""
import json
import os
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys


def exercise(test, package, origins, pages, setup, checks):
    class Editor(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path not in pages:
                return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(pages[self.path].encode())

    test.addCleanup(verify_cleanup, window_keys(), 10)
    root = Path(__file__).resolve().parents[1]
    provider = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', root))
    tmp = Path(test.enterContext(tempfile.TemporaryDirectory())).resolve()
    site = test.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Editor))
    threading.Thread(target=site.serve_forever, daemon=True).start()
    test.addCleanup(site.shutdown)
    origin = f'http://127.0.0.1:{site.server_port}'
    home = tmp / 'hermes'
    test.enterContext(test_host(home, provider))
    test.enterContext(patch.dict(os.environ, HERMES_HOME=str(home)))
    config = home / 'config.yaml'
    config.write_text(config.read_text().replace('browser:', 'browser:\n  allow_private_urls: true'))
    video, image = tmp / 'local video.mp4', tmp / 'local photo.png'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i', 'color=black:s=90x160:d=1',
                    '-c:v', 'libx264', str(video), '-frames:v', '1', str(image)], check=True)
    base = f"""
import sys, time
sys.path.insert(0, {str(provider)!r})
from site_runner import run_site_step
from site_reader import resolve_control, list_controls
from site_packages import install_site, disable_site, restore_site, remove_site, list_sites
site = {package!r}
origin = {origin!r}
video, image = {str(video)!r}, {str(image)!r}
caption = 'Test 42\\n\\n#uji'
def counts():
    return js('[changes,posts,decoy.files.length]')
def step(job='siapkan_reel', **more):
    return run_site_step(js, site, job, dict(options, **more))['status']
""" + setup
    happy = """
fresh()
status = step('periksa_editor')
assert status == 'ready' and counts() == [0,0,0], (status,counts())
status = step()
assert status == 'prepared' and counts() == [1,0,0], (status,counts())
assert step() != 'prepared' and counts() == [1,0,0]
"""
    source = root / 'docs/examples' / package
    task = Task(home)
    try:
        task.select('Default')
        task.run(base + """
fresh()
assert step() == 'inactive'
doc = cdp('DOM.getDocument')['root']['nodeId']
node = cdp('DOM.querySelector', nodeId=doc, selector='#picker')['nodeId']
cdp('DOM.setFileInputFiles', nodeId=node, files=[video])
assert counts() == [1,0,0], counts()
""")
        print('DIRECT_UPLOAD_PASS', flush=True)
        task.run(base + f"install_site(js, {str(root / 'docs/examples/threads')!r})")
        if source.exists():
            shutil.copytree(source, tmp / package)
            manifest = tmp / package / 'manifest.json'
            spec = json.loads(manifest.read_text())
            test.assertEqual(spec['origins'], origins)
            spec['origins'] = [origin]
            manifest.write_text(json.dumps(spec))
            task.run(base + f"install_site(js, {str(tmp / package)!r})")
        task.run(base + happy)
    finally:
        task.end()

    task = Task(home)
    try:
        task.select('Profile 1')
        task.run(base + happy + checks)
        task.run(base + """
fresh()
version, = [s['version'] for s in list_sites() if s['package']==site and s['enabled']]
disable_site(site)
assert step() == 'inactive' and not list_controls(js)
restore_site(js,site,version)
assert step('periksa_editor') == 'ready'
remove_site(site)
assert step() == 'inactive' and not list_controls(js)
assert [s['package'] for s in list_sites()] == ['threads']
assert counts() == [0,0,0]
""")
    finally:
        task.end()
