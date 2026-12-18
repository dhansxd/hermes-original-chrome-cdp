"""Prepare a single TikTok Studio video in the caller's original Chrome tab."""
import json
import mimetypes
import time
from pathlib import Path


def periksa_editor(context, inputs):
    """Check the account and empty picker without attaching a file."""
    return _studio(context, inputs.get('account'))


def siapkan_video(context, inputs):
    """Attach once and check the caption. Never submit or schedule."""
    cdp, video, caption = (inputs.get(k) for k in ('cdp', 'video', 'caption'))
    if not callable(cdp) or not hasattr(context, 'js'):
        return {'status': 'browser_required'}
    if not isinstance(caption, str) or not caption.strip():
        return {'status': 'caption_required'}
    if not isinstance(video, str) or not (mimetypes.guess_type(video)[0] or '').startswith('video/'):
        return {'status': 'invalid_video'}
    path = Path(video)
    if not path.is_absolute() or not path.is_file() or not path.stat().st_size:
        return {'status': 'invalid_video'}
    return _studio(context, inputs.get('account'), cdp, path, caption)


def _studio(context, account, cdp=None, path=None, caption=None):
    if not hasattr(context, 'js'):
        return {'status': 'browser_required'}
    if not isinstance(account, str) or not account.startswith('/@') or len(account) <= 2:
        return {'status': 'account_required'}
    from site_packages import site_manifests
    from site_reader import resolve_control

    page = context.identity
    manifest = next((m for m in site_manifests(page['origin']) if m['id'] == page['package']), None)
    if not manifest or not context.active():
        return {'status': 'inactive'}
    controls = {k: ','.join(v['selectors']) for k, v in manifest['controls'].items()}
    args = [page['origin'], page['route'], context.js('performance.timeOrigin'), account, controls,
            path.name if path else None]
    timer = None

    def expression(stage):
        return '(' + _EDITOR + ')(' + json.dumps(args + [stage, timer, caption if stage == 'verify' else None]) + ')'

    def check(stage, seconds=0):
        end = time.monotonic() + seconds
        reopened = False
        while context.active():
            status = context.js(expression(stage))
            # Playback or focusing Draft.js can dismiss the account menu.
            if status == 'menu_closed' and not reopened:
                reopened = True
                context.js(expression('open'))
                status = 'account_pending'
            if status not in ('account_pending', 'processing') or time.monotonic() >= end:
                return status
            time.sleep(.1)
        return 'inactive'

    def locate(name):
        result = resolve_control(context.js, page['package'], name)
        if result['status'] == 'offscreen':
            check('scroll_' + name)
            result = resolve_control(context.js, page['package'], name)
        return result['status']

    status = locate('menu_akun')
    if status != 'matched':
        return {'status': status}
    opened = check('open')
    if opened not in ('opened', 'already_open'):
        return {'status': opened}
    try:
        status = check('inspect', 1.5)
        if status != 'ready':
            return {'status': status}
        status = locate('pilih_video')
        if status != 'matched':
            return {'status': status}
        if not cdp:
            return {'status': 'ready'}
        status = _attach(context, cdp, expression('input'), path)
        if status != 'selected':
            return {'status': status}
        status = check('preview', 8)
        if isinstance(status, dict):
            # Studio reveals the canvas playback controls only on hover.
            timer = status['timer']
            x, y = status['point']
            cdp('Input.dispatchMouseEvent', type='mouseMoved', x=x, y=y)
            time.sleep(.4)
            status = check('play', 1)
            if status == 'playing':
                status = check('focus', 24)
        if status != 'focused':
            return {'status': status}
        if not context.active():
            return {'status': 'inactive'}
        cdp('Input.insertText', text=caption)
        time.sleep(.15)
        status = check('verify', 2)
        return {'status': 'caption_unconfirmed' if status == 'processing' else status}
    finally:
        if opened == 'opened':
            context.js(expression('close'))


def _attach(context, cdp, expression, path):
    node = cdp('Runtime.evaluate', expression=expression)['result']
    if node.get('subtype') != 'node':
        return 'picker_changed'
    try:
        if not context.active():
            return 'inactive'
        expected = [[path.name, path.stat().st_size]]
        # Studio can empty the picker in its change handler. Keep the name and
        # size from this input event only, without exposing them on the page.
        read = cdp('Runtime.callFunctionOn', objectId=node['objectId'], functionDeclaration="""function(){
            const files = () => Array.from(this.files, f => [f.name, f.size]);
            let selected;
            const capture = () => selected = files();
            this.addEventListener('input', capture, {once:true, capture:true});
            return () => {
                this.removeEventListener('input', capture, true);
                return [selected, files()];
            };
        }""")['result']['objectId']
        try:
            cdp('DOM.setFileInputFiles', objectId=node['objectId'], files=[str(path)])
        finally:
            try:
                result = cdp('Runtime.callFunctionOn', objectId=read, returnByValue=True,
                             functionDeclaration='function(){return this()}')
            finally:
                cdp('Runtime.releaseObject', objectId=read)
        selected, current = result['result']['value']
        if (current or selected) != expected or (selected and selected != expected):
            return 'file_unconfirmed'
        return 'selected'
    finally:
        cdp('Runtime.releaseObject', objectId=node['objectId'])


_EDITOR = r"""([origin, route, start, account, controls, filename, stage, timer, caption]) => {
    if (location.origin !== origin || location.pathname !== route || performance.timeOrigin !== start)
        return 'page_changed';
    const visible = (selector, root=document) => [...root.querySelectorAll(selector)].filter(el =>
        el.checkVisibility({visibilityProperty:true, opacityProperty:true}) &&
        !el.closest('[hidden],[aria-hidden=true],[inert]'));
    const headers = visible(controls.menu_akun);
    if (headers.length !== 1) return 'account_unconfirmed';
    const header = headers[0];
    if (stage.startsWith('scroll_')) {
        const targets = visible(controls[stage.slice(7)]);
        if (targets.length !== 1) return 'ambiguous_control';
        targets[0].scrollIntoView({block:'nearest', inline:'nearest', behavior:'instant'});
        return 'scrolled';
    }
    const open = header.getAttribute('aria-expanded') === 'true';
    if (stage === 'close') {
        if (open) header.click();
        return 'closed';
    }
    if (stage === 'open') {
        if (open) return 'already_open';
        header.click();
        return 'opened';
    }
    if (!open) return 'menu_closed';
    const links = visible('[data-tt=Header_NewHeader_TUXMenu] a[data-tt=Header_NewHeader_TUXMenuItem][href*="/@"]');
    if (!links.length) return 'account_pending';
    if (links.length !== 1) return 'account_unconfirmed';
    if (links[0].origin !== origin || links[0].pathname !== account) return 'account_mismatch';

    if (document.querySelector('iframe[data-tt=Upload_index_iframe]')) return 'iframe_unsupported';
    const before = stage === 'inspect' || stage === 'input';
    const players = visible('.mobile-preview-player');
    if (before && players.length) return 'editor_occupied';
    const roots = visible('.upload');
    if (roots.length > 1) return 'ambiguous_editor';
    const root = players.length ? players[0].closest('form,main,[role=main]') || document.body : roots[0];
    if (!root) return before ? 'no_editor' : 'processing';
    if (visible('[role=alert]', root).length) return 'upload_error';
    const boxes = visible(controls.keterangan_video, root);
    const videos = players.length ? [] : visible('video', root);
    const busy = root.matches('[aria-busy=true]') || visible('[role=progressbar],[aria-busy=true]', root).length;
    if (before) {
        if (boxes.length || videos.length || busy) return 'editor_occupied';
        const buttons = visible(controls.pilih_video);
        const files = root.querySelectorAll('input[type=file]');
        if (buttons.length !== 1 || files.length !== 1) return 'picker_unconfirmed';
        const file = files[0];
        if (!file.parentElement.contains(buttons[0]) || file.matches(':disabled') ||
            buttons[0].matches(':disabled,[aria-disabled=true]') || !file.accept.includes('video/'))
            return 'picker_unconfirmed';
        if (file.files.length) return 'editor_occupied';
        return stage === 'input' ? file : 'ready';
    }
    if (boxes.length > 1 || videos.length > 1 || players.length > 1) return 'ambiguous_editor';
    if (videos[0]?.error) return 'upload_error';
    if (!boxes.length) return 'processing';
    const box = boxes[0];
    const player = players[0];
    if (player) {
        const canvases = visible('.video-player-container canvas', player);
        if (canvases.length !== 1) return canvases.length ? 'ambiguous_editor' : 'processing';
        const lines = root.innerText.split('\n').map(t => t.trim());
        if (!lines.includes(filename)) return 'file_unconfirmed';
        const elapsed = player.innerText.match(/(\d\d:\d\d:\d\d)\s*\/\s*(\d\d:\d\d:\d\d)/);
        if (!elapsed || elapsed[2] === '00:00:00') return 'processing';
        if (stage === 'preview') {
            canvases[0].scrollIntoView({block:'center',inline:'center',behavior:'instant'});
            const r = canvases[0].getBoundingClientRect();
            return {timer:elapsed[1],point:[r.x+r.width/2,r.y+r.height/2]};
        }
        if (stage === 'play') {
            const play = visible('.video-player-control .play-btn.play', player);
            if (play.length === 1 && elapsed[1] === timer) {
                play[0].scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});
                const r = play[0].getBoundingClientRect();
                if (!play[0].contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)))
                    return 'processing';
                play[0].click();
            }
            return 'playing';
        }
        if (stage === 'focus' && elapsed[1] === timer) return 'processing';
        if (!lines.some(t=>/^(Diunggah|Uploaded)\s*[（(]/i.test(t))) return 'processing';
    } else if (timer || busy || !videos[0]?.readyState) return 'processing';
    if (stage === 'verify') {
        const norm = t => t.replace(/\s+/g,' ').trim();
        if (!player) return box.innerText === caption ? 'prepared' : 'caption_unconfirmed';
        if (norm(box.innerText) !== norm(caption)) return 'caption_unconfirmed';
        if (document.activeElement === box) box.blur();
        if (!visible('*',player).some(e=>norm(e.innerText || '')===norm(caption))) return 'processing';
        return 'prepared';
    }
    box.focus();
    if (document.activeElement !== box) return 'caption_unconfirmed';
    const range = document.createRange();
    range.selectNodeContents(box);
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    return window.getSelection().toString().trim() === box.innerText.trim() ? 'focused' : 'caption_unconfirmed';
}"""
