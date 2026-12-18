"""One local video, original Chrome and native browser_exec. No network upload."""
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


class Studio(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == '/upload':
            self.send_response(302)
            self.send_header('Location', '/tiktokstudio/upload')
            self.end_headers()
            return
        if self.path != '/tiktokstudio/upload':
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(PAGE.encode())


PAGE = r"""<!doctype html>
<button id="avatar" data-tt="Header_NewHeader_Clickable" aria-haspopup="menu" aria-expanded="false">
  <img data-tt="components_Avatar_AvatarImg" alt="account"></button>
<div id="menu" data-tt="Header_NewHeader_TUXMenu" hidden>
  <a data-tt="Header_NewHeader_TUXMenuItem" href="/@studio">Profile</a></div>
<form class="upload"><div>
  <div data-e2e="select_video_container">
    <button type="button" data-e2e="select_video_button">Pilih video</button></div>
  <input type="file" accept="video/*" hidden>
</div>
<button type="submit">Post</button></form>
<script>
const form = document.querySelector('form'), file = form.querySelector('input');
const profile = document.querySelector('a');
profile.href = profile.href;
let changes = 0, posts = 0, mode = '';
let edits = 0, plays = 0;
avatar.onclick = () => {
    if (menu.hidden && avatar.getBoundingClientRect().left >= innerWidth) return;
    menu.hidden = !menu.hidden;
    avatar.setAttribute('aria-expanded', String(!menu.hidden));
};
form.onsubmit = event => { event.preventDefault(); posts++; };
file.onchange = () => {
    changes++;
    const selected = file.files[0];
    if (mode.startsWith('canvas')) {
        file.value = '';
        form.className = 'upload-editor';
        file.parentElement.remove();
        form.insertAdjacentHTML('beforeend',
            '<div id="filename"></div><div id="progress">99%</div>' +
            '<div class="public-DraftEditor-content" contenteditable="true">filename</div>' +
            '<div class="mobile-preview-player"><div class="video-player-container">' +
            '<canvas width="1080" height="1920"></canvas></div>' +
            '<div class="video-player-control"><button type="button" class="play-btn play">Putar</button>' +
            '<span id="timer">00:00:00 / 00:00:01</span></div><div id="preview">filename</div></div>');
        const box = form.querySelector('[contenteditable]');
        filename.textContent = mode === 'canvas-wrong' ? 'other.mp4' : selected.name;
        if (mode === 'canvas-other') profile.href = '/@other';
        if (mode === 'canvas-duplicate') {
            const player = form.querySelector('.mobile-preview-player');
            player.after(player.cloneNode(true));
        }
        const auxiliary = document.createElement('video');
        auxiliary.muted = true;
        auxiliary.src = URL.createObjectURL(selected);
        document.body.prepend(auxiliary);
        setTimeout(() => progress.textContent = 'Diunggah（1 MB）', 350);
        form.querySelector('.play-btn').onclick = () => {
            plays++;
            if (mode === 'canvas-menu') avatar.click();
            setTimeout(() => timer.textContent = '00:00:01 / 00:00:01', 200);
        };
        box.oninput = () => {
            edits++;
            if (mode !== 'canvas-stale') {
                setTimeout(() => preview.textContent = box.innerText.replace(/\s+/g,' '), 300);
            }
        };
        return;
    }
    if (mode === 'switched') profile.href = '/@other';
    if (mode === 'wrong') {
        const d = new DataTransfer();
        d.items.add(new File(['bad'], 'other.mp4'));
        file.files = d.files;
    }
    if (mode === 'failed') {
        form.insertAdjacentHTML('beforeend','<div role="alert">Upload failed</div>');
        return;
    }
    if (mode === 'replaced') file.remove();
    const video = document.createElement('video');
    video.muted = true;
    video.onloadedmetadata = () => setTimeout(() => {
        form.insertAdjacentHTML('beforeend', '<div data-e2e="caption_container">' +
            '<div role="combobox" contenteditable="true"></div></div>');
        const box = form.querySelector('[contenteditable]');
        if (mode === 'duplicate') box.after(box.cloneNode(true));
        if (mode === 'revert') box.oninput = () => setTimeout(() => box.textContent = '', 30);
        if (mode === 'busy') form.setAttribute('aria-busy','true');
    }, 100);
    video.src = URL.createObjectURL(selected);
    form.append(video);
};
</script>"""


class TikTokUpload(unittest.TestCase):
    def test_native_upload_and_one_install_for_two_profiles(self):
        self.addCleanup(verify_cleanup, window_keys(), 10)
        root = Path(__file__).resolve().parents[1]
        provider = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', root))
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        video = tmp / 'local black frame.mp4'
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i',
                        'color=black:s=64x64:d=1', '-c:v', 'libx264', str(video)], check=True)
        site = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Studio))
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.shutdown)
        origin = f'http://127.0.0.1:{site.server_port}'
        home = tmp / 'hermes'
        self.enterContext(test_host(home, provider))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(home)))
        config = home / 'config.yaml'
        config.write_text(config.read_text().replace('browser:', 'browser:\n  allow_private_urls: true'))
        setup = f"""
import sys, time
sys.path.insert(0, {str(provider)!r})
from site_packages import install_site, list_sites, disable_site, restore_site, remove_site, site_manifests
from site_reader import list_controls, resolve_control
from site_runner import run_site_step
video = {str(video)!r}
caption = 'test 42 #uji'
def fresh(route='/tiktokstudio/upload'):
    goto_url({origin!r} + route)
    wait_for_element('[data-e2e=select_video_button]', timeout=10)
    assert js('location.pathname') == '/tiktokstudio/upload'
def counts():
    return js("[changes,posts,document.querySelector('[contenteditable]')?.innerText || '']")
def prepare(**options):
    args = dict(account='/@studio', video=video, caption=caption, cdp=cdp)
    args.update(options)
    return run_site_step(js, 'tiktok', 'siapkan_video', args)['status']
"""
        task = Task(home)
        try:
            task.select('Default')
            task.run(setup + """
fresh('/upload')
assert prepare() == 'inactive'
doc = cdp('DOM.getDocument')['root']['nodeId']
node = cdp('DOM.querySelector', nodeId=doc, selector='.upload input[type=file]')['nodeId']
cdp('DOM.setFileInputFiles', nodeId=node, files=[video])
wait_for_element('[contenteditable]', timeout=8)
js("document.querySelector('[contenteditable]').focus()")
cdp('Input.insertText', text=caption)
assert counts() == [1,0,caption], counts()
""")
            print('DIRECT_UPLOAD_PASS', flush=True)
            shutil.copytree(root / 'docs/examples/tiktok', tmp / 'tiktok')
            manifest = tmp / 'tiktok/manifest.json'
            spec = json.loads(manifest.read_text())
            self.assertEqual(spec['origins'], ['https://www.tiktok.com'])
            spec['origins'] = [origin]
            manifest.write_text(json.dumps(spec))
            task.run(setup + f"install_site(js, {str(root / 'docs/examples/threads')!r})\n"
                     f"install_site(js, {str(tmp / 'tiktok')!r})")
            task.run(setup + """
fresh('/upload')
status = prepare()
assert status == 'prepared', status
assert counts() == [1,0,caption], counts()
assert prepare() != 'prepared' and counts() == [1,0,caption]
""")
        finally:
            task.end()

        task = Task(home)
        try:
            task.select('Profile 1')
            task.run(setup + CANVAS)
            task.run(setup + CHECKS)
        finally:
            task.end()


CANVAS = """
insertions = []
def counted(command, **kwargs):
    if command == 'Input.insertText':
        insertions.append(kwargs['text'])
    return cdp(command, **kwargs)
fresh()
js("mode='canvas'")
copy = 'First line\\n\\nSecond line #test'
status = prepare(caption=copy, cdp=counted)
assert status == 'prepared', (status,counts(),js('[plays,edits,form.innerText]'))
assert counts()[:2] == [1,0] and js('plays') == 1, (counts(),js('[plays,edits]'))
assert counts()[2].split() == copy.split(), counts()
assert js('preview.innerText') == 'First line Second line #test', js('preview.innerText')
assert prepare(cdp=counted) != 'prepared' and js('[changes,plays,posts]') == [1,1,0]
assert insertions == [copy], insertions
for mode,expected,edits in [('canvas-wrong','file_unconfirmed',0), ('canvas-other','account_mismatch',0),
                            ('canvas-duplicate','ambiguous_editor',0),
                            ('canvas-stale','caption_unconfirmed',1), ('canvas-menu','prepared',1)]:
    fresh()
    js('mode='+repr(mode))
    result = prepare()
    assert result == expected and js('[changes,edits,posts]') == [1,edits,0], (mode,result,counts())
"""


CHECKS = """
fresh()
threads, = site_manifests('https://www.threads.com')
assert threads['id'] == 'threads'
js("document.body.style.width='150vw';avatar.style.marginLeft='110vw'")
assert resolve_control(js,'tiktok','menu_akun')['status'] == 'offscreen'
check = run_site_step(js, 'tiktok', 'periksa_editor', dict(account='/@studio'))
assert check == {'status':'ready'}, (check, js('scrollX'), resolve_control(js,'tiktok','pilih_video'))
assert counts() == [0,0,''] and js('menu.hidden')
assert resolve_control(js,'tiktok','pilih_video')['status'] == 'matched'
fresh()
assert prepare(account='/@other') == 'account_mismatch'
assert prepare(video=video+'.txt') == 'invalid_video'
assert prepare(caption='') == 'caption_required'
assert prepare(account=None) == 'account_required'
assert prepare(cdp=None) == 'browser_required'
assert counts() == [0,0,'']
for mutation in [
    'avatar.remove()',
    'avatar.disabled=true',
    'form.insertAdjacentHTML("afterend", "<div style=position:fixed;inset:0></div>")',
    'profile.href="https://example.org/@studio"',
    'profile.after(profile.cloneNode(true))',
    'file.after(file.cloneNode())',
    'form.after(form.cloneNode(true))',
    'form.append(document.createElement("video"))',
    'form.insertAdjacentHTML("beforeend", "<div role=progressbar>20%</div>")',
    'file.disabled=true',
    'file.accept="image/*"',
    'form.insertAdjacentHTML("afterend", "<iframe data-tt=Upload_index_iframe></iframe>")',
    'history.replaceState({}, "", "/login")',
]:
    fresh()
    js(mutation)
    result = prepare()
    assert result != 'prepared' and counts() == [0,0,''], (mutation,result,counts())
for mode in ['wrong','failed','switched','duplicate','revert','busy','replaced']:
    fresh()
    js('mode='+repr(mode))
    result = prepare()
    expected = {'wrong':'file_unconfirmed', 'failed':'upload_error', 'switched':'account_mismatch',
                'duplicate':'ambiguous_editor', 'revert':'caption_unconfirmed',
                'busy':'processing', 'replaced':'prepared'}
    assert result == expected[mode], (mode,result)
    assert counts() == [1,0,caption if mode == 'replaced' else ''], (mode,counts())
    assert prepare() != 'prepared' and counts()[0:2] == [1,0]
fresh()
disable_site('tiktok')
assert not list_controls(js) and prepare() == 'inactive'
restore_site(js,'tiktok','1.1')
assert prepare() == 'prepared' and counts() == [1,0,caption]
remove_site('tiktok')
assert not list_controls(js) and prepare() == 'inactive'
assert list(site_manifests('https://www.threads.com')) == [threads]
assert list_sites() == [dict(package='threads',version=threads['version'],enabled=True)]
fresh()
assert counts() == [0,0,'']
"""
