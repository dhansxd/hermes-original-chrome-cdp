"""Prepare one video in an open YouTube Studio upload dialog. No final submit."""
import json
import mimetypes
import time
from pathlib import Path


def periksa_editor(context, inputs):
    """Inspect the selected channel and empty file picker."""
    return _studio(context, inputs)


def siapkan_video(context, inputs):
    """Use only supplied metadata, audience and visibility."""
    if not callable(inputs.get('cdp')):
        return {'status': 'browser_required'}
    video = inputs.get('video')
    if not isinstance(video, str) or not (mimetypes.guess_type(video)[0] or '').startswith('video/'):
        return {'status': 'invalid_video'}
    path = Path(video)
    if not path.is_absolute() or not path.is_file() or not path.stat().st_size:
        return {'status': 'invalid_video'}
    if not isinstance(inputs.get('title'), str) or not inputs['title'].strip():
        return {'status': 'title_required'}
    if 'description' in inputs and not isinstance(inputs['description'], str):
        return {'status': 'invalid_description'}
    if 'made_for_kids' in inputs and type(inputs['made_for_kids']) is not bool:
        return {'status': 'invalid_audience'}
    if 'visibility' in inputs and inputs['visibility'] not in ('PRIVATE', 'UNLISTED', 'PUBLIC'):
        return {'status': 'invalid_visibility'}
    return _studio(context, inputs, path)


def _studio(context, inputs, path=None):
    if not hasattr(context, 'js'):
        return {'status': 'browser_required'}
    from site_packages import site_manifests
    from site_reader import resolve_control

    page = context.identity
    origin = page['origin']
    manifest = next((m for m in site_manifests(origin) if m['id'] == page['package']), None)
    if not manifest or not context.active():
        return {'status': 'inactive'}
    # The first origin is YouTube's entry point. Only Studio owns the picker.
    if origin != manifest['origins'][1]:
        return {'status': 'studio_required'}
    account = inputs.get('account')
    if not isinstance(account, str) or not account:
        return {'status': 'channel_required'}
    args = [origin, page['route'], context.js('performance.timeOrigin'), account, manifest['controls']]
    video_id = None

    def expression(stage, value=None):
        return '(' + _DIALOG + ')(' + json.dumps(args + [stage, video_id, value]) + ')'

    def check(stage, value=None, timeout=0):
        nonlocal video_id
        end = time.monotonic() + timeout
        while context.active():
            result = context.js(expression(stage, value))
            if stage == 'details' and result.get('video_id'):
                video_id = result['video_id']
            if result['status'] != 'processing' or time.monotonic() >= end:
                return result
            time.sleep(.15)
        return {'status': 'inactive'}

    def settle():
        # Chrome throttles background tabs. Let the page run its pending input
        # handlers before reading the field or advancing the wizard.
        context.js('new Promise(resolve => setTimeout(() => resolve(true), 150))')

    def select(option):
        choice = check('choose', option)
        if choice['status'] != 'selected':
            return choice
        settle()
        return check('selected', option)

    status = check('inspect')
    if status['status'] != 'ready':
        return status
    hit = resolve_control(context.js, page['package'], 'pilih_video', account=account)
    if hit['status'] != 'matched':
        return {'status': hit['status']}
    if path is None:
        return status

    cdp = inputs['cdp']
    # Pin the checked input. Never select an unrelated page input or retry a transfer.
    node = cdp('Runtime.evaluate', expression=expression('input'))['result']
    if node.get('subtype') != 'node':
        return {'status': 'picker_changed'}
    try:
        size = path.stat().st_size
        if not context.active():
            return {'status': 'inactive'}
        cdp('DOM.setFileInputFiles', objectId=node['objectId'], files=[str(path)])
        files = cdp('Runtime.callFunctionOn', objectId=node['objectId'], returnByValue=True,
                    functionDeclaration='function(){return Array.from(this.files,f=>[f.name,f.size])}')
        if files['result'].get('value') != [[path.name, size]]:
            return {'status': 'file_unconfirmed'}
    finally:
        cdp('Runtime.releaseObject', objectId=node['objectId'])

    details = check('details', timeout=15)
    if details['status'] != 'details':
        return details
    fields = {'judul_video': inputs['title']}
    if 'description' in inputs:
        fields['deskripsi_video'] = inputs['description']
    for name, text in fields.items():
        focused = check('focus', name)
        if focused['status'] != 'focused':
            return focused
        if not context.active():
            return {'status': 'inactive'}
        cdp('Input.insertText', text=text)
        settle()
        verified = check('text', {name: text})
        if verified['status'] != 'matched':
            return verified

    if 'made_for_kids' in inputs:
        option = 'VIDEO_MADE_FOR_KIDS_MFK' if inputs['made_for_kids'] else 'VIDEO_MADE_FOR_KIDS_NOT_MFK'
        verified = select(option)
        if verified['status'] != 'matched':
            return verified

    result = check('text', fields)
    if result['status'] != 'matched':
        return result
    prepared = {'status': 'prepared', 'video_id': video_id}
    if 'visibility' not in inputs:
        return prepared
    # Studio may show extra steps. Don't click Next twice on an unchanged screen.
    previous = None
    for _ in range(4):
        state = check('advance', previous, timeout=2)
        if state['status'] == 'options':
            break
        if state['status'] != 'advanced':
            return state
        previous = state['step']
        settle()
    verified = select(inputs['visibility'])
    if verified['status'] != 'matched':
        return verified
    return dict(prepared, visibility=inputs['visibility'])


_DIALOG = r"""([origin, route, start, channel, controls, stage, videoId, value]) => {
    if (location.origin !== origin || location.pathname !== route || performance.timeOrigin !== start)
        return {status:'page_changed'};
    const visible = (selector, root=document) => [...root.querySelectorAll(selector)].filter(el =>
        el.checkVisibility({visibilityProperty:true, opacityProperty:true}) &&
        !el.closest('[hidden],[aria-hidden=true],[inert]'));
    const enabled = el => !el.closest(':disabled,[disabled],[aria-disabled=true]');
    const marker = controls.pilih_video.account;
    const homes = visible(marker.selector);
    if (!/^\/channel\/UC[\w-]{22}$/.test(channel) || !(route === channel || route.startsWith(channel+'/')) ||
        homes.length !== 1 || homes[0].getAttribute(marker.attribute) !== channel)
        return {status:'channel_mismatch'};
    const dialogs = visible('ytcp-uploads-dialog');
    if (!dialogs.length) return {status:'no_dialog'};
    if (dialogs.length !== 1) return {status:'ambiguous_editor'};
    const dialog = dialogs[0];
    const find = name => visible(controls[name].selectors.join(','),dialog);
    const alerts = visible('.error-area,[role=alert],#error-message',dialog).map(n=>n.innerText.trim()).filter(Boolean);
    if (alerts.length) return {status: /daily upload limit|batas (upload|unggahan) harian/i.test(alerts.join(' '))
        ? 'upload_limit' : 'upload_error'};
    const busy = dialog.matches('[aria-busy=true]') ||
        visible('[aria-busy=true],ytcp-video-upload-progress [role=progressbar]',dialog).length ||
        visible('ytcp-video-upload-progress .progress-label',dialog).some(n =>
            /uploading|processing|mengupload|mengunggah|memproses|\d+%/i.test(n.innerText));
    const ids = new Set();
    for (const a of visible('a[href]',dialog)) {
        if (a.protocol !== 'https:') continue;
        const id = a.hostname === 'youtu.be' ? a.pathname.slice(1) :
            ['youtube.com','www.youtube.com'].includes(a.hostname) ?
                (a.pathname === '/watch' ? a.searchParams.get('v') : a.pathname.match(/^\/shorts\/([\w-]+)/)?.[1]) : null;
        if (/^[\w-]{11}$/.test(id || '')) ids.add(id);
    }
    const title = find('judul_video'), description = find('deskripsi_video');
    if (stage === 'inspect' || stage === 'input') {
        if (busy || ids.size || title.length || description.length) return {status:'editor_occupied'};
        const pickers = visible('ytcp-uploads-file-picker', dialog);
        const buttons = find('pilih_video');
        if (pickers.length !== 1 || buttons.length !== 1 || !pickers[0].contains(buttons[0]) ||
            !enabled(buttons[0])) return {status:'picker_unconfirmed'};
        const files = pickers[0].querySelectorAll('input[type=file]');
        if (files.length !== 1 || !enabled(files[0]) || files[0].files.length ||
            (files[0].accept && !files[0].accept.includes('video/'))) return {status:'picker_unconfirmed'};
        return stage === 'input' ? files[0] : {status:'ready'};
    }
    if (videoId && !ids.has(videoId)) return {status:'video_changed'};
    if (ids.size > 1 || title.length > 1 || description.length > 1) return {status:'ambiguous_editor'};
    if (!ids.size) return {status:'processing'};
    // Upload progress can stay visible for minutes while Studio allows editing.
    // A busy editor or disabled fields still require waiting on the same video.
    const pending = {status:'processing',video_id:[...ids][0]};
    if (dialog.matches('[aria-busy=true]') || visible('[aria-busy=true]',dialog)
        .some(e=>!e.closest('ytcp-video-upload-progress'))) return pending;
    if (stage === 'details') {
        if (!title.length || !description.length || !enabled(title[0]) || !enabled(description[0]))
            return pending;
        return {status:'details',video_id:[...ids][0]};
    }
    if (stage === 'focus') {
        const [box] = find(value);
        if (!box || !enabled(box)) return {status:'text_unconfirmed'};
        box.focus();
        if (document.activeElement !== box) return {status:'text_unconfirmed'};
        getSelection().selectAllChildren(box);
        return {status:'focused'};
    }
    if (stage === 'text') {
        for (const [name,text] of Object.entries(value))
            if (find(name)[0]?.innerText !== text) return {status:'text_unconfirmed'};
        return {status:'matched'};
    }
    if (stage === 'advance') {
        if (visible('#privacy-radios',dialog).length) return {status:'options'};
        const panels = visible('[aria-current=step],[role=tab][aria-selected=true],[role=tabpanel],' +
            'ytcp-video-monetization,ytcp-video-elements,ytcp-video-checks',dialog);
        const step = JSON.stringify([title.length,...panels.map(p=>p.id || p.localName)]);
        if (step === value) return {status:'processing'};
        const next = find('berikutnya');
        if (next.length !== 1 || !enabled(next[0])) return {status:'visibility_unconfirmed'};
        const r = next[0].getBoundingClientRect();
        if (!next[0].contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)))
            return {status:'visibility_unconfirmed'};
        next[0].click();
        return {status:'advanced',step};
    }
    const audience = value.startsWith('VIDEO_MADE_FOR_KIDS_');
    const radios = visible((audience ? '' : '#privacy-radios ') + 'tp-yt-paper-radio-button[name]',dialog);
    const matches = radios.filter(el=>el.getAttribute('name')===value);
    const selected = el=>el.getAttribute('aria-checked')==='true' || el.checked===true || el.hasAttribute('checked');
    const failure = {status:audience?'audience_unconfirmed':'visibility_unconfirmed'};
    if (matches.length !== 1 || !enabled(matches[0])) return failure;
    if (stage === 'choose') {
        if (!selected(matches[0])) matches[0].click();
        return {status:'selected'};
    }
    return selected(matches[0]) && radios.filter(selected).length === 1 ? {status:'matched'} : failure;
}"""
