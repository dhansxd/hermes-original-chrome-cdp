"""A private two-tab Facebook profile and Reel editor fixture."""
import unittest

from reel_fixture import exercise


class Facebook(unittest.TestCase):
    def test_identity_preview_and_settings(self):
        pages = {'/profile.php?id=42': '<a href="/profile.php?id=42" aria-label="Edit profil">Edit</a>',
                 '/reels/create': PAGE}
        exercise(self, 'facebook', ['https://web.facebook.com', 'https://www.facebook.com'],
                 pages, SETUP, CHECKS)


PAGE = r"""<!doctype html>
<div role="banner">
<button role="button" id="menu" aria-label="Akun, profil Anda" aria-expanded="false">Account</button></div>
<div role="dialog" aria-label="Profil Anda" hidden id="profile">
  <a role="link" href="/me/" id="nameLink">Test Studio</a></div>
<input type="file" id="decoy">
<div role="main" id="panel"><div>Buat reel</div>
<div role="form" aria-label="Postingan" id="editor">
  <div><input type="file" id="picker" hidden accept="video/mp4">
  <div role="button">Tambahkan video<br>atau seret dan lepaskan</div></div>
</div></div>
<script>
let changes=0,posts=0,mode='',advances=0,opened=0,early=0,ready=false;
menu.onclick=()=>{
    profile.hidden=!profile.hidden;
    menu.ariaExpanded=String(!profile.hidden);
};
picker.onchange=()=>{
    changes++;
    const file=picker.files[0];
    const src=URL.createObjectURL(file);
    if(mode==='switch') nameLink.innerText='Another Studio';
    editor.innerHTML='<div>Media yang diunggah</div><div>Ganti media</div><div id="filename"></div>'+
       '<div id="progress">Mengunggah video</div>'+
       '<div role="textbox" contenteditable="true" aria-label="Deskripsikan reel Anda" id="box"></div>'+
       '<button id="nextBtn">Berikutnya</button>';
    filename.innerText=mode==='wrong'?'other.mp4':file.name;
    const split=mode.startsWith('split');
    if(split) {
        filename.innerText=mode==='split-wrong'?'other.mp4':'0:01';
        document.body.insertAdjacentHTML('beforeend','<aside role="complementary" id="preview">'+
            '<div>Pratinjau</div><div id="actor">Test Studio</div><div id="clock">0:00/0:01</div></aside>');
    }
    if(mode==='reverted') box.onblur=()=>setTimeout(()=>{if(document.getElementById('box')) box.innerText='other'},30);
    const v=document.createElement('video');
    v.muted=true;
    v.onloadeddata=()=>{
        progress.innerText='Memeriksa konten berhak cipta';
        setTimeout(()=>{
            if(mode==='thumbnail'||split) {
                const canvas=document.createElement('canvas');
                canvas.width=90;canvas.height=160;
                canvas.getContext('2d').drawImage(v,0,0);
                const img=new Image();
                img.src=canvas.toDataURL();
                if(split) {
                    v.replaceWith(img);
                    canvas.width=300;canvas.height=150;
                    canvas.style.cssText='width:90px;height:160px';
                    preview.append(canvas);
                    if(mode==='split-time') clock.innerText='0:00/0:02';
                } else v.replaceWith(canvas,img);
            }
            progress.innerText='Reel Anda aman untuk dipublikasikan!';
            ready=true;
        },450);
    };
    if(mode==='spinner') {
        progress.innerText='Memuat pratinjau video';
        setTimeout(()=>editor.insertAdjacentHTML('beforeend','<div role="alert">Upload failed</div>'),400);
    } else {editor.append(v);v.src=src;}
    nextBtn.onclick=()=>{
        if(!ready) early++;
        advances++;
        const text=box.innerText;
        editor.innerHTML='<div>Pengaturan reel</div><div>Test Studio</div><div id="copy"></div>'+
          '<button id="aud">Audiens postingan<br><span id="value">Publik</span></button>'+
          '<button id="ai" role="switch" aria-checked="false">Tambahkan Label AI</button>'+
          '<button id="boost" role="switch" aria-checked="false">Promosikan postingan</button>'+
          '<button onclick="posts++">Posting</button><button onclick="posts++">Jadwalkan</button>';
        copy.innerText=mode==='stale'?'unrelated':text;
        ai.onclick=()=>ai.ariaChecked=String(ai.ariaChecked!=='true');
        if(split) {
            editor.children[1].remove();
            copy.remove();
            preview.innerHTML='<div>Pratinjau</div><canvas></canvas><div id="reel"></div>';
            const render=()=>{
                const name=mode==='split-account'?'Someone Else':'Test Studio';
                const disclosure=ai.ariaChecked==='true'?'Konten AI\n':'';
                reel.innerText=name+'\n'+disclosure+(mode==='split-stale'?'wrong':text);
            };
            render();
            ai.onclick=()=>{ai.ariaChecked='true';setTimeout(render,300)};
            editor.insertAdjacentHTML('beforeend','<button>Bagikan ke grup<br>'+
                (mode==='split-group'?'Other group':'Nonaktif')+'</button>');
        }
        if(mode==='extra') editor.insertAdjacentHTML('beforeend','<div role="switch" aria-checked="true">Instagram</div>');
        if(mode.startsWith('audience')) value.innerText='Teman';
        aud.onclick=()=>{
            opened++;
            panel.insertAdjacentHTML('beforeend','<div role="dialog" id="choices">'+
                '<label>Publik<input type="radio" name="a" id="pub"></label>'+
                '<label>Teman<input type="radio" name="a" checked></label>'+
                '<button id="save">Selesai</button></div>');
            if(mode==='audience-wrong') pub.disabled=true;
            save.onclick=()=>{
                if(pub.checked) setTimeout(()=>value.innerText='Publik',250);
                choices.remove();
            };
        };
    };
};
</script>"""

SETUP = """
goto_url(origin+'/profile.php?id=42')
wait_for_element('a[aria-label]',timeout=8)
options = dict(cdp=cdp, account='/profile.php?id=42', name='Test Studio',
               profile_target=current_tab()['targetId'], video=video, caption=caption,
               ai_label=True, audience='Publik')
new_tab()
def fresh(mode=''):
    goto_url(origin+'/reels/create')
    wait_for_element('#menu', timeout=8)
    js('mode='+repr(mode))
"""

CHECKS = """
assert js('[early,advances,menu.ariaExpanded,ai.ariaChecked,boost.ariaChecked]')==[0,1,'false','true','false']
assert js('copy.innerText').split()==caption.split()
fresh()
assert step(account='/profile.php?id=43')=='account_mismatch'
assert step(name='Other')=='account_mismatch'
assert js('profile.hidden')
js("editor.insertAdjacentHTML('beforeend','<input type=checkbox checked>Instagram')")
assert step()=='extra_destination' and counts()==[0,0,0]
fresh()
js("picker.after(picker.cloneNode())")
assert step()=='picker_unconfirmed' and counts()==[0,0,0]
fresh()
js("panel.firstChild.innerText='Buat cerita'")
assert step()=='no_editor' and counts()==[0,0,0]
for mode,expected in [('split','prepared'),('split-wrong','file_unconfirmed'),('split-time','file_unconfirmed'),
                      ('split-group','extra_destination'),('split-account','account_mismatch'),
                      ('split-stale','caption_unconfirmed'),('thumbnail','prepared'),
                      ('audience','prepared'),('audience-wrong','audience_mismatch'),
                      ('switch','account_mismatch'),('wrong','file_unconfirmed'),('extra','extra_destination'),
                      ('spinner','upload_error'),('stale','caption_unconfirmed'),('reverted','caption_unconfirmed')]:
    fresh(mode)
    status=step()
    assert status==expected and counts()==[1,0,0], (mode,status,counts())
    assert not js('early') and js('opened')==int(mode.startswith('audience'))
    if mode=='audience': assert js('value.innerText')=='Publik'
    if mode=='split': assert js('reel.innerText').split()==('Test Studio Konten AI '+caption).split()
    if mode in ('switch','wrong','spinner','reverted'): assert not js('advances')
    assert step()!='prepared' and counts()==[1,0,0]
"""
