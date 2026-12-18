"""Prepare one Facebook Reel in the selected Chrome task. No posting or scheduling."""
import json
import mimetypes
import time
from pathlib import Path


def periksa_editor(context, inputs):
    return _editor(context, inputs, None)


def siapkan_reel(context, inputs):
    video = inputs.get('video')
    if not callable(inputs.get('cdp')) or not hasattr(context, 'js'):
        return {'status': 'browser_required'}
    if not isinstance(video, str) or not (mimetypes.guess_type(video)[0] or '').startswith('video/'):
        return {'status': 'invalid_video'}
    path = Path(video)
    if not path.is_absolute() or not path.is_file() or not path.stat().st_size:
        return {'status': 'invalid_video'}
    return _editor(context, inputs, path)


def _editor(context, inputs, path):
    if not hasattr(context, 'js'):
        return {'status': 'browser_required'}
    account, name, target = (inputs.get(k) for k in ('account', 'name', 'profile_target'))
    if not all(isinstance(v, str) and v.strip() for v in (account, name, target)):
        return {'status': 'account_required'}
    caption, label, audience = (inputs.get(k) for k in ('caption', 'ai_label', 'audience'))
    if path:
        if not isinstance(caption, str) or not caption.strip():
            return {'status': 'caption_required'}
        if not isinstance(audience, str) or not audience.strip():
            return {'status': 'audience_required'}
        if label is not None and type(label) is not bool:
            return {'status': 'invalid_metadata'}

    from site_packages import site_manifests
    from site_reader import resolve_control

    page = context.identity
    spec = next((m for m in site_manifests(page['origin']) if m['id'] == page['package']), None)
    if not spec:
        return {'status': 'inactive'}
    controls = {k: ','.join(v['selectors']) for k, v in spec['controls'].items()}
    args = [page['origin'], page['route'], context.js('performance.timeOrigin'), controls,
            name, path.name if path else None, caption, label, audience]
    decoded_media = None

    def expression(stage):
        return f'({_EDITOR})({json.dumps([*args, decoded_media, stage])})'

    def check(stage, wait=0):
        nonlocal decoded_media
        until = time.monotonic() + wait
        while context.active():
            status = context.js(expression(stage))
            if isinstance(status, dict):
                # Edit replaces the temporary video with a cover and a timeline.
                decoded_media = status['media']
                status = 'processing'
            if status != 'processing' or time.monotonic() >= until:
                return status
            time.sleep(.2)
        return 'inactive'

    def owner():
        # The editor only exposes a display name. Keep the task's /me tab for the ID.
        if not context.js(f'({_PROFILE})({json.dumps([page["origin"], account])})', target_id=target):
            return 'account_mismatch'
        opened = check('open')
        if opened not in ('opened', 'already_open'):
            return opened
        try:
            return check('owner', 2)
        finally:
            if opened == 'opened':
                context.js(expression('close'))

    status = owner()
    if status == 'matched':
        status = check('inspect')
    if status == 'ready':
        status = resolve_control(context.js, page['package'], 'pilih_video')['status']
    if status != 'matched' or not path:
        return {'status': 'ready' if status == 'matched' else status}

    cdp = inputs['cdp']
    status = _attach(context, cdp, expression('input'), path)
    if status == 'selected':
        status = check('preview', 35)
    if status == 'decoded':
        status = owner()
    if status == 'matched':
        status = check('focus')
    if status != 'focused':
        return {'status': status}
    if not context.active():
        return {'status': 'inactive'}
    cdp('Input.insertText', text=caption)
    status = check('blur')
    if status != 'blurred':
        return {'status': status}
    # Let the Edit screen commit the text before reading it back and advancing.
    time.sleep(.15)
    status = check('advance')
    if status == 'advanced':
        status = check('settings', 5)
    if status == 'picker':
        status = check('radio', 3)
        if status == 'chosen':
            status = check('save', 2)
        if status == 'saved':
            status = check('settle', 3)
        if status == 'processing':
            status = 'audience_mismatch'
    if status == 'audience_ok':
        status = check('label')
    if status == 'label_set':
        status = check('verify', 2)
    if status == 'prepared':
        verified = owner()
        if verified != 'matched':
            status = verified
    return {'status': status}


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


_PROFILE = r"""([origin,account])=>{
    if (location.origin!==origin || location.pathname+location.search!==account) return false;
    const links=[...document.querySelectorAll('a[aria-label="Edit profil"]')]
        .filter(e=>e.checkVisibility({visibilityProperty:true,opacityProperty:true}));
    if (links.length!==1 || links[0].origin!==origin) return false;
    const id=new URL(location.href).searchParams.get('id');
    return !id || new URL(links[0].href).searchParams.get('id')===id;
}"""

_EDITOR = r"""([origin,route,start,controls,name,filename,caption,label,audience,media,stage])=>{
    if (location.origin!==origin || location.pathname!==route || performance.timeOrigin!==start)
        return 'page_changed';
    const norm=t=>t.replace(/\s+/g,' ').trim();
    const text=e=>norm(e.innerText||'');
    const lines=e=>e.innerText.split('\n').map(norm);
    const find=(s,root=document)=>[...root.querySelectorAll(s)].filter(e=>
        e.checkVisibility({visibilityProperty:true,opacityProperty:true}) &&
        !e.closest('[hidden],[inert],[aria-hidden=true]'));
    const hit=e=>{
        const r=e.getBoundingClientRect();
        return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
    };
    const click=(e,success,fail='obscured')=>{
        if (!e || e.closest(':disabled,[aria-disabled=true]')) return fail;
        e.scrollIntoView({block:'nearest',behavior:'instant'});
        if (!hit(e)) return fail;
        e.click();
        return success;
    };
    if (stage==='open'||stage==='close'||stage==='owner') {
        const buttons=find(controls.menu_akun);
        if (buttons.length!==1) return 'account_unconfirmed';
        const menu=buttons[0], open=menu.ariaExpanded==='true';
        if (stage==='close') {
            if (open) menu.click();
            return 'closed';
        }
        if (stage==='open') return open?'already_open':click(menu,'opened');
        const links=find('[role=dialog][aria-label="Profil Anda"] a[role=link][href="/me/"]');
        if (!links.length) return 'processing';
        return links.length===1 && text(links[0])===norm(name)?'matched':'account_mismatch';
    }
    if (stage==='radio'||stage==='save') {
        const dialogs=find('[role=dialog]').filter(d=>find('input[type=radio],[role=radio]',d).length);
        if (dialogs.length!==1) return dialogs.length?'audience_mismatch':'processing';
        const d=dialogs[0];
        const radios=find('input[type=radio],[role=radio]',d).filter(e=>{
            let row=e;
            while (row!==d && !text(row)) row=row.parentElement;
            return row!==d && (lines(row)[0]===audience || e.ariaLabel===audience) && hit(e);
        });
        if (radios.length!==1) return 'audience_mismatch';
        const radio=radios[0], selected=radio.checked||radio.ariaChecked==='true';
        if (stage==='radio') return selected?'chosen':click(radio,'chosen','audience_mismatch');
        if (!selected) return 'processing';
        const save=find('button,[role=button]',d).filter(e=>text(e)==='Selesai' && hit(e));
        return save.length===1?click(save[0],'saved','audience_mismatch'):'audience_mismatch';
    }

    const main=find('[role=main]');
    if (main.length!==1) return main.length?'ambiguous_editor':'no_editor';
    const root=main[0], content=lines(root);
    if (find('[role=alert]',root).length) return 'upload_error';
    const panels=find('[role=complementary]').filter(e=>lines(e)[0]==='Pratinjau');
    if (panels.length>1) return 'ambiguous_editor';
    const panel=panels[0];
    const settings=['settings','label','verify','settle'].includes(stage);
    const ai=find('[role=switch]',root).filter(e=>/^Tambahkan Label AI\b/i.test(text(e)));
    if (find('[role=switch][aria-checked=true],[role=checkbox][aria-checked=true],input[type=checkbox]:checked',root)
        .some(e=>!ai.includes(e))) return 'extra_destination';
    if (settings) {
        const rows=find('[role=button],button',root).filter(e=>lines(e)[0]==='Audiens postingan');
        if (rows.length!==1) return rows.length?'ambiguous_control':'processing';
        const groups=find('[role=button],button',root).filter(e=>lines(e)[0]==='Bagikan ke grup');
        if (groups.some(e=>lines(e)[1]!=='Nonaktif')) return 'extra_destination';
        if (panel) {
            const [heading,actor,...copy]=lines(panel).filter(Boolean);
            if (!actor || find('canvas',panel).length!==1) return 'processing';
            if (actor!==name) return 'account_mismatch';
            const disclosed=copy[0]==='Konten AI';
            if (disclosed) copy.shift();
            if (norm(copy.join(' '))!==norm(caption)) return 'caption_unconfirmed';
            if (stage==='verify' && label!==null && disclosed!==label) return 'processing';
        } else {
            if (!content.includes(name)) return 'account_mismatch';
            if (!find('div,span,p',root).some(e=>text(e)===norm(caption))) return 'caption_unconfirmed';
        }
        if (!lines(rows[0]).slice(1).includes(audience)) {
            if (stage==='settle') return 'processing';
            return stage==='settings'?click(rows[0],'picker'):'audience_mismatch';
        }
        if (stage==='settings'||stage==='settle') return 'audience_ok';
        if (label!==null) {
            if (ai.length!==1 || !['true','false'].includes(ai[0].ariaChecked)) return 'label_unconfirmed';
            if (ai[0].ariaChecked!==String(label))
                return stage==='label'?click(ai[0],'label_set'):'processing';
        }
        return stage==='label'?'label_set':'prepared';
    }
    if (!content.includes('Buat reel')) return 'no_editor';
    const forms=find('[role=form][aria-label="Postingan"]',root);
    if (forms.length!==1) return forms.length?'ambiguous_editor':'no_editor';
    const form=forms[0];
    if (stage==='inspect'||stage==='input') {
        if (find('video,canvas,[role=progressbar],[aria-busy=true]',root).length ||
            find('[contenteditable=true]',form).some(e=>text(e)) ||
            content.some(t=>/^(Media yang diunggah|Ganti media|Ganti video|Mengunggah)/.test(t)))
            return 'editor_occupied';
        const files=form.querySelectorAll('input[type=file]'), buttons=find(controls.pilih_video,form);
        if (files.length!==1 || buttons.length!==1 || !text(buttons[0]).startsWith('Tambahkan video') ||
            files[0].parentElement!==buttons[0].parentElement || files[0].disabled ||
            buttons[0].ariaDisabled==='true' || !files[0].accept.includes('video/')) return 'picker_unconfirmed';
        if (files[0].files.length) return 'editor_occupied';
        return stage==='input'?files[0]:'ready';
    }
    const videos=find('video',root);
    const decoded=v=>v.videoWidth && v.videoHeight && v.readyState>=2 && v.duration>0;
    if (stage==='preview' && !media) {
        const video=videos.find(decoded) || (panel && find('video',panel).find(decoded));
        if (video) return {media:[video.videoWidth,video.videoHeight,Math.round(video.duration)]};
    }
    if (content.some(t=>/^(Mengunggah|Memuat pratinjau|Memeriksa konten)/i.test(t)) ||
        !content.some(t=>/^Ganti (media|video)$/i.test(t)) ||
        !content.includes('Reel Anda aman untuk dipublikasikan!')) return 'processing';
    if (panel && !content.includes(filename)) {
        // This layout clears the picker after the verified input event and hides the name.
        if (lines(form).some(t=>/\.(mp4|mov|webm|m4v)$/i.test(t))) return 'file_unconfirmed';
        const timer=text(panel).match(/\d+:\d\d\s*\/\s*(\d+:\d\d)/);
        if (!media || !timer) return 'processing';
        const [w,h,seconds]=media, [m,s]=timer[1].split(':').map(Number);
        if (!content.includes(timer[1]) || m*60+s!==seconds) return 'file_unconfirmed';
        const covers=find('img',form).filter(i=>i.complete && i.naturalWidth===w && i.naturalHeight===h);
        const canvases=find('canvas',panel);
        if (covers.length!==1 || canvases.length!==1) return 'processing';
        const c=canvases[0];
        if (!c.clientHeight || Math.abs(c.clientWidth-c.clientHeight*w/h)>2) return 'file_unconfirmed';
    } else {
        if (!content.includes(filename)) return 'file_unconfirmed';
        if (videos.length>1) return 'ambiguous_editor';
        const thumbnail=find('canvas',root).some(c=>c.width && c.height &&
            find('img',form).some(i=>i.complete && i.naturalWidth>=90 && i.naturalHeight>=90 &&
                Math.abs(i.naturalWidth/i.naturalHeight-c.width/c.height)<.01));
        if (!videos.some(decoded) && !thumbnail) return 'processing';
    }
    if (stage==='preview') return 'decoded';
    const boxes=find(controls.keterangan,form);
    if (boxes.length!==1) return 'caption_unconfirmed';
    const box=boxes[0];
    if (stage==='focus') {
        if (text(box)) return 'editor_occupied';
        box.focus();
        return document.activeElement===box?'focused':'caption_unconfirmed';
    }
    if (stage==='blur') {
        box.blur();
        return 'blurred';
    }
    if (text(box)!==norm(caption)) return 'caption_unconfirmed';
    const next=find('button,[role=button]',root).filter(e=>text(e)==='Berikutnya');
    return next.length===1?click(next[0],'advanced'):'no_control';
}"""
