"""Original Chrome and a loopback composer. No file is sent to Threads."""
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != '/':
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(PAGE.encode())


PAGE = """<!doctype html>
<nav role="navigation"><a href="/@shop" role="link"><svg width="12" height="12"></svg></a>
  <button role="button"><svg title="Utas baru" width="12" height="12"></svg></button></nav>
<button role="button" aria-label="Utas baru">Outside navigation</button>
<aside><input type="file"><img width="12" height="12" src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=="></aside>
<div role="dialog" aria-modal="true">
  <h1>Utas baru</h1>
  <img width="24" height="24" alt="profile">
  <div role="textbox" contenteditable="true" data-lexical-editor aria-placeholder="Apa yang baru?">existing</div>
  <section id="tools"><div><button type="button" role="button"><svg title="Lampirkan media" width="18" height="18"></svg></button></div>
    <input type="file" multiple hidden accept="image/png,image/jpeg,video/mp4">
  </section>
  <div id="previews"></div>
  <form><button>Posting</button></form>
</div>
<script>
const q = s=>document.querySelector(s);
const dialog = q('[role=dialog]'), box = q('[role=textbox]'), owner = q('nav a');
const picker = q('#tools input'), button = q('#tools button');
let mode='', changes=0, elsewhere=0, posts=0, clicked=0;
document.addEventListener('change', e=>e.target===picker ? changes++ : elsewhere++, true);
q('form').onsubmit=e=>{e.preventDefault();posts++};
button.onclick=()=>{
    clicked++;
    if (mode==='lazy') {
        q('#tools').append(picker);
        picker.click();
    }
};
picker.onchange=()=>{
    if (mode==='changed') owner.href='/@other';
    if (mode==='replaced') dialog.replaceWith(dialog.cloneNode(true));
    if (mode==='failed') dialog.insertAdjacentHTML('beforeend','<div role="alert">Gagal</div>');
    const selected=Array.from(picker.files);
    if (mode==='wrong') {
        const d=new DataTransfer();
        d.items.add(new File(['x'],'other.png'));
        picker.files=d.files;
    }
    if (mode==='detached') picker.remove();
    if (mode==='extra') selected.push(selected[0]);
    if (mode==='short') selected.pop();
    setTimeout(()=>{
        for (const file of selected) {
            const node=document.createElement(file.type.startsWith('video/')?'video':'img');
            node.src=URL.createObjectURL(file);
            node.width=32;
            (mode==='outside'?q('aside'):q('#previews')).append(node);
        }
    },100);
};
</script>"""


class ThreadsMedia(unittest.TestCase):
    def test_one_install_two_profiles_and_rollback(self):
        self.addCleanup(verify_cleanup, window_keys(), 10)
        repo = Path(__file__).resolve().parents[1]
        provider = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', repo))
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        image, video = tmp / 'black frame.png', tmp / 'black frame.mp4'
        for path, args in [(image, ['-frames:v', '1']), (video, ['-c:v', 'libx264'])]:
            subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i',
                            'color=black:s=64x64:d=1', *args, str(path)], check=True)
        site = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Page))
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.shutdown)
        origin = f'http://127.0.0.1:{site.server_port}'
        home = tmp / 'hermes'
        self.enterContext(test_host(home, provider))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(home)))
        config = home / 'config.yaml'
        config.write_text(config.read_text().replace('browser:', 'browser:\n  allow_private_urls: true'))

        def local_package(source, name):
            folder = tmp / name
            shutil.copytree(source / 'docs/examples/threads', folder)
            path = folder / 'manifest.json'
            manifest = json.loads(path.read_text())
            self.assertEqual(manifest['origins'], ['https://www.threads.com'])
            manifest['origins'] = [origin]
            path.write_text(json.dumps(manifest))
            return manifest

        old = local_package(provider, 'before')
        new = local_package(repo, 'after')
        setup = f"""
import sys, time
sys.path.insert(0, {str(provider)!r})
from site_packages import install_site, list_sites, disable_site, restore_site, remove_site, site_manifests
from site_runner import run_site_step
from site_reader import resolve_control, list_controls
image, video = {str(image)!r}, {str(video)!r}
def fresh():
    goto_url({origin!r})
    wait_for_element('#tools button', timeout=10)
def counts():
    return js('[changes,elsewhere,posts,clicked,box.innerText]')
def inspect():
    return run_site_step(js,'threads','periksa_media',dict(account='/@shop'))['status']
def attach(*files, account='/@shop'):
    return run_site_step(js,'threads','lampirkan_media',dict(account=account,files=list(files),cdp=cdp))
"""
        task = Task(home)
        try:
            task.select('Default')
            task.run(setup + f"""
fresh()
install_site(js, {str(repo / 'docs/examples/tiktok')!r})
install_site(js, {str(tmp / 'before')!r})
doc = cdp('DOM.getDocument')['root']['nodeId']
node = cdp('DOM.querySelector', nodeId=doc, selector='#tools input')['nodeId']
cdp('DOM.setFileInputFiles',nodeId=node,files=[image,video])
wait_for_element('#previews video', timeout=6)
assert counts() == [1,0,0,0,'existing']
assert js("q('#previews').children.length") == 2
install_site(js, {str(tmp / 'after')!r})
""")
            print('DIRECT_MEDIA_PASS', flush=True)
        finally:
            task.end()

        task = Task(home)
        try:
            task.select('Default')
            task.run(setup + """
fresh()
def lookup(account='/@shop'):
    return resolve_control(js,'threads','editor_postingan',account=account)['status']
assert lookup() == 'matched'
js("q('nav button').setAttribute('aria-label','Utas baru');q('nav button svg').removeAttribute('title')")
assert lookup() == 'matched', lookup()
assert lookup('/@other') == 'account_mismatch'
js("q('nav button').after(q('nav button').cloneNode(true))")
assert lookup() == 'ambiguous_control'
fresh()
status = inspect()
assert status == 'ready', status
assert counts() == [0,0,0,0,'existing']
result = attach(image,video)
assert result == dict(status='attached',count=2), result
assert js("q('#previews').children.length") == 2
assert attach(image)['status'] != 'attached'
assert counts() == [1,0,0,0,'existing']
""")
        finally:
            task.end()
        self.assertEqual(new['version'], '7.5')
        for key, spec in old['controls'].items():
            if key == 'editor_postingan':
                current = new['controls'][key]
                self.assertEqual(current['account'], spec['account'])
                self.assertLessEqual(set(spec['selectors']), set(current['selectors']))
            else:
                self.assertEqual(new['controls'][key], spec)
        self.assertLessEqual(set(old['automations']), set(new['automations']))
        task = Task(home)
        try:
            task.select('Profile 1')
            task.run(setup + CHECKS)
        finally:
            task.end()

        versions = dict.fromkeys((old['version'], new['version']))
        for version in versions:
            task = Task(home)
            try:
                task.select('Default')
                task.run(setup + f"""
fresh()
restore_site(js,'threads',{version!r})
assert len(list_controls(js)) == {len((old if version == old['version'] else new)['controls'])}
assert inspect() == {'inactive' if version == '7.2' else 'ready'!r}
assert counts() == [0,0,0,0,'existing']
""")
                if version == new['version']:
                    task.run(setup + """
other, = site_manifests('https://www.tiktok.com')
remove_site('threads')
assert inspect() == 'inactive' and not list_controls(js)
assert [s['package'] for s in list_sites()] == ['tiktok']
assert list(site_manifests('https://www.tiktok.com')) == [other]
fresh()
assert counts() == [0,0,0,0,'existing']
""")
            finally:
                task.end()


CHECKS = """
fresh()
assert attach(image,account='/@other')['status'] == 'account_mismatch'
assert counts() == [0,0,0,0,'existing']
hit = resolve_control(js,'threads','pilih_media',account='/@shop')
assert hit['status']=='matched', hit
for mutate in [
    "q('h1').textContent='Balasan'",
    "history.replaceState({}, '', '/messages/t/42/')",
    "box.setAttribute('aria-placeholder','Balas ke pengirim')",
    "owner.after(owner.cloneNode(true))",
    "dialog.after(dialog.cloneNode(true))",
    "box.after(box.cloneNode(true))",
    "picker.after(picker.cloneNode())",
    "picker.disabled=true",
    "button.disabled=true",
    "q('#previews').append(q('aside img').cloneNode())",
    "q('#previews').append(document.createElement('video'))",
    "picker.accept='video/mp4'",
    "dialog.setAttribute('aria-busy','true')",
]:
    fresh()
    js(mutate)
    result = attach(image)
    assert result['status'] != 'attached' and counts() == [0,0,0,0,'existing'], (mutate,result,counts())
fresh()
js("picker.multiple=false")
assert attach(image,video)['status'] != 'attached' and counts()[0]==0
fresh()
js("picker.remove();mode='lazy'")
assert inspect() == 'picker_closed' and counts()[3] == 0
result = attach(image)
assert result == dict(status='attached',count=1) and counts()==[1,0,0,1,'existing'], (result,counts())
for mode,expected in [('changed','account_mismatch'),('wrong','file_unconfirmed'),
                      ('replaced','editor_changed'),('failed','media_error'),
                      ('extra','preview_mismatch'),('short','processing'),('outside','processing'),
                      ('detached','attached')]:
    fresh()
    js('mode='+repr(mode))
    result = attach(image,video) if mode=='short' else attach(video)
    assert result['status'] == expected, (mode,result)
    assert counts()==[1,0,0,0,'existing'], (mode,counts())
fresh()
disable_site('threads')
assert inspect() == 'inactive' and not list_controls(js)
restore_site(js,'threads','7.5')
assert inspect() == 'ready'
assert counts()==[0,0,0,0,'existing']
js("q('h1').textContent='Balasan';box.setAttribute('aria-placeholder','Balas ke pengirim')")
reply = resolve_control(js,'threads','pilih_media',account='/@shop')
assert reply['status'] == 'no_control', reply['status']
"""
