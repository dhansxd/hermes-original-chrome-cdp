"""Original Chrome learns DOM and screenshot clicks through native Hermes browser_exec."""
import json
import os
import sqlite3
import shutil
import sys
import tempfile
import threading
import time
import uuid
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agent.browser_registry import get_provider
from gateway.session_context import clear_session_vars, set_session_vars
from hermes_cli.plugins import get_plugin_manager, invoke_hook
from hermes_cli.plugins_manifest import parse_manifest_file
from hermes_constants import set_hermes_home_override
from model_tools import handle_function_call
from native_windows import native_fixture_call, verify_cleanup, window_keys
from tools.browser_session_lifecycle import cleanup_profile_browsers


class Fixture(BaseHTTPRequestHandler):
    version = 1

    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path.partition('?')[0] != '/receive':
            self.send_error(404)
            return
        self.rfile.read(int(self.headers.get('Content-Length', 0)))
        self.server.form_submissions.append(self.path)
        self.send_response(303)
        self.send_header('Location', '/fixture-frame')
        self.end_headers()

    def do_GET(self):
        body = f"""<!doctype html><title>Learned controls fixture</title>
<style>
body {{ margin: 0; }}
button {{ margin: 42px 0 0 85px; padding: 10px 18px; background: rgb(17,203,101); border: 0; }}
#banner {{ position: fixed; inset: 0; z-index: 100; background: #ddd; }}
</style>
<button id="details-{self.version}" aria-expanded="false" type="button">Show details</button>
<div id="banner" hidden>Fixture banner</div>
<script>
window.addEventListener('click', event => {{
  document.body.dataset.event = JSON.stringify([event.target.id, event.clientX, event.clientY]);
}});
document.querySelector('button').onclick = event => {{
  event.currentTarget.setAttribute('aria-expanded', 'true');
  document.body.dataset.clicked = event.currentTarget.id;
}};
</script>""".encode()
        if self.path.startswith('/row-buttons'):
            body = b'''<!doctype html><ul><li>First item <button aria-haspopup=true> </button></li>
<li>Next item <button aria-haspopup=true> </button></li></ul>
<script>
if (location.search) document.querySelector('ul').append(document.querySelector('li:last-child').cloneNode(true));
document.querySelector('ul').onclick = e => {
    e.target.dataset.clicked = 'yes';
    if (location.pathname.endsWith('/one')) e.target.remove();
};
</script>'''
        if self.path == '/toggle':
            body = b"""<!doctype html><title>Toggle fixture</title>
<button type="button" id="pin" aria-pressed="false">Pin</button>
<output>0</output>
<script>
document.querySelector('button').onclick = ({currentTarget}) => {
    currentTarget.setAttribute('aria-pressed', currentTarget.getAttribute('aria-pressed') === 'false');
    const count = document.querySelector('output');
    count.textContent = Number(count.textContent) + 1;
};
</script>"""
        if self.path in ('/release-click', '/rendered-click'):
            if self.path == '/release-click':
                self.server.allow_result.wait(8)
            else:
                self.server.rendered.set()
            self.send_response(204)
            self.end_headers()
            return
        if self.path.startswith('/inline-editor'):
            body = b"""<!doctype html><meta charset=utf-8><title>Record editor</title>
<style>.commit{display:inline-block;padding:12px;cursor:pointer}</style>
<main><h1>Records</h1><div class="editor"><input aria-label="Draft">
<footer><button>Discard</button><button class="commit">Apply update</button></footer></div><aside></aside></main>
<script>
const editor = document.querySelector('.editor'), receipt = document.querySelector('aside');
let apply = document.querySelector('.commit');
if (location.pathname.endsWith('/visual')) {
  const custom = document.createElement('span');
  custom.textContent = apply.textContent; custom.className = 'commit'; apply.replaceWith(custom); apply = custom;
}
if (location.search === '?covered') {
  const b=apply.getBoundingClientRect(), cap=document.createElement('i');
  cap.style.cssText='position:fixed;width:6px;height:6px;left:'+(b.x+b.width/2-3)+'px;top:'+(b.y+b.height/2-3)+'px';
  editor.append(cap);
}
document.body.dataset.clicks = 0;
apply.addEventListener('click', async () => {
  document.body.dataset.clicks = Number(document.body.dataset.clicks) + 1;
  await fetch('/release-click', {cache:'no-store'});
  if (location.search === '?replace') editor.replaceWith(editor.cloneNode(true));
  else if (location.search === '?remove-only') apply.remove();
  else if (location.search !== '?keep') editor.remove();
  receipt.textContent = 'Fixture response';
  await fetch('/rendered-click', {cache:'no-store'});
});
</script>"""
        elif self.path == '/resident-layer':
            body = b"""<!doctype html><title>Editor</title><button id=open>Open editor</button>
<div id=layers style="min-height:8px"></div>
<script>
const layers = document.querySelector('#layers');
document.querySelector('#open').onclick = () => {
  document.body.dataset.opens = Number(document.body.dataset.opens || '0') + 1;
  const footer = document.createElement('footer');
  footer.innerHTML = '<button>Close editor</button><button>Accept</button>';
  layers.append(footer);
  footer.firstChild.onclick = () => { footer.remove(); layers.innerHTML = '<button hidden>Hidden template</button>'; };
};
</script>"""
        elif self.path.startswith('/media-items'):
            body = b"""<!doctype html><main></main><script>
const items = location.search === '?two' ? ['Another title', 'Other title'] :
  [location.search === '?first' ? 'First title' : 'Another title'];
for (const title of items) {
  const group = document.createElement('article');
  group.setAttribute('aria-label',title);
  group.innerHTML = '<div style="height:140px;background:#eee"><span role="img" aria-hidden="true">Play item</span></div>';
  group.firstChild.onclick = () => {
    history.pushState({}, '', '/open-item');
    document.querySelector('main').textContent = 'Opened ' + title;
  };
  document.querySelector('main').append(group);
}
</script>"""
        elif self.path.startswith('/composer-result'):
            body = b"""<!doctype html>
<section><div contenteditable=true role=textbox>Draft</div><button>Send draft</button></section>
<button>Other action</button><script>
const send = document.querySelector('button'), editor = document.querySelector('[contenteditable]');
send.onclick = async () => {
  await fetch('/release-click', {cache:'no-store'});
  editor.textContent = '';
  if (location.search !== '?partial') send.disabled = true;
  if (location.search === '?remount') {
    editor.replaceWith(editor.cloneNode(true));
    send.replaceWith(send.cloneNode(true));
  }
  await fetch('/rendered-click', {cache:'no-store'});
};
</script>"""
        elif self.path.startswith('/late-result'):
            body = """<!doctype html><meta charset=utf-8>
<section><button type=button aria-label='Transfer item' id=send>Transfer item</button></section>
<div role=status></div><button id=next>Elsewhere</button>
<script>
let clicks = 0;
const trigger = document.querySelector('#send'), notice = document.querySelector('[role=status]');
if (location.search === '?toggle') {
  trigger.setAttribute('aria-pressed','false');
  trigger.setAttribute('aria-label','Shared switch');
}
const result = location.search.slice(1);
if (result === 'revised') trigger.id = 'send-v2';
if (result === 'preexisting') notice.textContent = 'fixture-accepted';
trigger.onclick = async () => {
  document.body.dataset.clicks = String(++clicks);
  await fetch('/release-click', {cache:'no-store'});
  if (result === 'toggle') trigger.setAttribute('aria-pressed','true');
  if (result === 'rerender') trigger.replaceWith(trigger.cloneNode(true));
  else if (result !== 'toggle' && result !== 'error') trigger.parentElement.remove();
  if (result === 'invalid') document.querySelector('#next').setAttribute('aria-invalid','true');
  notice.textContent = 'fixture-' + (result === 'preexisting' ? 'accepted' : result);
  await fetch('/rendered-click', {cache:'no-store'});
};
</script>""".encode()
        elif self.path == '/external-link':
            body = (f'<a href="http://localhost:{self.server.server_port}/external-redirect">Leave site</a>'
                    f'<a href="http://localhost:{self.server.server_port}/external-redirect" '
                    'onclick="event.preventDefault()">Canceled external link</a>').encode()
        elif self.path == '/external-redirect':
            self.send_response(302)
            self.send_header('Location', f'http://127.0.0.1:{self.server.server_port}/external-final')
            self.end_headers()
            return
        elif self.path.startswith('/new-controls'):
            body = b"""<!doctype html><title>Site controls</title>
<button aria-controls="options" id="open-panel" style="background:rgb(17,203,101);margin:42px">
Open options</button>
<div id="options" role="menu" hidden>Site options</div>
<a id="page-link" href="/page-do-not-persist-route"><svg width="24" height="16">
<title>Open page</title><rect width="24" height="16" /></svg><span hidden>Open page</span></a>
<a id="spa-link" href="/spa">Open settings</a>
<a id="cancel-link" href="/canceled">Canceled link</a>
<script>
document.querySelector('#open-panel').onclick = () => {
    document.querySelector('#options').hidden = false;
};
document.querySelector('#spa-link').onclick = event => {
    event.preventDefault();
    history.pushState({}, '', '/spa');
};
document.querySelector('#cancel-link').onclick = event => event.preventDefault();
</script>"""
        elif self.path == '/basic-actions':
            body = '''<!doctype html><meta charset=utf-8><title>Basic browser actions</title>
<section id="summary">
  <h1>Browser fixture</h1>
  <p class="detail">Halo dari Chrome.</p>
  <p class="detail">مرحبا</p>
  <p class="detail" hidden>Hidden fixture text</p>
</section>
<textarea id="note">start: </textarea>
<div id="inputs">
  <input class="ambiguous" value="first">
  <input class="ambiguous" value="second">
</div>
<script>
const note = document.getElementById('note');
note.addEventListener('change', () => document.body.dataset.changed = 'yes');
</script>'''.encode()
        elif self.path == '/basic-next':
            body = b'<!doctype html><title>Next browser page</title><main id="next"></main>'
        elif self.path == '/':
            body = b"""<!doctype html><title>Flow project list</title>
<flow-project-card style="display:block">
  <a class="project-thumbnail-container" aria-label="Open project" href="/project/other">Other thumbnail</a>
  <span class="project-title-text">Other project</span>
</flow-project-card>
<flow-project-card style="display:block">
  <a class="project-thumbnail-container" aria-label="Open project" href="/project/existing">Project thumbnail</a>
  <span class="project-title-text">Existing project</span>
  <button onclick="document.body.dataset.edited='yes'">Edit</button>
</flow-project-card>
<flow-project-card style="display:block">
  <a class="project-thumbnail-container" aria-label="Open project" href="/project/duplicate">Duplicate thumbnail</a>
  <span class="project-title-text">Other project</span>
</flow-project-card>
<flow-project-card style="display:block">
  <a class="project-thumbnail-container" aria-label="Open project" href="/not-a-project">Invalid thumbnail</a>
  <span class="project-title-text">Invalid project</span>
</flow-project-card>
<flow-project-card style="display:block">
  <a class="project-thumbnail-container" aria-label="Open project" href="/project/canceled"
     onclick="event.preventDefault(); document.body.dataset.canceled=String(1+Number(document.body.dataset.canceled||0))">Canceled thumbnail</a>
  <span class="project-title-text">Canceled project</span>
</flow-project-card>"""
        elif self.path.startswith('/mapped-controls') or self.path.split('?', 1)[0] in (
                '/project/existing', '/app/speech-synthesis/text-to-speech'):
            body = b"""<!doctype html><title>Packaged controls</title>
<button aria-label="Tools" onclick="document.querySelector('#tools').hidden=false">Tools</button>
<div id="tools" role="menu" hidden><span aria-label="Create image">Create image</span></div>
<button class="settings-trigger-button"
        onclick="document.querySelector('flow-prompt-box-settings').hidden=false">Settings</button>
<flow-prompt-box-settings hidden>
  <button aria-haspopup="menu" onclick="document.querySelector('#flow-models').hidden=false">Veo</button>
</flow-prompt-box-settings>
<div id="flow-models" role="menu" hidden>
  <button role="menuitem">Veo Fast</button><button role="menuitem">Veo Quality</button>
</div>
<button data-test-id="bard-mode-menu-button" aria-label="Pilih model Gemini"
        onclick="openGeminiModels()">Pro</button>
<div id="gemini-models" role="listbox" hidden>
  <div role="option" style="min-height:18px">Fast</div><div role="option" style="min-height:18px">Pro</div>
</div>
<flow-agent-panel>
  <button aria-label="Setelan agen" onclick="document.querySelector('flow-unified-settings-view').hidden=false">
    Agent settings
  </button>
</flow-agent-panel>
<flow-unified-settings-view hidden>
  <button id="image-defaults" class="image-defaults-row" onclick="document.querySelector('flow-generation-defaults-view').hidden=false">
    Image defaults
  </button>
  <button class="video-defaults-row" onclick="document.querySelector('flow-generation-defaults-view').hidden=false">
    Video defaults
  </button>
</flow-unified-settings-view>
<flow-generation-defaults-view hidden style="display:block">Agent defaults</flow-generation-defaults-view>
<style>[hidden] { display:none !important }</style>
<script>
function openGeminiModels() {
    const count = Number(document.body.dataset.modelClicks || 0);
    document.body.dataset.modelClicks = String(count + 1);
    setTimeout(() => document.querySelector('#gemini-models').hidden=false, 280);
}
</script>
<button onclick="document.body.dataset.submits=String(Number(document.body.dataset.submits || 0) + 1)">Submit</button>
"""
        if self.path.startswith('/dynamic-clicks'):
            body = b'''<!doctype html><meta charset="utf-8"><title>Unmapped effects</title>
<button id="create" onclick="openActions()">Buat</button>
<div id="welcome" role="dialog"><button onclick="dismiss(this)">Lanjutkan</button></div>
<button id="check" onclick="count('checked')">Cek saja</button>
<script>
function count(key) { document.body.dataset[key] = String(1 + Number(document.body.dataset[key] || 0)); }
function dismiss(button) { count('dismissed'); setTimeout(() => button.closest('[role=dialog]').remove(), 160); }
function openActions() {
    count('opened');
    setTimeout(() => {
        const panel = document.createElement('section');
        if (location.search) panel.id = 'changed-menu';
        panel.setAttribute('role', location.search ? 'listbox' : 'menu');
        const choice = document.createElement('button');
        choice.setAttribute('role', location.search ? 'option' : 'menuitem');
        choice.textContent = 'Upload video';
        panel.append(choice);
        document.body.append(panel);
    }, 190);
}
</script>'''
        if self.path == '/account-form':
            body = b"""<!doctype html><form autocomplete="off">
<label>Username<input id="user" autocomplete="off" required></label>
<label>Password<input id="pass" type="password" autocomplete="off" required></label>
<button id="submit" aria-expanded="false">Create account</button></form><output role="status"></output>
<script>
const form = document.querySelector('form'), submit = document.querySelector('button');
let account, pass;
form.onsubmit = e => {
  e.preventDefault();
  const user = form.querySelector('#user'), password = form.querySelector('#pass');
  if (!account) {
    account = user.value; pass = password.value; form.reset();
    submit.textContent = 'Sign in'; document.querySelector('output').textContent = 'Account created';
  } else if (user.value === account && password.value === pass) {
    form.reset(); form.hidden = true; document.querySelector('output').textContent = 'Signed in';
  }
};
</script>"""
        if self.path == '/harness-actions':
            body = b'''<!doctype html><title>Harness actions</title>
<input id="edit" value="awal">
<button id="menu" aria-expanded="false" onclick="openMenu()">Open menu</button>
<output id="click-count">0</output>
<iframe id="fixture-frame" src="/fixture-frame"></iframe>
<iframe id="cross" src="http://localhost:PORT/fixture-frame"></iframe>
<div style="height:2400px">Below</div>
<script>
function openMenu() {
  document.querySelector('#menu').setAttribute('aria-expanded', 'true');
  document.querySelector('#click-count').textContent = Number(document.querySelector('#click-count').textContent)+1;
}
</script>'''.replace(b'PORT', str(self.server.server_port).encode())
        elif self.path == '/redirecting-form':
            body = b'''<!doctype html><form method="post" action="/receive?kind=one">
<button>Submit button</button>
<a href="#" onclick="event.preventDefault();this.closest('form').requestSubmit()">Submit link</a>
<a href="#" onclick="event.preventDefault()">Canceled link</a>
<a href="#" onclick="event.preventDefault();document.getElementById('other').requestSubmit()">Other form</a>
</form><form id="other" method="post" action="/receive?kind=two"></form>'''
        elif self.path == '/semantic-form':
            body = b"""<!doctype html><meta charset=utf-8><title>General browser fixture</title>
<div id="component"></div><script>
const root=document.querySelector('#component').attachShadow({mode:'open'});
root.innerHTML='<div id="expand" style="cursor:pointer" aria-expanded="false">More options</div>';
root.getElementById('expand').addEventListener('click', event=>event.target.setAttribute('aria-expanded','true'));
</script>
<form action="/fixture-frame"><button>Continue with form</button></form>
<span id="tab-caption">Reels</span><input id="draft" aria-label="Draft">
<div id="pick-tab" role="tab" tabindex="0" aria-labelledby="tab-caption" aria-selected="false"
 onclick="this.setAttribute('aria-selected',this.getAttribute('aria-selected')==='false')">R</div>
<input type="file" id="audio"><input type="file" id="video"
 onchange="document.querySelector('output').textContent=this.files[0].name"><output></output>"""
        elif self.path.partition('?')[0] == '/fixture-frame':
            body = b'<!doctype html><title>Frame title</title><label id="inside">Text in the owned iframe</label>'
        if self.path.startswith('/file-actions'):
            body = b'''<!doctype html><title>File input fixture</title>
<input id="direct" type="file" onchange="report(this)">
<button id="chooser" onclick="choose()" style="background:rgb(17,203,101)">Pick a file</button>
<output id="result"></output>
<script>
function choose() {
  document.body.dataset.clicks = String(1 + Number(document.body.dataset.clicks || 0));
  const input = document.createElement('input');
  input.type = 'file';
  input.hidden = true;
  input.onchange = () => report(input);
  document.body.append(input);
  input.click();
}
async function report(input) {
  const file = input.files[0];
  if (location.search === '?reset') input.value = '';
  document.querySelector('#result').textContent = file.name + ':' + await file.text();
}
</script>'''
        if self.path == '/multiline-editor':
            body = b'<main><div contenteditable="true">Initial</div></main>'
        if self.path.startswith('/record/edit'):
            body = b"""<main><a href="/record/view">View record</a><a href="/record/other">Other</a>
<form><textarea>Original value</textarea><div role=button>Help</div>
<div role=button id=save aria-disabled=true>Save record</div></form></main>
<script>
const editor = document.querySelector('textarea'), save = document.getElementById('save');
editor.oninput = () => save.setAttribute('aria-disabled','false');
save.onclick = () => sessionStorage.record = editor.value;
</script>"""
        if self.path.startswith(('/record/view', '/record/other')):
            body = b"""<main><a href="/record/edit">Edit record</a><p></p></main>
<script>document.querySelector('p').textContent=sessionStorage.record;</script>"""
            if self.path == '/record/other':
                body = body.replace(b'href="/record/edit"', b'href="/else/edit"')
        if self.path == '/project/existing?late-popup':
            body += f'<script>setTimeout(() => {{ {FLOW_POPUP} }}, 160)</script>'.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.end_headers()
        self.wfile.write(body)


def click_from_screenshot(script, *, zoom, banner=False):
    script(f"""
from PIL import Image
cdp('Emulation.setPageScaleFactor', pageScaleFactor={zoom})
for _ in range(4):
    frame = capture_screenshot(max_dim=900)
    with Image.open(frame) as screenshot:
        width, height = screenshot.size
        pixels = screenshot.convert('RGB').get_flattened_data()
        colored = [(i % width, i // width) for i, (r, g, b) in enumerate(pixels)
                   if r < 80 and g > 155 and 65 < b < 155 and g - b > 50]
    if colored:
        break
    wait(.2)
assert colored, 'The fixture button was not visible in the screenshot.'
xs, ys = zip(*colored)
viewport = cdp('Page.getLayoutMetrics')['cssVisualViewport']
x = (min(xs) + max(xs)) / 2 * viewport['clientWidth'] / width
y = (min(ys) + max(ys)) / 2 * viewport['clientHeight'] / height
if {banner!r}:
    js("document.getElementById('banner').hidden=false")
click_at_xy(x, y)
""")


def exercise_extended(stage, extension, script, learned, url, replay):
    if extension == 'panel':
        script(f'goto_url({url!r}); wait_for_element("#open-panel", timeout=8)')
        if stage == 'learn':
            click_from_screenshot(script, zoom=1.2)
        else:
            result = learned('click', target='Open options')
            assert result.get('success'), result
        script('assert js("!document.querySelector(\'#options\').hidden")')
        if stage == 'learn':
            result = learned('list_learned_controls', label='Open options')
            assert len(result['controls']) == 1, result
            replay['Open options'] = result['controls'][0]['id']
    else:
        for selector, label, pathname in (
            ('#page-link', 'Open page', '/page-do-not-persist-route'),
            ('#spa-link', 'Open settings', '/spa'),
        ):
            script(f'goto_url({url!r}); wait_for_element({selector!r}, timeout=8)')
            if stage == 'learn':
                script(f"""js("document.querySelector({selector!r}).click()")
for _ in range(30):
    if js("location.pathname") == {pathname!r}:
        break
    wait(.1)
assert js("location.pathname") == {pathname!r}
""")
                script(f'goto_url({url!r}); wait_for_element({selector!r}, timeout=8)')
                result = learned('list_learned_controls', label=label)
                assert len(result['controls']) == 1, result
                assert result['controls'][0]['label'] == label, result
                assert result['controls'][0]['destination'] == pathname, result
                replay[label] = result['controls'][0]['id']
            else:
                result = learned('click', target=label)
                assert result.get('success'), result
                script(f'assert js("location.pathname") == {pathname!r}')
        script(f'goto_url({url!r}); wait_for_element("#cancel-link", timeout=8)')
        result = learned('list_learned_controls', label='Destination page')
        assert not result['controls'], result
        assert any(x['id'] == replay['Open page'] and x['destination'] == '/page-do-not-persist-route'
                   for x in result['suggestions']), result
        script('js("document.querySelector(\'#cancel-link\').click()")')
        destination = url.rsplit('/', 1)[0] + '/canceled'
        script(f'goto_url({destination!r}); wait_for_element("body", timeout=8)')
        script(f'goto_url({url!r}); wait_for_element("#cancel-link", timeout=8)')
        assert not learned('list_learned_controls', label='Canceled link')['controls']
        if stage == 'reuse':
            script('js("document.querySelector(\'#page-link\').href = \'/wrong-destination\'")')
            result = learned('list_learned_controls', label='Destination page')
            assert all(x['id'] != replay['Open page'] for x in result.get('suggestions', [])), result
            result = learned('click', target='Open page')
            assert result['status'] == 'needs_inspection' and not result['dispatched'], result
            script('assert js("location.pathname") == "/new-controls"')
    print('NATIVE_EXTENDED_CONTROLS_PASS', extension, stage, flush=True)


def exercise_automatic_click(stage, script, learned, url, catalog):
    from site_learning import page_key

    origin = url.split('/settings', 1)[0]
    _, page = page_key([origin, '/settings'])
    if stage == 'refresh':
        Fixture.version = 2
    script(f'goto_url({url!r}); wait_for_element("button", timeout=8)')
    payload = {'target': 'Show details'}
    result = learned('click', **payload)
    expected = 'dom' if stage == 'refresh' else 'catalog'
    assert result.get('success') and result.get('dispatched') and result.get('source') == expected, result
    assert result.get('repaired', False) == (stage == 'refresh'), result
    script(f'assert js("document.body.dataset.clicked")=={("details-" + str(Fixture.version))!r}')
    control, = catalog.list(origin, page, 'Show details')
    assert control['element_id'] == 'details-' + str(Fixture.version), control
    if stage == 'reuse-after-refresh':
        missing = learned('click', target='Missing button')
        assert missing.get('source') == 'screenshot' and not missing.get('dispatched'), missing
        assert Path(missing['screenshot_path']).is_file(), missing
        mapped = origin + '/mapped-controls'
        script(f'goto_url({mapped!r}); wait_for_element("button", timeout=8)')
        for target, panel in (('Tools', '#tools'), ('Settings', 'flow-prompt-box-settings')):
            picked = learned('click', target=target)
            assert picked.get('success') and picked.get('dispatched') and picked.get('source') == 'catalog', picked
            script(f'assert js("!document.querySelector({panel!r}).hidden")')
            print('NATIVE_PACKAGE_ACTION_PASS', target, flush=True)
        for target, panel in (
            ('Model picker', '#gemini-models'), ('Classic model picker', '#flow-models'),
            ('Agent settings', 'flow-unified-settings-view'),
            ('Image defaults', 'flow-generation-defaults-view'),
            ('Video defaults', 'flow-generation-defaults-view'),
        ):
            picked = learned('click', target=target)
            assert picked.get('success') and picked.get('source') == 'catalog', picked
            script(f'assert js("!document.querySelector({panel!r}).hidden")')
            if target == 'Image defaults':
                close_defaults = "document.querySelector('flow-generation-defaults-view').hidden=true"
                script(f"js({close_defaults!r})")
            print('NATIVE_PACKAGE_ACTION_PASS', target, flush=True)
        repeat = learned('click', target='Model picker')
        assert not repeat.get('dispatched'), repeat
        script('assert js("document.body.dataset.modelClicks") == "1"')
        script(f'goto_url({mapped!r}); wait_for_element("button", timeout=8)')
        for target in ('Model picker', 'Settings'):
            reused = learned('click', target=target)
            assert reused.get('source') == 'catalog' and reused.get('success'), reused
        acted = learned('click', target='Submit')
        assert acted['dispatched'] and acted['status'] == 'clicked', acted
        script('assert js("document.body.dataset.submits") == "1"')
        print('NATIVE_NO_BLIND_REPEAT_PASS', flush=True)
    print('NATIVE_AUTOMATIC_CLICK_PASS', stage, expected, flush=True)


def exercise_flow_project_title(script, learned, origin, provider):
    assert learned('navigate', url=origin + '/')['success']
    script('assert wait_for_element("flow-project-card", timeout=8)')
    owned, = provider.sessions.values()
    loading = """(() => {
      const veil = document.createElement('flow-loading-page');
      veil.style.cssText = 'position:fixed;inset:0;z-index:10';
      document.body.append(veil);
      setTimeout(() => veil.remove(), 950);
    })()"""
    script(f'js({loading!r})')
    result = learned('click', target='Existing project')
    assert result.get('success') and result.get('source') == 'catalog' and result.get('dispatched'), result
    script('assert js("location.pathname") == "/project/existing"')
    settings = learned('click', target='Settings')
    assert settings.get('success') and settings.get('source') == 'catalog', settings
    script('assert js("!document.querySelector(\'flow-prompt-box-settings\').hidden")')
    assert learned('navigate', url=origin + '/')['success']
    for title in ('Other project', 'Invalid project'):
        rejected = learned('click', target=title)
        assert not rejected.get('success') and not rejected.get('dispatched'), rejected
        script('assert js(\'location.pathname === "/" && !document.body.dataset.edited\')')
    pending = learned('click', target='Canceled project')
    assert pending.get('dispatched') and not pending.get('success') and not pending.get('screenshot_id'), pending
    script('assert js("document.body.dataset.canceled") == "1"')
    assert list(provider.sessions.values()) == [owned]
    print('NATIVE_FLOW_PROJECT_TITLE_PASS', flush=True)


FLOW_POPUP = """document.body.insertAdjacentHTML('beforeend', `
      <mat-dialog-container role="dialog"><h2>Yang baru</h2>
        <a href="/changelogs/example">Lihat semua log perubahan</a>
        <button onclick="document.body.dataset.dismissed='flow';this.closest('mat-dialog-container').remove()">Mulai</button>
      </mat-dialog-container>`)"""


def exercise_site_popups(script, learned, origin):
    assert learned('navigate', url=origin + '/project/existing?late-popup')['success']
    script('assert js("document.body.dataset.dismissed") == "flow", "navigation left the changelog popup open"')
    assert learned('navigate', url=origin + '/project/existing')['success']
    script('assert wait_for_element(".settings-trigger-button", timeout=8)')
    script(f'js({FLOW_POPUP!r})')
    script('js("document.querySelector(\'mat-dialog-container\').append(document.querySelector(\'mat-dialog-container button\').cloneNode(true))")')
    blocked = learned('click', target='Settings')
    assert blocked['status'] == 'needs_inspection' and blocked['source'] == 'popup' and not blocked['dispatched'], blocked
    script('assert js("!document.body.dataset.dismissed && document.querySelector(\'flow-prompt-box-settings\').hidden")')
    script('js("document.querySelector(\'mat-dialog-container button:last-child\').remove()")')
    assert learned('click', target='Settings')['success']
    script('assert js("document.body.dataset.dismissed") == "flow"')
    script('assert js("!document.querySelector(\'flow-prompt-box-settings\').hidden")')

    eleven = """document.body.insertAdjacentHTML('beforeend', `
      <section><h2>Introducing Eleven v4</h2>
        <button onclick="document.body.dataset.order='intro';this.parentElement.remove()">Got it</button></section>
      <aside><button>Try Studio</button>
        <button aria-label="Close popup" onclick="document.body.dataset.order+=',studio';this.parentElement.remove()">×</button></aside>
      <div id="first-promo">Black Friday <a href="/offer">Get the offer</a>
        <button aria-label="Dismiss" onclick="document.body.dataset.order+=',black-friday';document.querySelector('#next-promo').hidden=false;this.parentElement.remove()">×</button></div>
      <div id="next-promo" hidden>Eleven v4 is here <a href="/intro">Try it out</a>
        <button aria-label="Dismiss" onclick="document.body.dataset.order+=',v4';this.parentElement.remove()">×</button></div>`)"""
    assert learned('navigate', url=origin + '/app/speech-synthesis/text-to-speech')['success']
    script('assert wait_for_element(".settings-trigger-button", timeout=8)')
    script(f'js({eleven!r})')
    opened = learned('click', target='Settings')
    assert opened['success'], opened
    script('assert js("document.body.dataset.order") == "intro,studio,black-friday,v4"')
    script('assert js("!document.querySelector(\'flow-prompt-box-settings\').hidden")')
    registered = {item['label'] for item in learned('list_learned_controls')['controls']}
    assert 'Got it' in registered and 'Dismiss' in registered, registered
    print('NATIVE_SITE_POPUP_ORDER_PASS', flush=True)


def exercise_dynamic_clicks(script, learned, origin, call):
    url = origin + '/dynamic-clicks'
    assert learned('navigate', url=url)['success']
    script('assert wait_for_element("#welcome button", timeout=8)')
    def metadata(action, **args):
        return call(site_control=json.dumps({'action': action, **args}))
    assert origin in {row['id'] for row in metadata('list')['apps']}
    assert metadata('describe', app=origin)['app']['named_clicks'] == []
    dismissed = learned('click', target='Lanjutkan')
    assert dismissed.get('success') and dismissed.get('source') == 'dom', dismissed
    opened = learned('click', target='Buat')
    assert opened.get('success') and opened.get('source') == 'dom', opened
    script('assert js("document.body.dataset.dismissed") == "1"')
    script('assert js("document.body.dataset.opened") == "1"')

    assert learned('navigate', url=url)['success']
    script('assert wait_for_element("#welcome button", timeout=8)')
    for target, previous in [('Lanjutkan', dismissed), ('Buat', opened)]:
        result = learned('click', target=target)
        assert result.get('success') and result.get('source') == 'catalog', result
        assert result['control'] == previous['control'], result
    untouched = learned('click', target='Cek saja')
    assert untouched.get('status') == 'clicked' and untouched.get('dispatched'), untouched
    assert learned('list_learned_controls', label='Cek saja')['controls']
    script('assert js("document.body.dataset.checked") == "1"')

    assert learned('navigate', url=url + '?changed')['success']
    script('assert wait_for_element("#create", timeout=8)')
    repaired = learned('click', target='Buat')
    assert repaired.get('success') and repaired.get('repaired'), repaired
    assert repaired['control'] == opened['control'], repaired
    script('assert js("document.body.dataset.opened") == "1"')

    assert learned('navigate', url=url + '-visual')['success']
    script('assert wait_for_element("#create", timeout=8)')
    script("""x,y=js("(() => {const r=document.querySelector('#create').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()")
click_at_xy(x, y)""")
    assert learned('list_learned_controls', label='Buat')['controls']
    script('assert js("document.body.dataset.opened") == "1"')
    names = metadata('describe', app=origin)['app']['named_clicks']
    assert {'Buat', 'Lanjutkan', 'Cek saja'} <= set(names), names
    reused = learned('click', target='Cek saja')
    assert reused['source'] == 'catalog' and reused['dispatched'], reused
    script('assert js("document.body.dataset.checked") == "1"')
    print('NATIVE_DYNAMIC_MENU_AND_DISMISS_PASS', flush=True)


def exercise_upload(script, learned, origin, home):
    from PIL import Image
    url = origin + '/file-actions'
    sample = home / 'sample.txt'
    sample.write_text('fixture file')
    assert learned('navigate', url=url)['success']
    script('assert wait_for_element("#direct", timeout=8)')
    result = learned('upload', path=str(sample))
    assert result.get('success') and result.get('status') == 'file_selected', result
    script('assert js("document.querySelector(\'#result\').textContent") == "sample.txt:fixture file"')

    assert learned('navigate', url=url)['success']
    script('assert wait_for_element("#chooser", timeout=8)')
    result = learned('upload', path=str(sample), target='Pick a file')
    assert result.get('success') and result.get('status') == 'file_selected', result
    script('assert js("document.body.dataset.clicks") == "1"')
    script('assert js("document.querySelector(\'#result\').textContent") == "sample.txt:fixture file"')
    ambiguous = learned('upload', path=str(sample))
    assert ambiguous['status'] == 'choose_file_target' and not ambiguous['dispatched'], ambiguous

    assert learned('navigate', url=url)['success']
    script('assert wait_for_element("#chooser", timeout=8)')
    upload = learned('upload', path=str(sample), target='Select the asset')
    if upload.get('_multimodal'):
        upload = json.loads(upload['text_summary'])
    assert upload.get('source') == 'screenshot' and not upload.get('dispatched'), upload
    with Image.open(upload['screenshot_path']) as screenshot:
        width, height = screenshot.size
        points = [(i % width, i // width) for i, (r, g, b) in enumerate(screenshot.convert('RGB').get_flattened_data())
                  if r < 80 and g > 155 and 65 < b < 155 and g - b > 50]
    xs, ys = zip(*points)
    point = [(min(xs) + max(xs)) / (2 * width), (min(ys) + max(ys)) / (2 * height)]
    args = dict(target='Select the asset', screenshot_id=upload['screenshot_id'], point=point)
    result = learned('click', **args)
    assert result.get('success') and result.get('status') == 'file_selected', result
    assert not learned('click', **args).get('dispatched')
    script('assert js("document.body.dataset.clicks") == "1"')

    assert learned('navigate', url=url)['success']
    again = learned('upload', path=str(sample), target='Select the asset')
    assert again.get('source') == 'catalog' and again.get('status') == 'file_selected', again
    script('assert js("document.body.dataset.clicks") == "1"')

    for params in ({}, {'target': 'Pick a file'}):
        assert learned('navigate', url=url + '?reset')['success']
        script('assert wait_for_element("#direct", timeout=8)')
        result = learned('upload', path=str(sample), **params)
        script('''assert wait_for_element("output:not(:empty)", timeout=8)
assert js("document.querySelector('output').textContent") == "sample.txt:fixture file"
assert js("Array.from(document.querySelectorAll('input')).every(input => input.files.length === 0)")''')
        if params:
            script('assert js("document.body.dataset.clicks") == "1"')
        assert result.get('success') and result.get('status') == 'file_selected', result
    print('NATIVE_GENERIC_FILE_CHOOSER_PASS', flush=True)


def exercise_harness_actions(script, learned, origin, home):
    def action(name, **params):
        result = learned(name, **params)
        assert result.get('success'), result
        return json.loads(result.get('output') or '{}')

    url = origin + '/harness-actions'
    assert learned('navigate', url=url)['success']
    assert action('wait', mode='element', selector='#edit', visible=True)['ready']
    assert action('page_info')['url'] == url
    assert action('inspect', selector='#edit')['elements'][0]['attributes']['id'] == 'edit'
    assert action('read', frame='#fixture-frame', selector='#inside')['text'] == 'Text in the owned iframe'
    assert action('read', frame='#cross', selector='#inside')['text'] == 'Text in the owned iframe'
    assert isinstance(action('events')['events'], list)

    assert learned('type', selector='#edit', text='A')['success']
    assert learned('press_key', key='End')['success']
    assert learned('press_key', key='b')['success']
    script('assert js("document.querySelector(\'#edit\').value") == "Ab"')
    script('js("document.querySelector(\'#menu\').focus()")')
    key_click = learned('press_key', key='Enter')
    assert key_click.get('success') and key_click.get('source') == 'dom', key_click
    script('assert js("document.querySelector(\'#click-count\').textContent") == "1"')
    assert learned('list_learned_controls', label='Open menu')['controls']

    assert learned('scroll', dy=420)['success']
    script('wait(.3); assert js("window.scrollY") > 0')
    output = home / 'full-page.png'
    shot = learned('screenshot', full=True, max_dim=900, path=str(output))
    if shot.get('_multimodal'):
        shot = json.loads(shot['text_summary'])
    assert shot.get('success') and output.is_file(), shot

    first = action('tabs', mode='current')['target_id']
    second = action('tabs', mode='open', url=origin + '/fixture-frame')['target_id']
    assert second != first
    tabs = action('tabs', mode='list')['tabs']
    assert {tab['target_id'] for tab in tabs} == {first, second}
    script(f'''a=cdp("Browser.getWindowForTarget", targetId={first!r})['windowId']
b=cdp("Browser.getWindowForTarget", targetId={second!r})['windowId']
assert a == b''')
    action('tabs', mode='switch', target_id=first)
    action('tabs', mode='close', target_id=second)
    assert len(action('tabs', mode='list')['tabs']) == 1
    print('NATIVE_HARNESS_ACTIONS_PASS', flush=True)


def exercise_basic_actions(mode, script, learned, origin, provider):
    url = origin + '/basic-actions'
    next_url = origin + '/basic-next'
    first = 'Note: "halo"'
    appended = " / صباح الخير"

    def navigate(address):
        if mode == 'structured':
            result = learned('navigate', url=address)
            assert result.get('success'), result
        else:
            script(f"navigation = goto_url({address!r}); assert not navigation.get('errorText')")

    def type_note(text, clear_first=True):
        if mode == 'structured':
            result = learned('type', selector='#note', text=text, clear_first=clear_first)
            assert result.get('success'), result
        else:
            script(f"fill_input('#note', {text!r}, clear_first={clear_first!r})")

    navigate(url)
    script('assert wait_for_element("#note", timeout=8); assert js("document.title").endswith("Basic browser actions")')
    owned, = provider.sessions.values()

    def read_page(**params):
        result = learned('read', **params)
        assert result.get('success'), result
        return json.loads(result['output'])

    full = json.loads(script('import json; print(json.dumps(js("document.body.innerText").strip()))')['output'])
    assert 'Halo dari Chrome.' in full and 'Hidden fixture text' not in full
    if mode == 'structured':
        result = read_page()
        assert result['title'].endswith('Basic browser actions') and result['text'] == full, result
        assert result['found'] and not result['truncated'], result

    details_expression = "Array.from(document.querySelectorAll('.detail:not([hidden])'), e => e.innerText)"
    details = json.loads(script(f'import json; print(json.dumps(js({details_expression!r})))')['output'])
    assert details == ['Halo dari Chrome.', 'مرحبا']
    if mode == 'structured':
        scoped = read_page(selector='.detail')
        assert scoped['text'] == '\n'.join(details) and scoped['found'], scoped
        hidden = read_page(selector='p[hidden]')
        assert hidden['text'] == '' and not hidden['found'], hidden
        script("""js("document.querySelector('#summary').textContent = 'abc'.repeat(1700)")""")
        long_page = read_page(selector='#summary')
        assert len(long_page['text']) == 4000 and long_page['truncated'], long_page['truncated']

    value = "document.getElementById('note').value"
    type_note(first)
    script(f'assert js({value!r}) == {first!r}')
    type_note(appended, clear_first=False)
    script('assert js("document.body.dataset.changed") == "yes"')
    script(f'assert js({value!r}) == {(first + appended)!r}')
    if mode == 'structured':
        result = learned('type', selector='.ambiguous', text='wrong field')
        assert not result.get('success'), result
        values = "Array.from(document.querySelectorAll('.ambiguous'), e => e.value)"
        script(f'assert js({values!r}) == ["first", "second"]')
    navigate(next_url)
    script('assert wait_for_element("#next", timeout=8); assert js("document.title").endswith("Next browser page")')
    assert list(provider.sessions.values()) == [owned]
    print('NATIVE_BASIC_ACTIONS_PASS', mode, flush=True)


def exercise_visual_continuation(script, learned, url, provider):
    target = 'Open the details panel'
    script(f'goto_url({url!r}); assert wait_for_element("button", timeout=8)')
    script("cdp('Emulation.setPageScaleFactor', pageScaleFactor=1.25)")
    owned, = provider.sessions.values()

    def frame():
        result = learned('click', target=target)
        if result.get('_multimodal'):
            result = json.loads(result['text_summary'])
        assert result.get('source') == 'screenshot' and not result.get('dispatched'), result
        assert result.get('screenshot_id'), result
        from PIL import Image
        with Image.open(result['screenshot_path']) as shot:
            width, height = shot.size
            pixels = shot.convert('RGB').get_flattened_data()
            green = [(idx % width, idx // width) for idx, (r, g, b) in enumerate(pixels)
                     if r < 80 and g > 155 and 65 < b < 155 and g - b > 50]
        assert green
        xs, ys = zip(*green)
        return dict(target=target, screenshot_id=result['screenshot_id'],
                    point=[(min(xs) + max(xs)) / (2 * width), (min(ys) + max(ys)) / (2 * height)])

    intent = frame()
    script("""js("document.getElementById('banner').hidden=false")""")
    stale = learned('click', **intent)
    assert not stale.get('dispatched') and stale.get('reason') == 'stale_screenshot', stale
    script('assert not js("document.body.dataset.clicked")')
    assert not learned('list_learned_controls')['controls']
    script("""js("document.getElementById('banner').hidden=true")""")

    fresh = frame()
    incorrect = learned('click', **{**fresh, 'target': 'A different action'})
    assert not incorrect.get('dispatched'), incorrect
    result = learned('click', **fresh)
    assert result.get('source') == 'screenshot' and result.get('dispatched'), result
    script('assert js("document.body.dataset.clicked") == "details-1"')
    row, = learned('list_learned_controls', label='Show details')['controls']
    duplicate = learned('click', **fresh)
    assert not duplicate.get('dispatched'), duplicate
    script(f'goto_url({url!r}); assert wait_for_element("button", timeout=8)')
    replayed = learned('click', target=target)
    assert replayed.get('success') and replayed.get('source') == 'catalog' and replayed.get('control') == row['id'], replayed
    assert list(provider.sessions.values()) == [owned]
    print('NATIVE_VISUAL_CONTINUATION_PASS', flush=True)


def exercise_inline_editor(learned, script, server, origin, visual):
    server.allow_result = threading.Event()
    server.rendered = threading.Event()
    target = 'Apply update'
    url = origin + ('/inline-editor/visual' if visual else '/inline-editor/dom')

    def activate(route, query, expected_source):
        server.allow_result.clear()
        server.rendered.clear()
        assert learned('navigate', url=route + query)['success']
        result = learned('click', target=target)
        if result.get('_multimodal'):
            result = json.loads(result['text_summary'])
        assert result.get('source') == expected_source, result
        if expected_source == 'screenshot':
            assert result.get('screenshot_id') and not result['dispatched']
            point = script("""print(js("(() => {const r=document.querySelector('.commit').getBoundingClientRect();return [(r.x+r.width/4)/innerWidth,(r.y+r.height/2)/innerHeight]})()"))""")
            result = learned('click', target=target, screenshot_id=result['screenshot_id'],
                             point=json.loads(point['output']))
        assert result.get('dispatched'), result
        server.allow_result.set()
        assert server.rendered.wait(5)
        assert 'Fixture response' in learned('read')['output']
        script("""assert js("document.body.dataset.clicks") == '1'""")
        return learned('list_learned_controls', label=target)['controls']

    rows = activate(url, '?covered' if visual else '', 'screenshot' if visual else 'dom')
    assert len(rows) == 1, ('verified editor close missing from catalog', rows)
    assert activate(url, '', 'catalog') == rows
    if not visual:
        for case in ('keep', 'remove-only', 'replace'):
            assert activate(url + '/' + case, '?' + case, 'catalog'), case


def exercise_item_click(learned, script, origin):
    url = origin + '/media-items'
    target = 'Play item'
    learned('navigate', url=url + '?first')
    offered = learned('click', target=target)
    if offered.get('_multimodal'):
        offered = json.loads(offered['text_summary'])
    assert offered.get('source') == 'screenshot' and not offered['dispatched'], offered
    point = script("""print(js('(() => {const r=document.querySelector("article").getBoundingClientRect();return [(r.x+r.width/2)/innerWidth,(r.y+r.height/2)/innerHeight]})()'))""")
    clicked = learned('click', target=target, screenshot_id=offered['screenshot_id'],
                      point=json.loads(point['output']))
    assert clicked['dispatched'], clicked
    script("""assert js("document.querySelector('main').innerText") == 'Opened First title'""")
    learned('navigate', url=url + '-other')
    replayed = learned('click', target=target)
    assert replayed['success'] and replayed['source'] == 'catalog', replayed
    script("""assert js("document.querySelector('main').innerText") == 'Opened Another title'""")
    learned('navigate', url=url + '-other?two')
    ambiguous = learned('click', target=target)
    if ambiguous.get('_multimodal'):
        ambiguous = json.loads(ambiguous['text_summary'])
    assert not ambiguous['dispatched'], ambiguous
    script("""assert js("location.pathname") == '/media-items-other'""")


def exercise_composer_reset(learned, script, server, origin, catalog):
    server.allow_result = threading.Event()
    server.rendered = threading.Event()
    for route, source, expected in (('/composer-result?partial', 'dom', False),
                                    ('/composer-result', 'catalog', True), ('/composer-result-next', 'catalog', True),
                                    ('/composer-result-remount?remount', 'catalog', True)):
        server.allow_result.clear()
        server.rendered.clear()
        assert learned('navigate', url=origin + route)['success']
        result = learned('click', target='Send draft')
        assert result['dispatched'] and result['source'] == source, result
        server.allow_result.set()
        assert server.rendered.wait(5)
        learned('read')
        from site_learning import page_key
        rows = catalog.list(origin, page_key([origin, route.partition('?')[0]])[1], 'Send draft')
        assert len(rows) == 1, (route, rows)
        assert (rows[0]['state'] == 'control-feedback') == expected, (route, rows)
    assert b'Draft' not in catalog.path.read_bytes()


def exercise_late_click(learned, script, server, origin, catalog):
    server.allow_result = threading.Event()
    server.rendered = threading.Event()
    target = 'Transfer item'

    def click_and_read(site, route, outcome, source='dom'):
        server.allow_result.clear()
        server.rendered.clear()
        assert learned('navigate', url=site + route + '?' + outcome)['success']
        clicked = learned('click', target=target)
        assert clicked.get('dispatched') and clicked.get('source') == source, clicked
        if outcome == 'other-input':
            script("""js("document.querySelector('#next').click()")""")
        server.allow_result.set()
        assert server.rendered.wait(5), 'The site did not render its response'
        read = learned('read')
        assert 'fixture-' in read['output'], read
        from site_learning import page_key
        found = catalog.list(site, page_key([site, route])[1], target)
        script("""assert js("document.body.dataset.clicks") == '1'""")
        return found

    for site, outcome in ((origin, 'accepted'), (origin.replace('127.0.0.1', 'localhost'), 'toggle')):
        first = click_and_read(site, '/late-result', outcome)
        assert len(first) == 1, (outcome, first)
        assert target in catalog.labels(site)
        assert first == click_and_read(site, '/late-result', outcome, 'catalog')

    for outcome in ('error', 'invalid', 'preexisting', 'other-input', 'rerender'):
        rows = click_and_read(origin, '/late-result-' + outcome, outcome, 'catalog')
        assert len(rows) == 1 and rows[0]['state'] == 'clicked', (outcome, rows)

    repaired = click_and_read(origin, '/late-result', 'revised')
    assert len(repaired) == 1, repaired
    assert repaired == click_and_read(origin, '/late-result', 'revised', 'catalog')
    assert b'fixture-accepted' not in catalog.path.read_bytes()


def exercise(*, visual=False, extension=None, automatic=False, basic=None, visual_continuation=False):
    Fixture.version = 1
    source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
    before = window_keys()
    with ThreadingHTTPServer(('127.0.0.1', 0), Fixture) as server, tempfile.TemporaryDirectory() as temp:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        origin = f'http://127.0.0.1:{server.server_port}'
        url = origin + ('/new-controls' if extension else '/settings?private=must-not-be-persisted')
        home = Path(temp).resolve()
        if automatic or basic in ('flow-project-title', 'site-popups'):
            source = shutil.copytree(source, home / 'plugin', ignore=shutil.ignore_patterns('.git', '__pycache__'))
            controls_path = source / 'catalogs' / 'original-chrome-buttons.json'
            seeds = json.loads(controls_path.read_text())
            seeds['sites'] = {origin: [spec for buttons in seeds['sites'].values() for spec in buttons]}
            seeds['sites'][origin].append({'target': 'Show details', 'selector': '#details-1'})
            controls_path.write_text(json.dumps(seeds))
        (home / 'config.yaml').write_text('''browser:
  cloud_provider: original-chrome-default
  auto_local_for_private_urls: false
  allow_private_urls: true
  inactivity_timeout: 600
plugins:
  enabled: [original-chrome-default]
  entries:
    original-chrome-default:
      granted_capabilities: [tools.override]
''')
        provider = None
        try:
            with set_hermes_home_override(home):
                manager = get_plugin_manager()
                manager._load_plugin(parse_manifest_file(source / 'plugin.yaml', source, 'user', ''))
                provider = get_provider('original-chrome-default')
                control = None
                replay = {}
                stages = ('basic',) if basic or visual_continuation else (
                    ('learn', 'reuse') if extension else ('learn', 'reuse', 'refresh', 'reuse-after-refresh')
                )
                for stage in stages:
                    owner = uuid.uuid4().hex
                    turn = uuid.uuid4().hex
                    tokens = set_session_vars(platform='cli', session_key=owner, session_id=owner)

                    def call(**args):
                        result = handle_function_call(
                            'browser_exec', {'session': 'settings', **args}, task_id=owner,
                            session_id=owner, turn_id=turn, tool_call_id=uuid.uuid4().hex,
                        )
                        return json.loads(result) if isinstance(result, str) else result

                    def script(code):
                        # The fixture arranges and inspects the page with the original native handler.
                        result = native_fixture_call(provider, owner, owner, turn,
                                                     {'session': 'settings', 'code': code})
                        result = json.loads(result) if isinstance(result, str) else result
                        assert result.get('success'), result
                        return result

                    def learned(action, **params):
                        return call(site_control=json.dumps({'action': action, 'params': params}))

                    try:
                        if visual_continuation:
                            exercise_visual_continuation(script, learned, url, provider)
                            continue
                        if basic:
                            if basic == 'account-form':
                                secret = uuid.uuid4().hex
                                assert learned('navigate', url=origin + '/account-form')['success']
                                for target, expected in [('Create account', 'Account created'), ('Sign in', 'Signed in')]:
                                    assert learned('type', selector='#user', text='fixture-user')['success']
                                    assert learned('type', selector='#pass', text=secret)['success']
                                    clicked = learned('click', target=target)
                                    assert clicked.get('dispatched'), clicked
                                    result = learned('read', selector='output')
                                    assert expected in result['output'], result
                                catalog = provider.learning_catalog()
                                assert secret.encode() not in catalog.path.read_bytes()
                                print('NATIVE_FORM_SIGNUP_LOGIN_PASS', flush=True)
                                continue
                            if basic == 'resident-layer':
                                assert learned('navigate', url=origin + '/resident-layer')['success']
                                for source_route in ('dom', 'catalog'):
                                    opened = learned('click', target='Open editor')
                                    assert opened.get('success') and opened.get('source') == source_route, opened
                                    already_open = learned('click', target='Open editor')
                                    assert already_open.get('dispatched') is False, already_open
                                    closed = learned('click', target='Close editor')
                                    assert closed.get('dispatched'), closed
                                    if source_route == 'catalog':
                                        assert closed.get('success') and closed.get('source') == source_route, closed
                                script("""assert js("document.body.dataset.opens") == '2'""")
                                continue
                            if basic in ('inline-editor', 'inline-editor-visual'):
                                exercise_inline_editor(learned, script, server, origin, basic.endswith('-visual'))
                                continue
                            if basic == 'media-items':
                                exercise_item_click(learned, script, origin)
                                continue
                            if basic == 'composer-reset':
                                exercise_composer_reset(learned, script, server, origin, provider.learning_catalog())
                                continue
                            if basic == 'multiline-editor':
                                learned('navigate', url=origin + '/multiline-editor')
                                field = '[contenteditable]'
                                result = learned('type', selector=field, text='One\n\nThree')
                                assert result['success'], result
                                script("""js("const e=document.querySelector('[contenteditable]'); const s=getSelection();s.setBaseAndExtent(e.firstChild,1,e.firstChild,2)")""")
                                result = learned('type', selector=field, text='A\nB', clear_first=False)
                                assert result['success'], result
                                actual = script("""print(repr(js("(() => {const selection=getSelection();selection.selectAllChildren(document.querySelector('[contenteditable]'));return selection.toString()})()")))""")
                                assert actual['output'].strip() == repr('OA\nBe\n\nThree'), actual
                                continue
                            if basic == 'row-buttons':
                                learned('navigate', url=origin + '/row-buttons/one')
                                target = 'Options First item'
                                offer = learned('click', target=target)
                                if offer.get('_multimodal'):
                                    offer = json.loads(offer['text_summary'])
                                point = script('''print(js("(() => {const r=document.querySelector('button').getBoundingClientRect();return [(r.x+r.width/2)/innerWidth,(r.y+r.height/2)/innerHeight]})()"))''')
                                clicked = learned('click', target=target, screenshot_id=offer['screenshot_id'],
                                                  point=json.loads(point['output']))
                                assert clicked['dispatched'], clicked
                                learned('navigate', url=origin + '/row-buttons/two')
                                result = learned('click', target='Options Next item')
                                assert result['source'] == 'catalog' and result['dispatched'], result
                                script('''assert js("document.querySelector('[data-clicked]').parentNode.textContent.trim()") == 'Next item' ''')
                                learned('navigate', url=origin + '/row-buttons/two?duplicate')
                                ambiguous = learned('click', target='Options Next item')
                                if ambiguous.get('_multimodal'):
                                    ambiguous = json.loads(ambiguous['text_summary'])
                                assert not ambiguous['dispatched'], ambiguous
                                script('''assert not js("document.querySelector('[data-clicked]') !== null")''')
                                continue
                            if basic == 'readback':
                                from site_learning import page_key
                                for path, text, verified in [('other', 'Different record', False),
                                                             ('view', 'Original value', False),
                                                             ('view', 'Rejected edit', False),
                                                             ('view', 'Changed record', True),
                                                             ('view', 'Another change', True)]:
                                    learned('navigate', url=origin + '/record/edit')
                                    learned('type', selector='textarea', text=text)
                                    if text == 'Rejected edit':
                                        script('''js("document.getElementById('save').onclick=null")''')
                                    result = learned('click', target='Save record')
                                    assert result['dispatched'], result
                                    assert result['source'] == ('dom' if text == 'Different record' else 'catalog'), result
                                    learned('navigate', url=origin + '/record/' + path)
                                    read = learned('read')
                                    if text == 'Rejected edit':
                                        assert text not in read['output'], read
                                    else:
                                        assert text in read['output'], read
                                    labels = provider.learning_catalog().labels(origin)
                                    assert 'Save record' in labels, (text, labels)
                                    rows = provider.learning_catalog().list(origin, page_key([origin, '/record/edit'])[1], 'Save record')
                                    assert (rows[0]['value'] == 'saved-field') == verified, (text, rows)
                                with provider.learning_catalog().open() as db:
                                    dump = '\n'.join(db.iterdump())
                                    assert 'Changed record' not in dump and '/record/edit' not in dump
                                continue
                            if basic == 'late-result':
                                exercise_late_click(learned, script, server, origin, provider.learning_catalog())
                                continue
                            if basic == 'external-link':
                                for source_route in ('dom', 'catalog'):
                                    learned('navigate', url=origin + '/external-link')
                                    clicked = learned('click', target='Leave site')
                                    assert clicked.get('success') and clicked.get('source') == source_route, clicked
                                    assert '/external-final' in learned('page_info')['output']
                                learned('navigate', url=origin + '/external-link')
                                canceled = learned('click', target='Canceled external link')
                                assert not canceled.get('success') and canceled.get('dispatched'), canceled
                                assert '/external-link' in learned('page_info')['output']
                                continue
                            if basic == 'shadow-control':
                                for source_route in ('dom', 'catalog'):
                                    learned('navigate', url=origin + '/semantic-form')
                                    clicked = learned('click', target='More options')
                                    assert clicked.get('success') and clicked.get('source') == source_route, clicked.get('status')
                                    assert clicked.get('control')
                                continue
                            if basic == 'redirecting-form':
                                server.form_submissions = []
                                for target in ('Submit link', 'Submit button'):
                                    for route in ('dom', 'catalog'):
                                        learned('navigate', url=origin + '/redirecting-form')
                                        submission_count = len(server.form_submissions)
                                        clicked = learned('click', target=target)
                                        assert server.form_submissions[submission_count:] == ['/receive?kind=one']
                                        assert clicked.get('success') and clicked['source'] == route, clicked
                                        assert 'Text in the owned iframe' in learned('read')['output']
                                for target, sent in [('Canceled link', []), ('Other form', ['/receive?kind=two'])]:
                                    learned('navigate', url=origin + '/redirecting-form')
                                    submission_count = len(server.form_submissions)
                                    clicked = learned('click', target=target)
                                    assert not clicked.get('success') and clicked.get('dispatched'), clicked
                                    assert server.form_submissions[submission_count:] == sent
                                continue
                            if basic == 'form-submit':
                                for source_route in ('dom', 'catalog'):
                                    learned('navigate', url=origin + '/semantic-form')
                                    clicked = learned('click', target='Continue with form')
                                    assert clicked.get('success') and clicked.get('control') and clicked['source'] == source_route, clicked
                                    assert 'Text in the owned iframe' in learned('read')['output']
                                continue
                            if basic == 'accessible-target':
                                learned('navigate', url=origin + '/semantic-form')
                                first = learned('click', target='Reels')
                                assert first.get('source') == 'dom' and first.get('control'), first.get('status')
                                script("""assert js("document.querySelector('[role=tab]').getAttribute('aria-selected')") == 'true'""")
                                learned('navigate', url=origin + '/semantic-form')
                                second = learned('click', target='Reels')
                                assert second.get('source') == 'catalog' and second.get('success'), second
                                continue
                            if basic == 'native-entry':
                                result = call(code=f"goto_url({(origin + '/semantic-form')!r}); wait_for_load(); print(page_info()['title'])")
                                assert result.get('success') and 'General browser fixture' in result['output'], result
                                result = call(code="""import json
frame = cdp('Page.getFrameTree')['frameTree']['frame']
targets = []
for name in ('button', 'input'):
    targets.append(js(f'document.querySelectorAll({json.dumps(name)}).length'))
print(json.dumps([frame['url'], targets]))
""")
                                assert result.get('success'), result
                                url, counts = json.loads(result['output'].strip())
                                assert url == origin + '/semantic-form' and all(count > 0 for count in counts), result
                                denied = call(code="print(js(\"document.querySelector('[role=tab]').click()\"))")
                                assert not denied.get('success'), denied
                                refused = call(code="""inspect = cdp
result = inspect('Runtime.evaluate', expression="document.querySelector('[role=tab]').click()")
print('exceptionDetails' in result)
""")
                                assert refused.get('output', '').strip() == 'True', refused
                                untouched = call(code="print(js(\"document.querySelector('[role=tab]').getAttribute('aria-selected')\"))")
                                assert untouched.get('output', '').strip() == 'false', untouched
                                selected = home / 'sample.txt'
                                selected.write_text('browser fixture')
                                result = call(code=f"fill_input('#draft', 'Ready'); upload_file('#video', {str(selected)!r}); print(js(\"document.querySelector('#draft').value\"))")
                                assert result.get('success') and 'Ready' in result.get('output', ''), result
                                result = call(code="print(js(\"document.querySelector('output').textContent\"))")
                                assert result.get('success') and 'sample.txt' in result['output'], result
                                continue
                            if basic == 'toggle':
                                assert learned('navigate', url=origin + '/toggle')['success']
                                for count, expected in enumerate(('true', 'false', 'true'), 1):
                                    result = learned('click', target='Pin')
                                    assert result.get('success') and result['source'] == ('dom' if count == 1 else 'catalog'), result
                                    state = call(code="""import json
print(json.dumps(js("[document.querySelector('button').getAttribute('aria-pressed'), Number(document.querySelector('output').textContent)]")))
""")
                                    assert json.loads(state['output'].strip()) == [expected, count], state
                                continue
                            if basic == 'flow-project-title':
                                exercise_flow_project_title(script, learned, origin, provider)
                                continue
                            if basic == 'dynamic-clicks':
                                exercise_dynamic_clicks(script, learned, origin, call)
                                continue
                            if basic == 'file-actions':
                                exercise_upload(script, learned, origin, home)
                                continue
                            if basic == 'harness-actions':
                                exercise_harness_actions(script, learned, origin, home)
                                frame = call(code="""frame = iframe_target('/fixture-frame')
assert frame
print(js("document.querySelector('#inside').textContent", target_id=frame))
""")
                                assert frame.get('success') and frame['output'].strip() == 'Text in the owned iframe', frame
                                continue
                            if basic == 'site-popups':
                                exercise_site_popups(script, learned, origin)
                                continue
                            if basic == 'structured':
                                direct = call(code='click_at_xy(10, 10)')
                                assert not direct.get('success'), direct
                                old_click = learned('click_learned_control', control='1' * 24)
                                assert not old_click.get('success'), old_click
                            exercise_basic_actions(basic, script, learned, origin, provider)
                            continue
                        if automatic:
                            exercise_automatic_click(stage, script, learned, url, provider.learning_catalog())
                            continue
                        if extension:
                            exercise_extended(stage, extension, script, learned, url, replay)
                            continue
                        script(f'goto_url({url!r}); wait_for_element("button", timeout=8)')
                        if stage == 'learn':
                            first = learned('list_learned_controls')
                            assert first.get('success') and not first['controls'], first
                            if visual:
                                click_from_screenshot(script, zoom=1.25, banner=True)
                                script('assert not js("document.body.dataset.clicked")')
                                assert not learned('list_learned_controls')['controls']
                                script('js("document.getElementById(\'banner\').hidden=true")')
                        if stage in ('reuse', 'reuse-after-refresh'):
                            if stage == 'reuse':
                                script(f'goto_url({(origin + "/other")!r}); wait_for_element("button", timeout=8)')
                                other = learned('list_learned_controls', label='Show details')
                                assert not other['controls'], other
                                script('assert not js("document.body.dataset.clicked")')
                                script(f'goto_url({url!r}); wait_for_element("button", timeout=8)')
                            if visual:
                                script("cdp('Emulation.setPageScaleFactor', pageScaleFactor=1.1)")
                                script('js("document.getElementById(\'banner\').hidden=false")')
                                obscured = learned('click', target='Show details')
                                assert obscured.get('reason') == 'obscured' and not obscured['dispatched'], obscured
                                script('assert not js("document.body.dataset.clicked")')
                                script('js("document.getElementById(\'banner\').hidden=true")')
                            result = learned('click', target='Show details')
                            assert result.get('success') and result['status'] == 'ok', result
                        else:
                            if visual:
                                click_from_screenshot(script, zoom=1.4 if stage == 'learn' else 1.2)
                                script(f'assert js("document.body.dataset.clicked")=={("details-" + str(Fixture.version))!r}, js("document.body.dataset.event")')
                            else:
                                script('js("document.querySelector(\'button\').click()")')
                            listing = learned('list_learned_controls')
                            if visual:
                                deadline = time.monotonic() + 5
                                while listing.get('success') and not listing['controls'] and time.monotonic() < deadline:
                                    time.sleep(.1)
                                    listing = learned('list_learned_controls')
                            assert listing.get('success'), listing
                            assert listing['site'] == origin and listing['site_name'] == '127.0.0.1', listing
                            assert len(listing['controls']) == 1, listing
                            row, = listing['controls']
                            assert row['label'] == 'Show details', listing
                            assert control is None or row['id'] == control
                            control = row['id']
                        script(f'assert js("document.body.dataset.clicked")=={("details-" + str(Fixture.version))!r}')
                        print('NATIVE_LEARNED_CONTROL_PASS', 'visual' if visual else 'dom', stage, flush=True)
                    finally:
                        invoke_hook('on_session_end', task_id=owner, session_id=owner, turn_id=turn,
                                    completed=True, failed=False, interrupted=False)
                        clear_session_vars(tokens)
                    assert not provider.sessions
                    if stage == 'reuse':
                        Fixture.version = 2
                if not basic:
                    path, = list(home.rglob('learned-controls.sqlite3'))
                    assert b'must-not-be-persisted' not in path.read_bytes()
                    assert b'page-do-not-persist-route' not in path.read_bytes()
                    with sqlite3.connect(path) as db:
                        assert db.execute('SELECT origin, name FROM sites').fetchall() == [(origin, '127.0.0.1')]
        finally:
            try:
                if provider is not None:
                    with set_hermes_home_override(home):
                        assert provider.unload()
                        cleanup_profile_browsers(str(home))
                        manager.unload('original-chrome-default')
            finally:
                server.shutdown()
        verify_cleanup(before)


if __name__ == '__main__':
    exercise()


class NativeLearnedControls(unittest.TestCase):
    def test_signup_and_login_through_public_browser_tool(self):
        exercise(basic='account-form')

    def test_cached_editor_reopens_in_a_persistent_container(self):
        exercise(basic='resident-layer')

    def test_row_action_follows_the_named_item_and_leaves_duplicates_untouched(self):
        exercise(basic='row-buttons')

    def test_editor_close_is_learned_from_dom(self):
        exercise(basic='inline-editor')

    def test_editor_close_is_learned_from_visual_click(self):
        exercise(basic='inline-editor-visual')

    def test_visual_item_reused_with_another_title_and_ambiguous_items_preserved(self):
        exercise(basic='media-items')

    def test_editor_clears_and_submit_disables_after_browser_click(self):
        exercise(basic='composer-reset')

    def test_multiline_rich_editor_preserves_surrounding_text(self):
        exercise(basic='multiline-editor')

    def test_edit_and_independent_readback(self):
        exercise(basic="readback")

    def test_delayed_click_evidence_across_sites(self):
        exercise(basic='late-result')

    def test_external_link_redirect_and_canceled_link(self):
        exercise(basic='external-link')

    def test_custom_shadow_control_uses_the_same_named_click(self):
        exercise(basic='shadow-control')

    def test_redirected_form_click_matches_its_submission_once(self):
        exercise(basic='redirecting-form')

    def test_form_navigation_verified_then_learned(self):
        exercise(basic='form-submit')

    def test_accessible_target_learned_and_reused(self):
        exercise(basic='accessible-target')

    def test_native_entry_and_file_selection_on_unmapped_site(self):
        exercise(basic='native-entry')

    def test_learned_toggle_remains_usable_in_the_same_document(self):
        exercise(basic='toggle')

    def test_supported_native_helpers_share_the_task_window(self):
        exercise(basic='harness-actions')

    def test_native_upload_existing_input_and_one_named_chooser(self):
        exercise(basic='file-actions')

    def test_browser_learns_delayed_menu_and_dialog_dismissal_without_package(self):
        exercise(basic='dynamic-clicks')

    def test_browser_handles_site_popups_before_page_controls(self):
        exercise(basic='site-popups')

    def test_browser_opens_a_flow_project_by_title(self):
        exercise(basic='flow-project-title')

    def test_named_click_continues_from_a_fresh_screenshot(self):
        exercise(visual_continuation=True)

    def test_native_navigation_reading_and_typing(self):
        exercise(basic='legacy')

    def test_browser_navigates_reads_and_types_through_structured_actions(self):
        exercise(basic='structured')

    def test_browser_picks_repairs_and_reuses_a_control_in_one_action(self):
        exercise(automatic=True)

    def test_browser_learns_extended_navigation(self):
        exercise(extension='navigation')

    def test_browser_learns_extended_panel(self):
        exercise(extension='panel')

    def test_browser_learns_reuses_and_refreshes_site_control(self):
        exercise()

    def test_browser_learns_from_screenshot_click_at_zoom(self):
        exercise(visual=True)
