"""Prepare one Instagram post in an existing, empty upload dialog."""
import json
import mimetypes
import time
from pathlib import Path


def periksa_editor(context, inputs):
    return _editor(context, inputs, None)


def siapkan_reel(context, inputs):
    return _editor(context, inputs, 'video')


def siapkan_postingan(context, inputs):
    return _editor(context, inputs, 'image')


def _editor(context, inputs, kind):
    account, cdp = inputs.get('account'), inputs.get('cdp')
    if not hasattr(context, 'js') or (kind and not callable(cdp)):
        return {'status': 'browser_required'}
    if not isinstance(account, str) or not account.strip('/'):
        return {'status': 'account_required'}
    caption, label = inputs.get('caption', ''), inputs.get('ai_label')
    mime = None
    if kind:
        if not isinstance(caption, str) or (label is not None and type(label) is not bool):
            return {'status': 'invalid_metadata'}
        if not isinstance(inputs.get(kind), str):
            return {'status': 'invalid_' + kind}
        path = Path(inputs[kind])
        mime = mimetypes.guess_type(path)[0] or ''
        if not (mime.startswith(kind + '/') and path.is_absolute() and path.is_file() and path.stat().st_size):
            return {'status': 'invalid_' + kind}

    from site_packages import site_manifests
    from site_reader import resolve_control

    page = context.identity
    spec = next((m for m in site_manifests(page['origin']) if m['id'] == page['package']), None)
    if not spec:
        return {'status': 'inactive'}
    controls = spec['controls']
    args = [page['origin'], page['route'], context.js('performance.timeOrigin'), account,
            controls['buka_postingan']['account']['selector'], controls['keterangan']['selectors'][0],
            kind, mime, caption, label]

    def expression(stage):
        return f'({_DIALOG})({json.dumps([*args, stage])})'

    def check(stage, wait=0):
        until = time.monotonic() + wait
        while context.active():
            result = context.js(expression(stage))
            if result != 'processing' or time.monotonic() >= until:
                return result
            time.sleep(.12)
        return 'inactive'

    status = check('inspect')
    if status == 'ready':
        status = resolve_control(context.js, page['package'], 'pilih_media')['status']
    if status != 'matched' or not kind:
        return {'status': 'ready' if status == 'matched' else status}
    status = _attach(context, cdp, expression('input'), path)
    if status != 'selected':
        return {'status': status}
    status = check('crop', 12)
    if status == 'menu':
        status = check('original', 2)
        if status == 'selected':
            status = check('measure', 3)
            if status == 'processing':
                status = 'crop_unconfirmed'
    if status != 'cropped':
        return {'status': status}
    for stage in ('advance', 'edit', 'compose', 'destinations', 'focus'):
        status = check(stage, 6)
        if status != 'ok':
            return {'status': status}
    if caption:
        if not context.active():
            return {'status': 'inactive'}
        cdp('Input.insertText', text=caption)
        status = check('blur')
        if status != 'blurred':
            return {'status': status}
        # Dismissing hashtag suggestions can also restore the previous text.
        time.sleep(.15)
    return {'status': check('verify', 2)}


def _attach(context, cdp, expression, path):
    node = cdp('Runtime.evaluate', expression=expression)['result']
    if node.get('subtype') != 'node':
        return 'picker_changed'
    try:
        if not context.active():
            return 'inactive'
        expected = [[path.name, path.stat().st_size]]
        # The editor can empty the picker in its change handler. Keep the name and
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


_DIALOG = r"""([origin, route, start, account, profile, field, kind, mime, caption, label, stage]) => {
    if (location.origin !== origin || location.pathname !== route || performance.timeOrigin !== start)
        return 'page_changed';
    const all = (root, selector) => [...root.querySelectorAll(selector)];
    const visible = el => el.checkVisibility({visibilityProperty:true,opacityProperty:true}) &&
        !el.closest('[hidden],[inert]');
    // The modal sets aria-hidden on the navigation behind it.
    const owners = all(document,profile).filter(visible);
    if (owners.length !== 1 || owners[0].getAttribute('href') !== account || route !== account)
        return 'account_mismatch';
    const dialogs = all(document,'[role=dialog][aria-modal=true]').filter(visible);
    if (dialogs.length !== 1) return dialogs.length ? 'ambiguous_editor' : 'no_editor';
    const root = dialogs[0];
    const find = selector => all(root,selector).filter(e=>visible(e) && !e.closest('[aria-hidden=true]'));
    const lines = root.innerText.split('\n').map(s=>s.trim());
    const norm = text => text.replace(/\s+/g,' ').trim();
    const buttons = text => find('button,[role=button]').filter(e=>norm(e.innerText)===text);
    const click = (nodes, success) => {
        if (nodes.length !== 1) return nodes.length ? 'ambiguous_control' : 'processing';
        const el = nodes[0];
        if (el.closest(':disabled,[aria-disabled=true]')) return 'disabled';
        el.scrollIntoView({block:'nearest',behavior:'instant'});
        const r=el.getBoundingClientRect();
        if (!el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))) return 'obscured';
        el.click();
        return success;
    };
    if (find('[role=alert]').length) return 'upload_error';
    const switches=find('[role=switch][aria-label="Tambahkan label AI"]');
    if (find('[role=switch][aria-checked=true],[role=checkbox][aria-checked=true],input[type=checkbox]:checked')
        .some(el=>!switches.includes(el))) return 'extra_destination';
    if (stage === 'inspect' || stage === 'input') {
        if (find('video,canvas,[contenteditable=true],[role=progressbar]').length ||
            !lines.includes('Buat postingan baru')) return 'editor_occupied';
        const files = all(root,'input[type=file]');
        if (files.length !== 1 || files[0].disabled || buttons('Pilih dari komputer').length !== 1)
            return 'picker_unconfirmed';
        const file=files[0];
        if (file.files.length) return 'editor_occupied';
        if (mime && !file.accept.split(',').some(s=>[mime,kind+'/*'].includes(s.trim())))
            return 'unsupported_media';
        return stage==='input' ? file : 'ready';
    }
    if (find('[aria-busy=true],[role=progressbar]').length) return 'processing';
    const reel=kind==='video';
    if (['crop','measure','advance'].includes(stage)) {
        if (!lines.includes('Pangkas')) return 'processing';
        const media=find(reel?'video':'img[src^="blob:"],img[src^="data:image/"]');
        if (media.length !== 1) return media.length ? 'ambiguous_editor' : 'processing';
        const m=media[0];
        if (m.error) return 'upload_error';
        const w=reel?m.videoWidth:m.naturalWidth, h=reel?m.videoHeight:m.naturalHeight;
        if (!w || !h || (reel && m.readyState<2)) return 'processing';
        // The video itself can be 9:16 while the clipping viewport is square.
        let frame=m.parentElement;
        while (frame && frame!==root && !/hidden|clip/.test(getComputedStyle(frame).overflow))
            frame=frame.parentElement;
        if (!frame || frame===root) return 'crop_unconfirmed';
        const rect=frame.getBoundingClientRect();
        const toggle=()=>find('svg[aria-label="Pilih pangkas"]')
            .map(e=>e.closest('button,[role=button]')||e);
        if (!rect.height || Math.abs(rect.width-rect.height*w/h)>2)
            return stage==='crop' ? click(toggle(),'menu') : 'processing';
        if (stage==='advance') return click(buttons('Selanjutnya'),'ok');
        if (stage==='measure' && buttons('Asli').length) return click(toggle(),'cropped');
        return 'cropped';
    }
    if (stage==='original') return click(buttons('Asli'),'selected');
    const boxes=find(field);
    if (stage==='edit') {
        if (boxes.length===1) return 'ok';
        return lines.includes('Edit') ? click(buttons('Selanjutnya'),'ok') : 'processing';
    }
    if (boxes.length!==1) return boxes.length ? 'ambiguous_editor' : 'processing';
    const box=boxes[0];
    const owner=lines.indexOf(account.slice(1,-1));
    if (owner<0) return 'account_mismatch';
    if (!lines.slice(0,owner).includes(reel?'Reel baru':'Buat postingan baru')) return 'kind_unconfirmed';
    if (stage==='blur') {
        if (document.activeElement===box) box.blur();
        return 'blurred';
    }
    if (stage!=='verify' && norm(box.innerText)) return 'editor_occupied';
    if (label!==null) {
        const state=switches[0]?.getAttribute('aria-checked');
        if (switches.length!==1 || !['true','false'].includes(state)) return 'label_unconfirmed';
        if (state!==String(label))
            return stage==='compose' ? click(switches,'ok') : 'label_unconfirmed';
    }
    if (stage==='compose') return 'ok';
    const targets=buttons('Bagikan ke');
    if (targets.length>1) return 'ambiguous_control';
    if (targets.length && targets[0].ariaExpanded!=='true')
        return stage==='destinations' ? click(targets,'ok') : 'processing';
    if (stage==='destinations') return 'ok';
    if (stage==='focus') {
        if (!caption) return 'ok';
        box.focus();
        return document.activeElement===box ? 'ok' : 'caption_unconfirmed';
    }
    return norm(box.innerText)===norm(caption) ? 'prepared' : 'caption_unconfirmed';
}"""
