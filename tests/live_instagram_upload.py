"""Exercise the Instagram package without sending media to Instagram."""
import unittest

from reel_fixture import exercise


class Instagram(unittest.TestCase):
    def test_photo_and_reel(self):
        exercise(self, 'instagram', ['https://www.instagram.com'], {'/studio/': PAGE}, SETUP, CHECKS)


PAGE = r"""<!doctype html>
<nav><a role="link" href="/studio/" id="owner"><img alt="Foto profil studio"></a>
<a role="link" href="#"><svg width="40" height="30" aria-label="Postingan baru"></svg></a></nav>
<main><a href="/accounts/edit/">Edit profil</a><input type="file" id="decoy"></main>
<div role="dialog" aria-modal="true" id="dialog">
  <div>Buat postingan baru</div><button>Pilih dari komputer</button>
  <input type="file" id="picker" hidden accept="image/jpeg,image/png,video/mp4">
</div>
<script>
let changes=0,posts=0,mode='',original=0;
function compose(reel) {
    dialog.innerHTML = '<div>'+(reel?'Reel baru':'Buat postingan baru')+'</div>'+
        '<div>studio</div><div role="textbox" contenteditable="true" aria-label="Tambahkan keterangan…"></div>'+
        '<input type=checkbox role=switch aria-label="Tambahkan label AI" aria-checked=false id="ai">'+
        '<button aria-expanded=false id="also">Bagikan ke</button><button onclick="posts++">Bagikan</button>';
    ai.onclick = () => ai.setAttribute('aria-checked',String(ai.checked));
    also.onclick = () => {
        also.setAttribute('aria-expanded','true');
        if(mode==='extra') dialog.insertAdjacentHTML('beforeend','<input type=checkbox checked>Facebook');
    };
    if(mode==='wrong-kind') dialog.firstChild.innerText='Foto';
    if(mode==='stale') dialog.querySelector('[contenteditable]').onblur=e=>
        setTimeout(()=>e.target.innerText='other',30);
}
picker.onchange=()=>{
    changes++;
    const file=picker.files[0], reel=file.type.startsWith('video');
    const media=document.createElement(reel?'video':'img');
    media.muted=true;
    media.src=URL.createObjectURL(file);
    dialog.innerHTML = '<div>Pangkas</div><div id="frame" style="width:160px;height:160px;overflow:hidden"></div>'+
        '<button id="crop"><svg width="25" height="25" aria-label="Pilih pangkas"></svg></button>'+
        '<div role="button" hidden id="ratio">Asli</div><div role="button" id="nextBtn">Selanjutnya</div>';
    frame.append(media);
    if(mode==='switch') owner.href='/other/';
    crop.onclick=()=>ratio.hidden=!ratio.hidden;
    ratio.onclick=()=>{
        original++;
        if(mode!=='square') frame.style.width='90px';
        ratio.hidden=true;
    };
    nextBtn.onclick=()=>{
        dialog.innerHTML='<div>Edit</div><button id="done">Selanjutnya</button>';
        done.onclick=()=>compose(reel);
    };
};
</script>"""

SETUP = """
options = dict(cdp=cdp, account='/studio/', video=video, caption=caption, ai_label=True)
def fresh(mode=''):
    goto_url(origin+'/studio/')
    wait_for_element('#owner', timeout=8)
    js('mode='+repr(mode))
"""

CHECKS = """
assert js('[original,ai.checked,also.ariaExpanded]') == [1,True,'true']
assert js("document.querySelector('[contenteditable]').innerText").split() == caption.split()
fresh()
assert resolve_control(js,site,'buka_postingan',account='/studio/')['status']=='matched'
assert step(account='/someone/') == 'account_mismatch'
js("picker.after(picker.cloneNode())")
assert step() == 'picker_unconfirmed' and counts() == [0,0,0]
fresh()
assert step('siapkan_postingan',image=image,caption='',ai_label=False)=='prepared'
assert counts()==[1,0,0] and not js('ai.checked')
fresh()
assert step(caption='')=='prepared' and counts()==[1,0,0]
fresh()
js("dialog.insertAdjacentHTML('beforeend','<input type=checkbox checked>Facebook')")
result=step()
assert result=='extra_destination' and counts()==[0,0,0], (result,counts())
fresh()
js("dialog.after(dialog.cloneNode(true))")
assert step()=='ambiguous_editor' and counts()==[0,0,0]
fresh()
assert step('siapkan_postingan',image=video)=='invalid_image' and counts()==[0,0,0]
for mode,expected in [('switch','account_mismatch'),('square','crop_unconfirmed'),
                      ('extra','extra_destination'),('wrong-kind','kind_unconfirmed'),
                      ('stale','caption_unconfirmed')]:
    fresh(mode)
    status=step()
    assert status==expected and counts()==[1,0,0], (mode,status,counts())
"""
