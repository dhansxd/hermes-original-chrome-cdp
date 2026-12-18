"""Compare the native picker and the optional package on two local origins."""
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


CHANNEL = '/channel/UC' + 'a' * 22
ROUTE = CHANNEL + '/videos/upload'


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == '/upload':
            self.send_response(302)
            self.send_header('Location', self.server.studio + ROUTE)
            self.end_headers()
            return
        if self.path not in (CHANNEL, ROUTE, '/'):
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(PAGE.replace('CHANNEL', CHANNEL).encode())


PAGE = """<!doctype html>
<style>
ytcp-uploads-dialog,ytcp-uploads-file-picker,ytcp-upload-video-button {display:block}
[hidden]{display:none!important}
</style>
<ytcp-home-button><a id="home-button" href="CHANNEL">Studio</a></ytcp-home-button>
<ytcp-upload-video-button><div id="upload-button"><button>Unggah</button></div></ytcp-upload-video-button>
<ytcp-quick-actions hidden><ytcp-icon-button id="upload-icon">Upload video</ytcp-icon-button></ytcp-quick-actions>
<input type="file" id="unrelated">
<ytcp-uploads-dialog hidden>
  <ytcp-uploads-file-picker><div id="content">
    <input type="file" multiple aria-hidden="true" style="display:none">
    <div id="select-files-button"><button>Pilih file</button></div>
  </div></ytcp-uploads-file-picker>
  <form><button id="done-button">Simpan</button></form>
</ytcp-uploads-dialog>
<script>
const q = s => document.querySelector(s);
const dialog = q('ytcp-uploads-dialog'), picker = q('ytcp-uploads-file-picker');
const file = picker.querySelector('input'), form = q('form');
const home = q('#home-button');
let files = 0, submits = 0, steps = 0, choices = [], mode = '';
if (location.pathname.endsWith('/upload')) dialog.hidden = false;
q('#upload-button button').onclick = () => dialog.hidden = false;
q('#upload-icon').onclick = () => dialog.hidden = false;
form.onsubmit = e => {e.preventDefault();submits++};
document.addEventListener('change', e => {if (e.target.type==='file') files++}, true);
function options(parent, names) {
    for (const name of names) {
        const el = document.createElement('tp-yt-paper-radio-button');
        el.setAttribute('name',name);
        el.textContent = name;
        el.onclick = () => {
            choices.push(name);
            for (const node of parent.children) node.setAttribute('aria-checked', String(node===el));
        };
        parent.append(el);
    }
}
file.onchange = () => {
    picker.hidden = true;
    if (mode === 'limit') {
        form.insertAdjacentHTML('beforeend','<div class="error-area">Batas upload harian tercapai</div>');
        return;
    }
    if (mode === 'switch') home.href = '/channel/another';
    if (mode === 'wrong') {
        const dt = new DataTransfer();
        dt.items.add(new File(['x'],'wrong.mp4'));
        file.files = dt.files;
    }
    if (mode === 'processing') form.setAttribute('aria-busy','true');
    setTimeout(() => {
        form.insertAdjacentHTML('beforeend',
            '<a id="video-url" href="https://youtu.be/ABCdeFGhI_0">Tautan</a>' +
            '<section id="details"><div id="description-textarea"><div id="textbox" contenteditable="true">prior</div></div>' +
            '<div id="title-textarea"><div id="textbox" contenteditable="true">filename</div></div>' +
            '<div id="audience"></div></section><div id="next-button"><button type="button">Lanjut</button></div>');
        options(q('#audience'),['VIDEO_MADE_FOR_KIDS_MFK','VIDEO_MADE_FOR_KIDS_NOT_MFK']);
        const title = q('#title-textarea #textbox');
        if (['shorts','delayed','early-swap'].includes(mode)) {
            q('#video-url').href = 'https://youtube.com/shorts/ABCdeFGhI_0';
            form.insertAdjacentHTML('beforeend', '<ytcp-video-upload-progress>' +
                '<span class="progress-label">Memproses hingga HD ... 3 menit lagi</span></ytcp-video-upload-progress>');
            if (mode !== 'shorts') {
                title.setAttribute('aria-disabled','true');
                if (mode === 'early-swap')
                    setTimeout(() => q('#video-url').href = 'https://youtu.be/abcdefghijk', 500);
                setTimeout(() => title.removeAttribute('aria-disabled'), 650);
            }
        }
        if (mode === 'duplicate') title.after(title.cloneNode(true));
        if (mode === 'revert') title.oninput = () => setTimeout(()=>title.textContent = 'changed',30);
        if (mode === 'swap') title.oninput = () => q('#video-url').href='https://youtu.be/abcdefghijk';
        q('#next-button button').onclick = () => {
            steps++;
            if (mode === 'stuck') return;
            q('#details').hidden = true;
            if (steps === 2) {
                q('#next-button').hidden = true;
                form.insertAdjacentHTML('beforeend','<div id="privacy-radios"></div>');
                options(q('#privacy-radios'),['PRIVATE','UNLISTED','PUBLIC']);
            }
        };
    },120);
};
</script>"""


class YouTubeUpload(unittest.TestCase):
    def test_channel_bound_upload_and_lifecycle(self):
        self.addCleanup(verify_cleanup, window_keys(), 10)
        repo = Path(__file__).resolve().parents[1]
        provider = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', repo))
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        video = tmp / 'black frame.mp4'
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i',
                        'color=black:s=64x64:d=1', '-c:v', 'libx264', str(video)], check=True)
        servers = [self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Page)) for _ in range(2)]
        web, studio = [f'http://127.0.0.1:{s.server_port}' for s in servers]
        for server in servers:
            server.studio = studio
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.shutdown)
        home = tmp / 'hermes'
        self.enterContext(test_host(home, provider))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(home)))
        config = home / 'config.yaml'
        config.write_text(config.read_text().replace('browser:', 'browser:\n  allow_private_urls: true'))
        setup = f"""
import sys, time
sys.path.insert(0, {str(provider)!r})
from site_packages import install_site, list_sites, disable_site, restore_site, remove_site, site_manifests
from site_runner import run_site_step
from site_reader import resolve_control, list_controls
web, studio, channel, video = {web!r}, {studio!r}, {CHANNEL!r}, {str(video)!r}
def fresh(url=web+'/upload'):
    goto_url(url)
    wait_for_element('#home-button', timeout=10)
def counts():
    return js('[files,submits,steps,choices,unrelated.files.length]')
def prepare(**options):
    args = dict(account=channel, video=video, title='Title 42', description='Details 42', cdp=cdp)
    args.update(options)
    return run_site_step(js, 'youtube', 'siapkan_video', args)
def inspect():
    return run_site_step(js, 'youtube', 'periksa_editor', dict(account=channel))['status']
"""
        task = Task(home)
        try:
            task.select('Default')
            task.run(setup + """
fresh()
assert inspect() == 'inactive'
doc = cdp('DOM.getDocument')['root']['nodeId']
node = cdp('DOM.querySelector', nodeId=doc, selector='ytcp-uploads-file-picker input')['nodeId']
cdp('DOM.setFileInputFiles', nodeId=node, files=[video])
wait_for_element('#title-textarea', timeout=8)
for key, value in [('title','Title 42'),('description','Details 42')]:
    js("(()=>{const box=q('#"+key+"-textarea #textbox');box.focus();getSelection().selectAllChildren(box)})()")
    cdp('Input.insertText', text=value)
    assert js("q('#"+key+"-textarea #textbox').innerText") == value
assert counts() == [1,0,0,[],0]
""")
            print('DIRECT_UPLOAD_PASS', flush=True)
            for name in ['threads', 'tiktok']:
                task.run(setup + f"install_site(js, {str(repo / 'docs/examples' / name)!r})")
            source = repo / 'docs/examples/youtube'
            shutil.copytree(source, tmp / 'youtube')
            manifest = tmp / 'youtube/manifest.json'
            spec = json.loads(manifest.read_text())
            self.assertEqual(spec['origins'], ['https://www.youtube.com', 'https://studio.youtube.com'])
            spec['origins'] = [web, studio]
            manifest.write_text(json.dumps(spec))
            task.run(setup + f"install_site(js, {str(tmp / 'youtube')!r})")
            task.run(setup + """
fresh()
status = inspect()
assert status == 'ready', status
result = prepare()
assert result == dict(status='prepared',video_id='ABCdeFGhI_0'), result
assert js("q('#title-textarea #textbox').innerText") == 'Title 42'
assert js("q('#description-textarea #textbox').innerText") == 'Details 42'
assert prepare()['status'] != 'prepared'
assert counts() == [1,0,0,[],0]
""")
        finally:
            task.end()
        task = Task(home)
        try:
            task.select('Profile 1')
            task.run(setup + VARIANTS)
            task.run(setup + CHECKS)
        finally:
            task.end()


VARIANTS = """
fresh(studio+channel)
js("q('ytcp-upload-video-button').hidden=true;q('ytcp-quick-actions').hidden=false")
def lookup(owner):
    return resolve_control(js,'youtube','buka_unggahan',account=owner)
hit = lookup(channel)
assert lookup('/channel/other')['status'] == 'account_mismatch'
if hit['status'] == 'matched':
    click_at_xy(*hit['point'])
    assert inspect() == 'ready'
fresh()
js("mode='shorts'")
result = prepare()
assert (hit['status'],result) == ('matched',dict(status='prepared',video_id='ABCdeFGhI_0')), (hit,result)
assert counts() == [1,0,0,[],0]
assert prepare()['status'] == 'editor_occupied' and counts()[0]==1
fresh()
js("mode='delayed'")
assert prepare()['status']=='prepared'
assert counts()==[1,0,0,[],0]
fresh(studio+channel)
js("q('ytcp-quick-actions').hidden=false")
assert lookup(channel)['status'] == 'ambiguous_control'
fresh()
js("mode='early-swap'")
assert prepare()['status'] == 'video_changed'
assert js("q('#title-textarea #textbox').innerText") == 'filename'
assert counts()==[1,0,0,[],0]
"""


CHECKS = """
fresh(web+channel+'/videos/upload')
threads, = site_manifests('https://www.threads.com')
tiktok, = site_manifests('https://www.tiktok.com')
assert threads['id'] == 'threads'
assert prepare()['status'] == 'studio_required'
assert counts() == [0,0,0,[],0]
fresh(studio+channel)
assert inspect() == 'no_dialog'
control = resolve_control(js,'youtube','buka_unggahan',account=channel)
assert control['status'] == 'matched', control
click_at_xy(*control['point'])
assert inspect() == 'ready'
assert prepare(account='/channel/another')['status'] == 'channel_mismatch'
assert prepare(video=video+'.txt')['status'] == 'invalid_video'
assert prepare(made_for_kids='false')['status'] == 'invalid_audience'
assert prepare(visibility='unknown')['status'] == 'invalid_visibility'
assert counts() == [0,0,0,[],0]
result = prepare(made_for_kids=False, visibility='UNLISTED')
assert result == dict(status='prepared',video_id='ABCdeFGhI_0',visibility='UNLISTED'), result
assert counts() == [1,0,2,['VIDEO_MADE_FOR_KIDS_NOT_MFK','UNLISTED'],0], counts()
fresh()
js("mode='stuck'")
result = prepare(visibility='PRIVATE')
assert result['status'] != 'prepared' and counts() == [1,0,1,[],0], (result,counts())
fresh()
tab = current_tab()
new_tab()
fresh()
def switch_after_check(expression):
    value = js(expression)
    if expression == 'performance.timeOrigin':
        switch_tab(tab)
    return value
result = run_site_step(switch_after_check, 'youtube', 'siapkan_video',
                       dict(account=channel,video=video,title='Title 42',cdp=cdp))
assert current_tab()['targetId'] == tab['targetId']
assert result['status'] == 'page_changed' and counts() == [0,0,0,[],0], result
for mutate in ['home.remove()', 'home.after(home.cloneNode(true))', 'file.disabled=true',
               'file.after(file.cloneNode())', 'dialog.after(dialog.cloneNode(true))',
               'history.replaceState({}, "", "/channel/wrong")',
               'dialog.insertAdjacentHTML("beforeend","<div class=error-area>Limit</div>")',
               'dialog.insertAdjacentHTML("beforeend","<a href=https://youtu.be/ABCdeFGhI_0>Old</a>")']:
    fresh()
    js(mutate)
    result = prepare()
    assert result['status'] != 'prepared' and counts() == [0,0,0,[],0], (mutate,result,counts())
for mode, status in [('switch','channel_mismatch'), ('wrong','file_unconfirmed'), ('limit','upload_limit'),
                     ('processing','processing'), ('duplicate','ambiguous_editor'), ('revert','text_unconfirmed'),
                     ('swap','video_changed')]:
    fresh()
    js('mode='+repr(mode))
    result = prepare(made_for_kids=True,visibility='PRIVATE')
    assert result['status'] == status, (mode,result)
    if mode == 'processing':
        assert result.get('video_id') == 'ABCdeFGhI_0'
    assert prepare()['status'] != 'prepared' and counts() == [1,0,0,[],0], (mode,counts())
fresh()
disable_site('youtube')
assert inspect() == 'inactive' and not list_controls(js)
restore_site(js,'youtube','1.1')
assert inspect() == 'ready'
remove_site('youtube')
assert inspect() == 'inactive' and not list_controls(js)
assert sorted(s['package'] for s in list_sites()) == ['threads','tiktok']
assert list(site_manifests('https://www.threads.com')) == [threads]
assert list(site_manifests('https://www.tiktok.com')) == [tiktok]
fresh()
assert counts() == [0,0,0,[],0]
"""
