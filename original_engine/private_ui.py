"""Local and Mini App UI. Only trusted static markup; private context is rendered via textContent."""

_SHELL = """<!doctype html>
<html lang="id"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Original Chrome · Privat</title>
<style nonce="NONCE">
:root{color-scheme:light dark;--bg:#eff4f2;--card:white;--ink:#132f2a;--muted:#506963;
--edge:#d3dfda;--accent:#006b55;--fg:white;--light:#e2f4ed;--danger:#a33822}
@media(prefers-color-scheme:dark){:root{--bg:#101c1b;--card:#182a26;--ink:#f1f6f4;--muted:#abc6bd;
--edge:#38534b;--accent:#8ce5c3;--fg:#132f2a;--light:#1c4034;--danger:#ffac98}}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;min-height:100vh;min-height:100dvh;padding: max(16px,env(safe-area-inset-top)) 14px
max(18px,env(safe-area-inset-bottom));display:flex;align-items:safe center;justify-content:center;
font:16px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--ink);background:var(--bg)}
main{width:min(100%,434px);padding:clamp(18px,5vw,28px);background:var(--card);border-radius:22px;
border:1px solid var(--edge);box-shadow:0 8px 26px #143c3210;overflow-wrap:anywhere}
header,dl>div{display:flex;align-items:center;justify-content:space-between;gap:10px}
header{font-size:14px;font-weight:650}
svg{vertical-align:middle;margin:-3px 6px 0 0;color:var(--accent)}
time{font-variant-numeric:tabular-nums;background:var(--light);padding:4px 10px;
color:var(--accent);border-radius:20px}
time.urgent,button.danger{color:var(--danger)}
h1{margin:19px 0 5px;font-size:25px;line-height:1.18;letter-spacing:-.6px}
p{font-size:14px;color:var(--muted);margin:6px 0 0}
dl{background:var(--bg);padding:13px 14px;border-radius:14px;margin:18px 0}
dl>div{align-items:baseline;font-size:14px}
dl>div+div{margin-top:5px}
dt{color:var(--muted)}
dd{margin:0;text-align:right;font-weight:550;unicode-bidi:isolate}
label{font-size:14px;font-weight:600}
button,input{font:inherit;width:100%;min-height:46px;padding:10px 13px;border:1px solid var(--edge);
border-radius:12px;background:var(--card);color:var(--ink)}
input{display:block;margin:6px 0 14px;min-height:50px;letter-spacing:2px}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
button{font-size:15px;font-weight:600;cursor:pointer}
button:active{transform:translateY(1px)}
button.primary{background:var(--accent);color:var(--fg);border-color:var(--accent)}
button.selected{color:var(--accent);background:var(--light);border-color:var(--accent)}
button.cancel{color:var(--muted);border:none}
.actions,section{display:grid;gap:8px}
section{margin-top:16px}
</style></head>
<body><main>
<header><span><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
stroke-width="2" aria-hidden="true"><rect x="4" y="10" width="16" height="12" rx="3"/>
<path d="M7 10V7a5 5 0 0 1 10 0v3M12 15v3"/></svg>Original Chrome</span>
<time aria-label="Sisa waktu" hidden></time></header>
<h1>Input privat</h1><p id="scope" role="status">Memeriksa permintaan…</p>
<dl hidden></dl>
<form hidden autocomplete="off" method="post">
<label><span id="label">Nilai privat</span>
<input type="password" autocomplete="off" spellcheck="false" autocapitalize="off"
 autocorrect="off" maxlength="8192" required></label>
<div class="actions">
<button class="primary" value="use">Pakai sekali</button>
<button value="save" hidden>Pakai dan simpan</button>
<button value="stored" hidden formnovalidate>Pakai yang tersimpan</button>
<button value="generate" hidden formnovalidate>Buat sandi dan simpan</button>
<button value="manage" type="button" hidden>Kelola item lokal</button>
<button value="prepare_update" type="button" hidden>Perbarui di Mac</button>
<button value="prepare_delete" type="button" hidden class="danger">Hapus dari Mac</button>
<button value="update" hidden class="primary">Konfirmasi pembaruan</button>
<button value="delete" hidden class="danger" formnovalidate>Ya, hapus item ini</button>
<button value="back" type="button" hidden>Kembali</button>
<button class="cancel" value="cancel" formnovalidate>Batal</button>
</div></form>
</main>
<script nonce="NONCE">
(async()=>{
 const form=document.querySelector('form'), field=document.querySelector('input');
 const scope=document.getElementById('scope'), heading=document.querySelector('h1');
 const details=document.querySelector('dl'), clock=document.querySelector('time');
 let approval=null;
 __LAUNCH__
 history.replaceState(null,'','/');
 function remaining(s){
   clock.hidden=false;
   clock.classList.toggle('urgent',s<=30);
   clock.textContent=Math.floor(s/60)+':'+String(s%60).padStart(2,'0');
 }
 function clear(){
   field.value=''; approval=null; form.hidden=true; details.replaceChildren(); details.hidden=true;
   clock.hidden=true; key='';
 }
 function row(label,value){
   if(!value)return;
   const line=document.createElement('div'), term=document.createElement('dt'), info=document.createElement('dd');
   term.textContent=label;info.textContent=value;
   line.append(term,info); details.append(line);details.hidden=false;
 }
 async function send(action,value,keepalive=false) {
   const stop=new AbortController(), timer=setTimeout(()=>stop.abort(),action==='status'?3500:12000);
   try{
     const response=await fetch('/input',{method:'POST',cache:'no-store',credentials:'omit',keepalive,
        signal:stop.signal,headers:{'Content-Type':'application/json','X-Private-Request':key},
        body:JSON.stringify({action,value})});
     if(!response.ok)throw Error();
     return await response.text();
   }finally{clearTimeout(timer)}
 }
 let d;
 try{d=JSON.parse(await send('describe'))}
 catch{clear();scope.textContent='Permintaan tidak tersedia. Periksa koneksi ke Mac atau minta formulir baru.';return}
 __PANEL__
 if(!d.seconds){clear();scope.textContent='Waktu habis.';return}
 const names={password:'Kata sandi',passphrase:'Frasa sandi',otp:'Kode sekali pakai',
              pin:'PIN',token:'Token',api_key:'Kunci API'};
 const purpose={login:'Masuk',signup:'Pendaftaran',verification:'Verifikasi',
                document:'Buka dokumen',settings:'Pengaturan'};
 heading.textContent=purpose[d.purpose]||'Input privat';
 scope.textContent='Periksa tujuan. Nilai tidak dikirim ke chat.';
 row('Situs',d.origin);row('Perangkat',d.device==='local'?'Mac ini':d.device);
 row('Profil Chrome',d.profile);row('Akun',d.account_hint);
 row('Penyimpanan',d.storage_location);
 row('Proyek',d.project);row('Kolom',d.field);row('Label lokal',d.label);
 document.getElementById('label').textContent=names[d.kind]||'Nilai privat';
 const headingText=heading.textContent,scopeText=scope.textContent;
 const label=document.getElementById('label'),fieldText=label.textContent;
 const button=name=>form.querySelector('[value='+name+']');
 const first=['use',...['save','stored','generate','manage'].filter(a=>d[a])];
 let stage='input',changing=false;
 function show(where){
   stage=where;
   const actions=where==='input'?first:
     where==='manage'?['prepare_update','prepare_delete','back']:[where,'back'];
   for(const el of form.querySelectorAll('button')){
     el.disabled=el.hidden=el.value!=='cancel'&&!actions.includes(el.value);
   }
   field.value='';
   field.disabled=field.closest('label').hidden=!['input','update'].includes(where);
   label.textContent=where==='update'?'Nilai baru untuk item lokal':fieldText;
   heading.textContent=({manage:'Kelola item lokal',update:'Perbarui item ini?',delete:'Hapus item ini?'})[where]||headingText;
   scope.textContent=where==='input'?scopeText:
     where==='delete'?'Item dengan label di bawah akan dihapus dari Keychain Mac. Situs tidak diubah.':
     'Perubahan hanya berlaku di Keychain Mac. Formulir situs tidak akan diisi atau dikirim.';
 }
 show('input');
 let active=true, polling=false;
 const end=Date.now()+1000*d.seconds;
 function close(message){
    active=false;
    clearInterval(timer);
    clear();
    scope.textContent=message;
 }
 const timer=setInterval(()=>{
   const seconds=Math.ceil((end-Date.now())/1000);
   if(seconds<=0)close('Waktu habis. Minta formulir baru untuk melanjutkan.');
   else remaining(seconds);
 },500);
 remaining(d.seconds);
 const check=setInterval(async()=>{
   if(!active){clearInterval(check);return}
   if(polling)return;
   polling=true;
   try{
     const result=await send('status');
     if(active && result!=='waiting')close('Permintaan sudah berakhir.');
   }catch{if(active)close('Koneksi terputus. Input dihapus dari formulir.')}
   finally{polling=false}
 },1500);
 addEventListener('pagehide',()=>{
   if(active)send('cancel',undefined,true).catch(()=>{});
   close('Formulir ditutup.');
 });
 if(d.manage){
   button('manage').onclick=()=>{if(active&&!changing)show('manage')};
   for(const action of ['prepare_update','prepare_delete','back'])button(action).onclick=async()=>{
     if(!active||changing)return;
     changing=true;
     field.value='';
     try{
       if(action==='back'){
         if(approval && await send('back')!=='waiting')throw Error();
         approval=null;
         if(active)show('input');
       }else{
         const reply=await send(action);
         if(!active)return;
         if(!reply.startsWith('confirm:'))throw Error();
         approval=reply.slice(8);
         show(action.slice(8));
       }
     }catch{if(active)close('Konfirmasi tidak tersedia. Tidak ada tindakan baru.')}
     finally{changing=false}
   };
 }
 form.onsubmit=async event=>{
   event.preventDefault();
   if(!active)return;
   const action=event.submitter?.value||'use';
   if(action!=='cancel'&&(changing||button(action)?.disabled||
       (stage!=='input'&&(action!==stage||!approval))))return;
   const data=action==='update'?{confirmation:approval,replacement:field.value}:
      action==='delete'?{confirmation:approval}:['use','save'].includes(action)?field.value:undefined;
   const response=send(action,data);
   close('Memeriksa hasil…');
   const status={used:'Input telah digunakan. Hasil situs diperiksa terpisah.',
     updated:'Item di Keychain Mac diperbarui. Situs tidak diubah.',
     deleted:'Item di Keychain Mac dihapus. Situs tidak diubah.',
     locked:'Keychain Mac terkunci. Situs tidak diubah.',
     not_found:'Item lokal tidak ditemukan. Situs tidak diubah.',
     keychain_unavailable:'Keychain Mac tidak tersedia. Situs tidak diubah.',
     cancelled:'Dibatalkan.',expired:'Waktu habis.',inactive:'Permintaan sudah berakhir.',
     destination_changed:'Tujuan berubah. Nilai tidak digunakan.'};
   try{scope.textContent=status[await response]||'Hasil belum terkonfirmasi. Periksa status tugas.'}
   catch{scope.textContent='Koneksi terputus. Periksa status tugas sebelum mencoba lagi.'}
 };
 form.hidden=false;
})();
</script></body></html>"""

_MINI_LAUNCH = """let key=new URLSearchParams(location.hash.slice(1)).get('tgWebAppData')||'';
addEventListener('hashchange',()=>{
 if(new URLSearchParams(location.hash.slice(1)).has('tgWebAppData')){
   if(key)send('cancel',undefined,true).catch(()=>{});
   clear();location.reload();
 }
});"""

_PANEL = """key=d.access;delete d.access;
if(d.panel){
 const box=document.createElement('section');
 details.after(box);
 heading.textContent='Status tugas';
 scope.setAttribute('role','status');
 const progress={checking:'Memeriksa hasil',not_ready:'Menunggu hasil situs',
    verification_pending:'Menunggu verifikasi di situs',child_pending:'Ada jendela popup',
    dialog_pending:'Ada dialog terbuka',paused:'Dijeda',idle:'Aktif',disconnected:'Sasaran tidak tersedia',
    unconfirmed:'Hasil belum terverifikasi'};
 let busy=false, ended=false, notice='', snapshot='', viewEpoch=0;
 const expired='Akses panel berakhir. Buka lagi tautan status jika tugas masih berjalan.';
 function hideView(){
    viewEpoch++; snapshot=''; notice='';
    box.replaceChildren(); details.replaceChildren(); details.hidden=true; clock.hidden=true;
    scope.textContent='Menunggu status terbaru…';
 }
 function finish(message){
    if(ended)return;
    ended=true;clear();box.replaceChildren();scope.textContent=message;
 }
 function button(label,action,data,style=''){
   const el=document.createElement('button');
   el.textContent=label; el.dataset.action=action;el.className=style;el.type='button';box.append(el);
   if(action==='select')el.setAttribute('aria-pressed',String(style==='selected'));
   el.onclick=async()=>{
     if(busy||ended||document.hidden||!el.isConnected)return;
     busy=true;box.replaceChildren();notice='';snapshot='';
     try{
       const result=await send(action,data);
       if(result==='stopped')finish('Tugas dihentikan.');
       else if(result==='inactive')finish(expired);
       else if(result==='reconcile')notice='Masih dijeda. Periksa tab tugas, popup, dan dialog di Chrome.';
       else if(['unavailable','unknown_tab','stale'].includes(result))
          notice='Status berubah. Periksa lagi sebelum memilih tindakan.';
     }catch{finish('Koneksi terputus. Buka kembali tautan status jika tugas dijeda.')}
     finally{busy=false}
     if(!ended)refresh();
   };
 }
 async function refresh(){
   if(ended||busy||document.hidden)return;
   busy=true;
   const updating=viewEpoch;
   try{
     const raw=await send('status');
     if(ended||document.hidden||updating!==viewEpoch)return;
     if(raw==='inactive'){finish(expired);return}
     const r=JSON.parse(raw);
     remaining(r.remaining);
     const next=JSON.stringify({...r,remaining:0});
     if(snapshot===next)return;
     snapshot=next;
     details.replaceChildren();
     row('Profil Chrome',d.profile);
     row('Koneksi',r.connected?'Terhubung':'Terputus');
     row('Tahap',progress[r.attention]||'Memeriksa status');
     row('Tampilan',!r.connected?'Tidak tersedia':r.private?'Privat · disembunyikan':'Status saja');
     const selected=r.tabs.find(t=>t.view);
     if(r.connected&&selected)row('Pilihan',(selected.child?'Popup ':'Tab ')+selected.slot);
     scope.textContent=!r.connected?'Sasaran terputus. Tugas tidak dialihkan ke tab lain.':
       notice||(r.selection_lost?'Tab pilihan ditutup. Pilih tab lain untuk melihat status.':
       r.phase==='paused'?'Dijeda. Lanjutkan hanya setelah selesai di Chrome.':
       r.phase==='unconfirmed'?'Periksa hasil sebelumnya. Tindakan tidak diulang.':
       'Memilih tab tidak mengubah sasaran tugas.');
     box.replaceChildren();
     for(const t of r.tabs)button((t.child?'Popup ':'Tab ')+t.slot+
       (t.current?' · sasaran tugas':''),'select',{revision:r.revision,slot:t.slot},t.view?'selected':'');
     if(r.connected&&r.phase!=='unconfirmed')button(r.phase==='paused'?'Lanjutkan pemeriksaan':'Jeda untuk memakai Chrome',
       r.phase==='paused'?'resume':'pause',{revision:r.revision},'primary');
     button('Hentikan tugas','stop',{revision:r.revision},'danger');
   }catch{finish('Koneksi terputus atau tugas selesai. Buka lagi tautan status jika tugas dijeda.')}
   finally{busy=false}
 }
 document.addEventListener('visibilitychange',()=>{
   if(ended)return;
   hideView();
   if(!document.hidden)refresh();
 });
 addEventListener('offline',()=>finish('Koneksi terputus. Buka kembali tautan status jika tugas dijeda.'));
 addEventListener('pagehide',()=>{
   if(!ended)send('cancel',undefined,true).catch(()=>{});
   finish('Panel ditutup.');
 });
 await refresh();const timer=setInterval(()=>ended?clearInterval(timer):refresh(),1200);
 return;
}"""

LOCAL_PAGE = _SHELL.replace('__LAUNCH__', 'let key=location.hash.slice(1);').replace('__PANEL__', '')
MINI_PAGE = _SHELL.replace('__LAUNCH__', _MINI_LAUNCH).replace('__PANEL__', _PANEL)
