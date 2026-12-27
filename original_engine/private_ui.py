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
@media(min-width:420px){
body.desktop{padding:12px}
.desktop main{padding:18px}
.desktop h1{margin:12px 0 4px;font-size:23px}
.desktop dl{margin:12px 0;padding:10px 12px}
.desktop dl>div+div{margin-top:3px}
.desktop input{margin:4px 0 12px;min-height:46px}
.desktop .actions{grid-template-columns:repeat(2,minmax(0,1fr))}
.desktop button{min-height:44px;padding:8px 6px;font-size:14px}
.desktop button.cancel:nth-child(odd of :not([hidden])){grid-column:1/-1}
}
section{margin-top:16px}
figure{margin:16px 0;border:1px solid var(--edge);border-radius:14px;overflow:hidden}
figcaption{padding:9px 12px;font-size:13px;font-weight:600}
canvas{display:block;width:100%;max-height:45vh;object-fit:contain;background:var(--bg)}
figure p{padding:8px 12px;font-size:12px;margin:0}
.watch{padding:16px;align-self:flex-start}
.watch h1{font-size:21px;margin-top:10px}
.watch dl{margin:12px 0;padding:9px 12px}
.watch dl>div+div{margin-top:2px}
.watch figure,.watch section{margin:12px 0 0}
.watch section{grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
.watch button{font-size:14px;padding:7px}
.watch button:not([data-action=select]){grid-column:1/-1}
.watch button small{display:block;font-weight:500}
.reading{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;padding:10px}
.reading:empty{display:none}
.watch .reading button[data-action]{grid-column:auto}
.watch .reading button[data-kind=down]:first-child,
.watch .reading button[data-kind=up]:not(:has(+[data-kind=down])),
.watch .reading button[data-kind=expand],.watch .reading button[data-kind=collapse],
.watch .reading button[data-kind=follow]{grid-column:1/-1}
.reading button{color:var(--accent);background:var(--light);border-color:transparent}
.watch figure.manual{border-color:var(--accent)}
.viewport{position:relative}
.spots{position:absolute;inset:0;pointer-events:none}
.watch .spots button{position:absolute;width:max-content;min-width:44px;min-height:44px;
font-size:13px;line-height:1.15;white-space:nowrap;padding:6px 10px;border-radius:12px;
border:2px solid var(--card);background:var(--accent);color:var(--fg);pointer-events:auto;
box-shadow:0 1px 4px #0003}
.manual figcaption{color:var(--accent);background:var(--light)}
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
 autocorrect="off" maxlength="8192" disabled required></label>
<div class="actions">
<button class="primary" value="use">Pakai sekali</button>
<button value="save" hidden>Pakai dan simpan</button>
<button value="google_save" hidden>Pakai dan simpan di Google Password Manager</button>
<button value="google_update" hidden>Pakai dan perbarui sandi yang ada di Google Password Manager</button>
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
(()=>{
 // Telegram may park its WebView while the page itself is still visible.
 // A visible event from one source cannot release a hold from another.
 let hostHidden=false, frozen=false, visibility=()=>{}, retire=()=>{};
 // An empty '#' also signals a new destination, even before hashchange runs.
 const hidden=()=>document.hidden||hostHidden||frozen||location.href.includes('#');
 // A WebView can synthesize a click at the release position after the
 // original button has been replaced. Never transfer that gesture to a
 // newer offer, task or form. Keyboard activation has no pointer count.
 let pressed=null;
 const disarm=()=>{pressed=null};
 const buttonAt=e=>e.target.closest?.('button');
 document.addEventListener('pointerdown',e=>{
   pressed=e.isPrimary&&e.button===0&&!hidden()?buttonAt(e):null;
 },true);
 document.addEventListener('pointercancel',disarm,true);
 document.addEventListener('click',e=>{
   const start=pressed, end=buttonAt(e);
   disarm();
   if(end&&e.detail>0&&(start!==end||hidden())){
     e.preventDefault();
     e.stopImmediatePropagation();
   }
 },true);
 document.addEventListener('visibilitychange',()=>visibility());
 document.addEventListener('freeze',()=>{frozen=true;visibility()});
 document.addEventListener('resume',()=>{frozen=false;visibility()});
 __LAUNCH__

 // Each launch owns a separate DOM, grant, timer set and response handlers.
 // Only the visibility holds live as long as the containing document.
 async function render(key,buttonId){
 const form=document.querySelector('form');
 let field=document.querySelector('input');
 const blank=field.cloneNode(false);
 function resetField(){
   // Chrome's editor can redo an abandoned value after .value='' on a reused
   // control. Clear and retire that editor; never clone the edited node.
   field.value='';field.disabled=true;
   const next=blank.cloneNode(false);
   field.replaceWith(next);field=next;
 }
 const scope=document.getElementById('scope'), heading=document.querySelector('h1');
 const details=document.querySelector('dl'), clock=document.querySelector('time');
 let approval=null;
 visibility=conceal;
 function remaining(s){
   clock.hidden=false;
   clock.classList.toggle('urgent',s<=30);
   clock.textContent=Math.floor(s/60)+':'+String(s%60).padStart(2,'0');
 }
 function conceal(){
   // A retired claim can still finish after the next view is mounted.
   if(form.isConnected)disarm();
   resetField(); approval=null; form.hidden=true;
   details.replaceChildren(); details.hidden=true; clock.hidden=true;
 }
 function clear(){conceal();key=''}
 function row(label,value){
   if(!value)return;
   const line=document.createElement('div'), term=document.createElement('dt'), info=document.createElement('dd');
   term.textContent=label;info.textContent=value;
   line.append(term,info); details.append(line);details.hidden=false;
 }
 async function send(action,value,keepalive=false) {
   const stop=new AbortController(), timer=setTimeout(()=>stop.abort(),action==='preview'?1400:['status','resync'].includes(action)?3500:12000);
   try{
     const response=await fetch('/input',{method:'POST',cache:'no-store',credentials:'omit',redirect:'error',keepalive,
        signal:stop.signal,headers:{'Content-Type':'application/json','X-Private-Request':key},
        body:JSON.stringify({action,value})});
     if(response.status===403&&['resume_input','resync','status'].includes(action))return 'inactive';
     if(response.status===403&&action==='describe'&&buttonId)throw Error('inactive');
     if(!response.ok)throw Error();
     return await response.text();
   }finally{clearTimeout(timer)}
 }
 let d, departed=false, leave=()=>{};
 const events=new AbortController();
 const listen=(name,handler)=>addEventListener(name,handler,{signal:events.signal});
 retire=()=>{
    if(departed)return;
    departed=true;events.abort();leave();clear();
    scope.textContent='Formulir ditutup.';
 };
 listen('pagehide',retire);
 if(!key){clear();scope.textContent='Permintaan tidak tersedia.';return}
 // A delayed reply must not give the form a new lifetime on arrival.
 const requested=performance.now(), wallStart=Date.now();
 try{d=JSON.parse(await send('describe',buttonId))}
 catch(error){
   clear();
   scope.textContent=!buttonId?'Permintaan tidak tersedia. Periksa koneksi ke Mac atau minta formulir baru.':
      error.message==='inactive'?'Permintaan tidak tersedia. Tombol ini tidak aktif untuk sesi ini.':
      'Permintaan tidak tersedia. Periksa koneksi ke Mac.';
   return;
 }
 if(!d.access){clear();scope.textContent='Permintaan tidak tersedia.';return}
 key=d.access;delete d.access;
 if(departed){
    send('cancel',undefined,true).catch(()=>{});clear();return;
 }
 // Keep the wall clock for sleep, but a clock rollback cannot extend
 // the server's budget. Visibility changes never restart either clock.
 const millis=()=>d.remaining_ms-Math.max(performance.now()-requested,Date.now()-wallStart);
 __PANEL__
 if(!d.remaining_ms){clear();scope.textContent='Waktu habis.';return}
 const names={password:'Kata sandi',passphrase:'Frasa sandi',otp:'Kode sekali pakai',
              pin:'PIN',token:'Token',api_key:'Kunci API'};
 const purpose={login:'Masuk',signup:'Pendaftaran',verification:'Verifikasi',
                document:'Buka dokumen',settings:'Pengaturan'};
 const headingText=purpose[d.purpose]||'Input privat',scopeText='Periksa tujuan. Nilai tidak dikirim ke chat.';
 const label=document.getElementById('label'),fieldText=names[d.kind]||'Nilai privat';
 const button=name=>form.querySelector('[value='+name+']');
 const first=['use',...['save','stored','generate','manage'].filter(a=>d[a])];
 if(['google_save','google_update'].includes(d.manager))first.push(d.manager);
 let stage='input',changing=false;
 function show(where){
   disarm();stage=where;
   const actions=where==='input'?first:
     where==='manage'?['prepare_update','prepare_delete','back']:[where,'back'];
   for(const el of form.querySelectorAll('button')){
     el.disabled=el.hidden=el.value!=='cancel'&&!actions.includes(el.value);
   }
   resetField();
   field.disabled=field.closest('label').hidden=!['input','update'].includes(where);
   label.textContent=where==='update'?'Nilai baru untuk item lokal':fieldText;
   heading.textContent=({manage:'Kelola item lokal',update:'Perbarui item ini?',delete:'Hapus item ini?'})[where]||headingText;
   scope.textContent=where==='input'?scopeText:
     where==='delete'?'Item dengan label di bawah akan dihapus dari Keychain Mac. Situs tidak diubah.':
     'Perubahan hanya berlaku di Keychain Mac. Formulir situs tidak akan diisi atau dikirim.';
 }
 let active=true, polling=false, suspended=false, revision=0;
 const left=()=>Math.ceil(millis()/1000);
 const expired='Waktu habis. Minta formulir baru untuk melanjutkan.';
 const offline='Koneksi terputus. Input dihapus dari formulir.';
 const usable=()=>active&&!suspended&&!hidden()&&left()>0;
 function close(message){
    if(!active)return;
    active=false;
    clearTimeout(expiry);
    clearInterval(timer);
    clear();
    scope.textContent=message;
 }
 function reveal(){
   if(left()<=0){close(expired);return}
   suspended=false;
   row('Situs',d.origin);row('Perangkat',d.device==='local'?'Mac ini':d.device);
   row('Profil Chrome',d.profile);row('Akun',d.account_hint);
   row('Penyimpanan',d.storage_location);
   row('Proyek',d.project);row('Kolom',d.field);row('Label lokal',d.label);
   show('input');remaining(left());form.hidden=false;
 }
 function suspend(){
   if(!active)return;
   revision++;suspended=true;conceal();
   heading.textContent='Input privat';scope.textContent='Memeriksa kembali permintaan…';
 }
 async function restore(){
   if(!active||!suspended||hidden()||changing)return;
   if(left()<=0){close(expired);return}
   changing=true;
   const version=revision;
   try{
     const result=await send('resume_input');
     if(!active||hidden()||version!==revision)return;
     if(result==='waiting')reveal();
     else close(result==='destination_changed'?'Tujuan berubah. Nilai tidak digunakan.':
                result==='expired'?expired:'Permintaan sudah berakhir.');
   }catch{if(version===revision)close(offline)}
   finally{
     changing=false;
     if(version!==revision)restore();
   }
 }
 const expiry=setTimeout(()=>close(expired),Math.max(0,millis()));
 const timer=setInterval(()=>{
   if(left()<=0)close(expired);
   else if(!suspended)remaining(left());
 },500);
 const check=setInterval(async()=>{
   if(!active){clearInterval(check);return}
   if(polling||!usable())return;
   const version=revision;
   polling=true;
   try{
     const result=await send('status');
     if(active && version===revision && result!=='waiting')close('Permintaan sudah berakhir.');
   }catch{if(version===revision)close(offline)}
   finally{polling=false}
 },1500);
 visibility=()=>hidden()?suspend():restore();
 listen('offline',()=>{suspend();restore()});
 leave=()=>{
   clearInterval(check);
   if(active)send('cancel',undefined,true).catch(()=>{});
   close('Formulir ditutup.');
 };
 if(d.manage){
   button('manage').onclick=()=>{if(usable()&&!changing)show('manage')};
   for(const action of ['prepare_update','prepare_delete','back'])button(action).onclick=async()=>{
     if(!usable()||changing)return;
     const version=revision;
     changing=true;
     resetField();
     try{
       if(action==='back'){
         if(approval && await send('back')!=='waiting')throw Error();
         approval=null;
         if(usable()&&version===revision)show('input');
       }else{
         const reply=await send(action);
         if(!usable()||version!==revision)return;
         if(!reply.startsWith('confirm:'))throw Error();
         approval=reply.slice(8);
         show(action.slice(8));
       }
     }catch{if(active)close('Konfirmasi tidak tersedia. Tidak ada tindakan baru.')}
     finally{changing=false;restore()}
   };
 }
 form.onsubmit=async event=>{
   event.preventDefault();
   if(!usable())return;
   const action=event.submitter?.value||'use';
   if(action!=='cancel'&&(changing||button(action)?.disabled||
       (stage!=='input'&&(action!==stage||!approval))))return;
   const data=action==='update'?{confirmation:approval,replacement:field.value}:
      action==='delete'?{confirmation:approval}:['use','save','google_save','google_update'].includes(action)?field.value:undefined;
   const response=send(action,data);
   close('Memeriksa hasil…');
   const status={used:'Input telah digunakan. Hasil situs diperiksa terpisah.',
     updated:'Item di Keychain Mac diperbarui. Situs tidak diubah.',
     deleted:'Item di Keychain Mac dihapus. Situs tidak diubah.',
     locked:'Keychain Mac terkunci. Situs tidak diubah.',
     not_found:'Item lokal tidak ditemukan. Situs tidak diubah.',
     keychain_unavailable:'Keychain Mac tidak tersedia. Situs tidak diubah.',
     site_changed:'Halaman berubah. Input tidak digunakan. Hasil situs diperiksa terpisah.',
     cancelled:'Dibatalkan.',expired:'Waktu habis.',inactive:'Permintaan sudah berakhir.',
     destination_changed:'Tujuan berubah. Nilai tidak digunakan.'};
   try{scope.textContent=status[await response]||'Hasil belum terkonfirmasi. Periksa status tugas.'}
   catch{scope.textContent='Koneksi terputus. Periksa status tugas sebelum mencoba lagi.'}
 };
 // A link can be opened long after issuance. Check the live destination before
 // the first display too, not just when returning from a hidden tab.
 suspend();restore();
 }
})();
</script></body></html>"""

_MINI_LAUNCH = """const pristine=document.querySelector('main').cloneNode(true);
pristine.querySelector('h1').textContent='Tugas Chrome';
// Native Mini App callbacks carry only visibility here, never actions or identity.
function hostEvent(type,data){
 if(type!=='visibility_changed'||typeof data?.is_visible!=='boolean')return;
 if(hostHidden===!data.is_visible)return;
 hostHidden=!data.is_visible;
 visibility();
}
window.Telegram=window.Telegram||{};
window.Telegram.WebView=window.Telegram.WebView||{};
window.Telegram.WebView.receiveEvent=hostEvent;
window.TelegramGameProxy=window.TelegramGameProxy||{};
window.TelegramGameProxy.receiveEvent=hostEvent;
window.TelegramGameProxy_receiveEvent=hostEvent;
// Outer launch parameters are not identity. A conflicting destination or
// ambiguous payload must not claim even an otherwise valid signed request.
function launchData(fragment,query){
 const data=fragment.getAll('tgWebAppData');
 if(data.length!==1||query.has('tgWebAppData'))return '';
 const signed=new URLSearchParams(data[0]), start=signed.getAll('start_param');
 if(fragment.has('oc_task'))return '';
 if(query.has('oc_task')){
   const ids=query.getAll('oc_task');
   if(ids.length!==1||!/^[a-zA-Z0-9_-]{32}$/.test(ids[0])||start.length||
      !signed.get('query_id')||query.has('tgWebAppStartParam')||fragment.has('tgWebAppStartParam'))return '';
   return data[0];
 }
 if(start.length!==1||!start[0])return '';
 for(const params of [fragment,query]){
   const hints=params.getAll('tgWebAppStartParam');
   if(hints.length&&(hints.length!==1||hints[0]!==start[0]))return '';
 }
 return data[0];
}
function openMini(){
 let raw='',buttonId;
 try{
   const fragment=new URLSearchParams(location.hash.slice(1)), query=new URLSearchParams(location.search);
   history.replaceState(null,'','/');
   raw=launchData(fragment,query);
   if(query.has('oc_task'))buttonId=query.get('oc_task');
 }catch{} // Even if the host refuses history updates, retire the old view.
 retire();
 document.querySelector('main').replaceWith(pristine.cloneNode(true));
 render(raw,buttonId);
}
// Retire even on an empty launch. Ignore queued changes superseded by a
// newer navigation; never retire a fresh grant for an earlier event.
addEventListener('hashchange',event=>{if(event.newURL===location.href)openMini()});
openMini();"""

_PANEL = """if(d.panel){
 const box=document.createElement('section');
 details.after(box);
 heading.textContent='Status tugas';
 scope.setAttribute('role','status');
 const deviceNotice=code=>code==='native_dialog_pending'?
    'Periksa dialog di Chrome pada perangkat asal. Panel tidak menampilkan isi dialog.':
    code==='native_surface_unverified'?'Jendela Chrome belum dapat dipastikan. Periksa perangkat asal.':'';
 const progress={checking:'Memeriksa hasil',not_ready:'Menunggu hasil situs',
    form_ready:'Menunggu input privat',form_open:'Formulir privat sudah dibuka',
    form_processing:'Memproses input privat',
    native_dialog_pending:'Dialog Chrome',native_surface_unverified:'Jendela belum terverifikasi',
    verification_pending:'Menunggu verifikasi di situs',child_pending:'Ada jendela popup',
    dialog_pending:'Ada dialog terbuka',paused:'Dijeda',idle:'Aktif',disconnected:'Sasaran tidak tersedia',
    unconfirmed:'Hasil belum terverifikasi'};
 const pollDelay=1200;
 let busy=null, stopAfter=0, polling=false, ended=false, notice='', snapshot='', viewEpoch=0;
 const expired='Akses panel berakhir. Jika tugas masih berjalan, tutup tab Mini App ini lalu buka lagi tombol di pesan tugas.';
 const offline='Koneksi terputus. Jika tugas dijeda, tutup tab Mini App ini lalu buka lagi tombol di pesan tugas.';
 let recoverUntil=0, recoveryTimer=0, expiryTimer=0;
 const figure=document.createElement('figure'), caption=document.createElement('figcaption'),
   canvas=document.createElement('canvas'), note=document.createElement('p');
 const reader=document.createElement('div'), viewport=document.createElement('div'),
   spots=document.createElement('div');
 viewport.className='viewport';spots.className='spots';
 reader.className='reading';reader.setAttribute('aria-label','Kendali baca');
 let paintVersion=0, clearFrame=0, previewing=false, source='', dimensions=null, offered=null;
 let frameLeft=null;
 const stale='Tampilan tidak tersedia. Menunggu keadaan baru…';
 const fallback='Pilih tautan atau bagian halaman. Agen tetap dijeda.';
 if(d.live){
   heading.closest('main').classList.add('watch');
   heading.textContent='Pantau Chrome';
   canvas.setAttribute('role','img');
   canvas.setAttribute('aria-label','Tata letak tab, tanpa isi privat');
   // Preview size and arrival are asynchronous. Keep task controls above
   // it so that rendering or hiding a frame cannot move Resume or Stop.
   viewport.append(canvas,spots);
   figure.append(caption,viewport,reader,note);box.after(figure);
   // A WebView can resize the actual canvas without a window event.
   // Rebuild, never move a held button. The original offer and expiry do not change.
   function resized(){
     if(!dimensions||!offered||hidden()||inactive()||expireFrame())return;
     const rect=canvas.getBoundingClientRect();
     if(dimensions.width!==rect.width||dimensions.height!==rect.height){
       positionChoices(offered);
     }
   }
   if(typeof ResizeObserver==='function'){
     const observer=new ResizeObserver(resized);
     observer.observe(canvas);events.signal.addEventListener('abort',()=>observer.disconnect());
   }else listen('resize',resized);
 }
 function wipe(message=''){
   paintVersion++;previewing=false;source='';erase(message);
 }
 function erase(message=''){
   clearTimeout(clearFrame);offered=dimensions=frameLeft=null;
   reader.replaceChildren();spots.replaceChildren();
   canvas.width=0;canvas.height=0;canvas.hidden=true;caption.textContent=message;
   figure.hidden=!message;note.hidden=true;
 }
 function expireFrame(){
   if(!frameLeft||frameLeft()>0)return false;
   // Discard only this display, not a new response already in flight.
   erase(stale);
   return true;
 }
 function positionChoices(frame){
   spots.replaceChildren();
   offered=Array.isArray(frame.anchors)?frame:null;
   if(!offered)return;
   note.textContent=fallback;
   // Respect object-fit:contain, including letterboxing in landscape.
   const rect=canvas.getBoundingClientRect();
   dimensions=rect;
   const scale=Math.min(rect.width/canvas.width,rect.height/canvas.height);
   const w=canvas.width*scale,h=canvas.height*scale;
   if(w<52||h<52)return;
   const pending=[];
   frame.anchors.forEach((pos,i)=>{
      if(pos===null)return;
      const [,x,y,r,b]=frame.boxes[pos], [op,label]=frame.choices[i];
      const icon={expand:'＋',collapse:'−',follow:'↗'}[op];
      if(!icon)return;
      // Same one-use offer as the list. Never send a pointer location or a box.
      const el=button(icon+' '+d.labels[label],'read_step',
          {revision:frame.revision,serial:frame.serial,index:i},'',spots);
      el.setAttribute('aria-label',reader.children[i].textContent);
      el.dataset.direct=op;
      const size=el.getBoundingClientRect();
      if(size.width+8>w||size.height+8>h){el.remove();return}
      // Keep headings above and below a wide row readable.
      const start=(r-x)*w/256>size.width*2+48?r*w/256-size.width-6:(x+r)*w/512-size.width/2;
      const left=Math.max(4,Math.min(w-size.width-4,start));
      const top=Math.max(4,Math.min(h-size.height-4,(y+b)*h/512-size.height/2));
      pending.push({el,left,top,right:left+size.width,bottom:top+size.height,
                    x:x*w/256,r:r*w/256,cy:(y+b)*h/512});
   });
   // Compact links on one line may need more space than their painted
   // text. Separate the buttons only if each still covers its own center.
   pending.sort((a,b)=>a.x-b.x);
   for(const a of pending){
      for(const b of pending){
         if(b.r+5>a.x||Math.abs(b.cy-a.cy)>4||b.right+6<=a.left)continue;
         const shift=b.right+6-a.left;
         if(a.right+shift>w-4||a.left+shift+8>(a.x+a.r)/2)continue;
         a.left+=shift;a.right+=shift;
      }
   }
   for(const a of pending){
      if(pending.some(b=>a!==b&&a.left<b.right+5&&a.right+5>b.left&&a.top<b.bottom+5&&a.bottom+5>b.top)){
         a.el.remove();continue;
      }
      a.el.style.left=((rect.width-w)/2+a.left)+'px';
      a.el.style.top=((rect.height-h)/2+a.top)+'px';
   }
   if(spots.childElementCount)note.textContent='Ketuk tombol pada tampilan atau pilih dari daftar. Agen tetap dijeda.';
 }
 function paint(frame,slot){
   canvas.width=900;canvas.height=Math.round(90000/frame.aspect);
   const ctx=canvas.getContext('2d'), sx=canvas.width/256, sy=canvas.height/256;
   const palette=['#edf3f2','#d3dfe1','#bccdcf','#355a5e','#507fb0','#dce9ef','#087460'];
   ctx.fillStyle='#fbfdfc';ctx.fillRect(0,0,canvas.width,canvas.height);
   for(const [role,x,y,r,b,label,state] of frame.boxes){
      const w=(r-x)*sx,h=(b-y)*sy,text=d.labels[label];
      const bar=(role===2||role===3||role===4)&&!text;
      ctx.fillStyle=state===1?'#b9c0bd':state===2?'#9d6423':palette[role];
      const bh=bar?Math.min(h*.52,role===3?16:8):h;
      ctx.beginPath();ctx.roundRect(x*sx,y*sy+(h-bh)/2,w,bh,Math.min(7,bh/4));ctx.fill();
      if(text&&h>=13&&w>=28){
        ctx.fillStyle='white';ctx.textAlign='center';ctx.textBaseline='middle';
        ctx.font='bold '+Math.min(32,h*.78)+'px system-ui';
        ctx.fillText(text,(x+r)*sx/2,(y+b)*sy/2,w-6);
      }
   }
   const manual=Array.isArray(frame.choices);
   figure.classList.toggle('manual',manual);
   caption.textContent=(manual?'Kendali Anda · ':'')+'Tab '+slot+' · '+frame.site;
   note.textContent=manual?fallback:
       'Tata letak langsung. Teks bebas, gambar dan isian tidak ditampilkan.';
   reader.replaceChildren();
   if(manual){
     const icons={up:'↑ Gulir naik',down:'↓ Gulir turun',expand:'Buka',collapse:'Tutup',follow:'Buka tautan'};
     frame.choices.forEach(([verb,label],index)=>{
       const text=icons[verb]+(label?' · '+d.labels[label]:'');
       const el=button(text,'read_step',{revision:frame.revision,serial:frame.serial,index},'',reader);
       el.dataset.kind=verb;
     });
     if(!frame.choices.length)note.textContent='Tidak ada langkah baca di layar ini. Agen tetap dijeda.';
   }
   figure.hidden=canvas.hidden=note.hidden=false;
   positionChoices(frame);
 }
 async function showLive(r,left){
    if(!d.live)return;
    const selected=r.tabs.find(t=>t.view);
    if(!r.connected||r.private||!selected||selected.child||r.tabs.some(t=>t.child)||
       !['active','paused'].includes(r.phase)){
       wipe();return;
    }
    // Never relabel an old canvas while waiting for a different tab or mode.
    const binding=[r.revision,selected.slot,r.phase,r.takeover].join(':');
    if(binding!==source){wipe();source=binding}
    if(previewing)return;
    if(left()<200){wipe(stale);return}
    previewing=true;
    const version=paintVersion;
    const current=()=>!inactive()&&!hidden()&&version===paintVersion;
    try{
       const body=await send('preview',{revision:r.revision,notice:true});
       if(!current())return;
       if(deviceNotice(body)){wipe(deviceNotice(body));return}
       if(body==='hidden'){wipe('Tampilan dilindungi atau belum tersedia.');return}
       const frame=JSON.parse(body);
       if(frame.revision!==r.revision||left()<200){wipe(stale);return}
       frameLeft=left;
       paint(frame,selected.slot);
       if(expireFrame())return;
       clearTimeout(clearFrame);clearFrame=setTimeout(()=>erase(stale),left());
    }catch{if(current())wipe(stale)}
    finally{if(version===paintVersion)previewing=false}
 }
 wipe();
 function hideView(){
    disarm();wipe();
    viewEpoch++;polling=false;snapshot='';notice='';
    box.replaceChildren(); details.replaceChildren(); details.hidden=true; clock.hidden=true;
    scope.textContent='Menunggu status terbaru…';
 }
 function finish(message){
    if(ended)return;
    ended=true;clearTimeout(expiryTimer);clearTimeout(recoveryTimer);
    wipe();clear();box.replaceChildren();scope.textContent=message;
 }
 // The panel lifetime is independent of heartbeats and the shorter preview lease.
 // A suspended timer can run after a reply, a visibility event or a queued gesture.
 function inactive(){
    if(!ended && !(millis()>0))finish('Akses panel berakhir.');
    return ended;
 }
 function expire(){
    if(!inactive())expiryTimer=setTimeout(expire,Math.ceil(millis()));
 }
 function disconnected(){
    if(inactive())return;
    if(!d.live){finish(offline);return}
    hideView();
    // Only the current in-memory operator may request status again. No
    // describe, re-claim, input or action retry, even on a lost reply.
    if(!recoverUntil){
       recoverUntil=Date.now()+9000;
       recoveryTimer=setTimeout(()=>finish(offline),9000);
    }
    scope.textContent='Koneksi terputus. Memeriksa status kembali tanpa mengulang tindakan…';
 }
 function formNotice(r){
   if(!d.live||!r.private||!r.connected||r.attention!=='form_ready'||
      !/^https:[/][/]t[.]me[/][a-zA-Z0-9_]{5,32}[?]startapp=[a-zA-Z0-9_-]{32}$/.test(r.form_link))return;
   // No link in the DOM, prefetch or panel-to-form credential exchange.
   const el=document.createElement('button');
   el.type='button';el.className='primary';el.dataset.action='open_form';
   el.textContent='Buka formulir privat';box.append(el);
   el.onclick=async event=>{
     if(!event.isTrusted||el.disabled||busy||inactive()||hidden()||!el.isConnected)return;
     el.disabled=true;
     const current=()=>el.isConnected&&!busy&&!inactive()&&!hidden();
     try{
       // Claiming the form on another device or retiring the task can race this tap.
       // Re-read status, never obtain a grant or follow a replacement request.
       const raw=await send('status');
       if(!current())return;
       if(raw==='inactive'||raw==='unavailable'){finish(expired);return}
       const now=JSON.parse(raw);
       if(now.connected&&now.private&&now.attention==='form_ready'&&
          now.revision===r.revision&&now.form_link===r.form_link)location.assign(r.form_link);
       else{el.remove();snapshot='';refresh()}
     }catch{if(current())disconnected()}
     finally{el.disabled=false}
   };
 }
 function button(label,action,data,style='',group=box){
   const el=document.createElement('button');
   el.textContent=label; el.dataset.action=action;el.className=style;el.type='button';group.append(el);
   if(action==='select'){
     el.setAttribute('aria-pressed',String(style==='selected'));
     if(d.live && label.includes(' · ')){
       const [name,sub]=label.split(' · ');
       const hint=document.createElement('small');
       el.textContent=name;hint.textContent=sub;el.append(hint);
     }
   }
   el.onclick=async()=>{
     if(inactive()||hidden()||!el.isConnected)return;
     if(busy && !(busy.dataset.action==='read_step' && action==='stop'))return;
     if(action==='read_step'&&expireFrame())return;
     if(el.dataset.direct){
       const rect=canvas.getBoundingClientRect();
       if(rect.width!==dimensions.width||rect.height!==dimensions.height)return;
     }
     viewEpoch++;polling=false;busy=el;wipe();box.replaceChildren();notice='';snapshot='';
     stopAfter=performance.now()+pollDelay;
     try{
       const result=await send(action,data);
       if(busy!==el)return;
       if(result==='stopped'){
          // A Stop already committed by the server may outlast this view's timer.
          if(!ended)finish('Tugas dihentikan.');
          else if(!departed&&scope.isConnected)scope.textContent='Tugas dihentikan.';
       }
       else if(inactive())return;
       else if(result==='inactive')finish(expired);
       else if(result==='reconcile')notice='Masih dijeda. Periksa tab tugas, akun, popup, dan dialog di Chrome.';
       else if(result==='view_changed')notice=(el.dataset.kind||el.dataset.direct)==='follow'?
          'Halaman tujuan terbuka. Agen tetap dijeda.':'Tampilan diperbarui. Agen masih dijeda.';
       else if(result==='resumed')notice='Kendali kembali ke agen.';
       else if(['unavailable','unknown_tab','stale'].includes(result))
          notice='Status berubah. Periksa lagi sebelum memilih tindakan.';
     }catch{if(busy!==el)return;disconnected()}
     finally{
       if(busy===el){
         busy=null;
         if(action==='read_step'){
           // Retire both the pending Stop and any status still on the wire.
           viewEpoch++;polling=false;box.replaceChildren();snapshot='';
         }
       }
     }
     if(!ended)refresh();
   };
   return el;
 }
 async function refresh(){
   expireFrame();
   if(inactive()||polling||hidden())return;
   // A delayed step reply can outlast the reconnect window. Resync may
   // restore Stop on a fresh revision, never the step or its previous controls.
   if(busy && (busy.dataset.action!=='read_step'||performance.now()<stopAfter))return;
   if(recoverUntil&&Date.now()>=recoverUntil){finish(offline);return}
   if(recoverUntil&&!navigator.onLine)return;
   polling=true;
   // A WebView can suspend its monotonic clock and timers during sleep.
   // Count from the status request, never from receipt or paint.
   const updating=viewEpoch, started=performance.now(), wall=Date.now();
   const left=()=>1850-Math.max(performance.now()-started,Date.now()-wall);
   try{
     let raw;
     try{raw=await send(recoverUntil?'resync':'status')}
     catch{if(updating===viewEpoch)disconnected();return}
     if(inactive()||hidden()||updating!==viewEpoch)return;
     if(raw==='inactive'||raw==='unavailable'){finish(expired);return}
     const r=JSON.parse(raw);
     if(recoverUntil){
       if(Date.now()>=recoverUntil){finish(offline);return}
       clearTimeout(recoveryTimer);recoverUntil=0;
       notice=r.phase==='paused'?'Koneksi pulih. Agen tetap dijeda. Periksa hasil terakhir.':
          'Koneksi pulih. Periksa hasil terakhir. Tidak ada tindakan yang diulang.';
     }
     remaining(Math.min(r.remaining,Math.ceil(millis()/1000)));
     if(!busy)showLive(r,left);
     const next=JSON.stringify({...r,remaining:0});
     if(snapshot===next)return;
     snapshot=next;
     details.replaceChildren();
     row('Profil Chrome',d.profile);
     row('Koneksi',r.connected?'Terhubung':'Terputus');
     row('Tahap',r.takeover&&r.attention==='paused'?'Kendali baca · agen dijeda':progress[r.attention]||'Memeriksa status');
     row('Tampilan',!r.connected?'Tidak tersedia':r.private?'Privat · disembunyikan':
         d.live?'Tata letak terlindungi':'Status saja');
     const selected=r.tabs.find(t=>t.view);
     if(r.connected&&selected)row(r.takeover?'Tab kendali':'Pilihan',(selected.child?'Popup ':'Tab ')+selected.slot);
     if(d.live&&r.changed)row('Perubahan terakhir',(r.followed?'Halaman baru di Tab ':'Tampilan Tab ')+r.change_slot);
     scope.textContent=!r.connected?'Sasaran terputus. Tugas tidak dialihkan ke tab lain.':
       r.attention==='form_ready'?'Formulir ini juga tersedia lewat tombol di DM. Jangan kirim nilai ke chat.':
       r.attention==='form_open'?'Lanjutkan di formulir privat yang sudah dibuka.':
       r.attention==='form_processing'?'Tunggu hasilnya. Tidak perlu mengirim ulang.':
       r.selection_lost?'Tab pilihan ditutup. Pilih tab lain untuk melihat status.':
       deviceNotice(r.attention)||notice||(busy?'Menunggu hasil tindakan. Agen tetap dijeda.':
       r.takeover?'Anda memegang kendali baca. Pilih tab untuk melihat bagian lain.':
       r.may_take?'Agen dijeda. Ambil alih untuk menggulir, membuka bagian atau mengikuti tautan situs.':
       r.phase==='paused'?'Dijeda. Lanjutkan hanya setelah selesai di Chrome.':
       r.phase==='unconfirmed'?'Periksa hasil sebelumnya. Tindakan tidak diulang.':
       'Memilih tab tidak mengubah sasaran tugas.');
     box.replaceChildren();
     // A read step may have committed before its reply. Only offer Stop,
     // bound to the server's current revision, never a guessed next one.
     if(!busy){
       formNotice(r);
       for(const t of r.tabs)button((t.child?'Popup ':'Tab ')+t.slot+
         (t.current?' · sasaran tugas':''),'select',{revision:r.revision,slot:t.slot},t.view?'selected':'');
       if(r.may_take)button('Ambil alih','takeover',{revision:r.revision},'primary');
       if(r.connected&&r.phase!=='unconfirmed'&&!(r.takeover&&r.selection_lost))button(r.takeover?'Kembalikan ke agen':r.phase==='paused'?(d.live?'Lanjutkan tugas':'Lanjutkan pemeriksaan'):'Jeda untuk memakai Chrome',
         r.phase==='paused'?'resume':'pause',{revision:r.revision},'primary');
     }
     button('Hentikan tugas','stop',{revision:r.revision},'danger');
   }catch{if(updating===viewEpoch)finish('Koneksi terputus atau tugas selesai. Jika tugas dijeda, tutup tab Mini App ini lalu buka lagi tombol di pesan tugas.')}
   finally{if(updating===viewEpoch)polling=false}
 }
 visibility=()=>{
   if(inactive())return;
   hideView();
   if(!hidden())refresh();
 };
 listen('offline',disconnected);
 listen('online',()=>{if(recoverUntil)refresh()});
 let pollTimer;
 leave=()=>{
   clearInterval(pollTimer);
   if(!inactive())send('cancel',undefined,true).catch(()=>{});
   finish('Panel ditutup.');
 };
 expire();
 await refresh();
 if(!ended)pollTimer=setInterval(()=>ended?clearInterval(pollTimer):refresh(),pollDelay);
 return;
}"""

_LOCAL_LAUNCH = """{
 let key=location.hash.slice(1);
 if(Object.hasOwn(window,'__ocFormTicket')){
   key=window.__ocFormTicket;delete window.__ocFormTicket;
   document.body.classList.add('desktop');
 }
 try{history.replaceState(null,'','/')}catch{key=''}
 render(key);
 key='';
}"""

LOCAL_PAGE = _SHELL.replace('__LAUNCH__', _LOCAL_LAUNCH).replace('__PANEL__', '')
MINI_PAGE = _SHELL.replace('__LAUNCH__', _MINI_LAUNCH).replace('__PANEL__', _PANEL)
