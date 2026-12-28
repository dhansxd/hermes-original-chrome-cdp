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
   const stop=new AbortController(), timer=setTimeout(()=>stop.abort(),action==='status'?3500:12000);
   try{
     const response=await fetch('/input',{method:'POST',cache:'no-store',credentials:'omit',redirect:'error',keepalive,
        signal:stop.signal,headers:{'Content-Type':'application/json','X-Private-Request':key},
        body:JSON.stringify({action,value})});
     if(response.status===403&&['resume_input','status'].includes(action))return 'inactive';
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
 if(d.choices&&!departed){
   scope.textContent='Pilih permintaan privat.';
   const list=document.createElement('section');
   details.after(list);
   for(const item of d.choices){
     const choice=document.createElement('button');
     choice.textContent=item.text;
     choice.onclick=()=>{
       if(hidden()||departed)return;
       const grant=key;
       retire();list.remove();render(grant,item.id);
     };
     list.append(choice);
   }
   leave=()=>list.remove();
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
 if(!d.remaining_ms){clear();scope.textContent='Waktu habis.';return}
 const names={password:'Kata sandi',passphrase:'Frasa sandi',otp:'Kode sekali pakai',
              pin:'PIN',token:'Token',api_key:'Kunci API'};
 const purpose={login:'Masuk',signup:'Pendaftaran',verification:'Verifikasi',
                document:'Buka dokumen',settings:'Pengaturan'};
 const headingText=purpose[d.purpose]||'Input privat',scopeText='Periksa tujuan. Nilai tidak dikirim ke chat.';
 const label=document.getElementById('label'),fieldText=names[d.kind]||'Nilai privat';
 const button=name=>form.querySelector('[value='+name+']');
 if(d.operation){
   const titles={save:'Simpan',update:'Perbarui',view:'Lihat',delete:'Hapus',copy:'Salin'};
   const op=d.operation, title=titles[op], input=op==='save'||op==='update';
   const go=button('use'), cancel=button('cancel');
   if(!title){clear();return}
   let active=true, busy=false, showing=false, revision=0, checking=false;
   const seconds=()=>Math.ceil(millis()/1000);
   function offer(){
     if(hidden()||!active||busy||showing)return;
     heading.textContent=title+' item privat';
     row('Jenis',d.kind);
     row('Sumber',d.source_provider);row('Label asal',d.source_label);
     row(op==='copy'?'Tujuan':'Penyimpanan',d.provider);row('Label',d.label);
     scope.textContent='Hanya untuk permintaan ini. Nilai tidak dikirim ke chat.';
     label.textContent=op==='update'?'Nilai pengganti':'Nilai privat';
     go.textContent=title;go.className=op==='delete'?'danger':'primary';
     field.disabled=field.closest('label').hidden=!input;
     form.hidden=false;remaining(seconds());
   }
   function end(message,action){
     if(!active)return;
     active=false;
     clearInterval(timer);clearInterval(check);clearTimeout(expiry);
     if(action)send(action,undefined,true).catch(()=>{});
     clear();scope.textContent=message;
   }
   const expired=()=>end('Waktu habis.','expire');
   const expiry=setTimeout(expired,Math.max(0,millis()));
   const timer=setInterval(()=>{if(seconds()<=0)expired();else if(!hidden())remaining(seconds())},500);
   const check=setInterval(async()=>{
     if(!active||busy||checking||hidden())return;
     const v=revision;
     checking=true;
     try{
       const s=await send('status');
       if(active&&v===revision&&s!==(showing?'showing':'waiting'))end('Permintaan berakhir.');
     }catch{if(v===revision)end('Koneksi terputus.')}
     finally{checking=false}
   },1500);
   leave=()=>end('Ditutup.',showing?'done':'cancel');
   listen('offline',()=>end('Koneksi terputus.','cancel'));
   visibility=async()=>{
     if(!active)return;
     const v=++revision;
     conceal();
     if(showing||busy){leave();return}
     if(hidden())return;
     try{
       const s=await send('resume_input');
       if(v===revision&&active&&!hidden()){
         if(s==='waiting'&&seconds()>0)offer();else end('Permintaan berakhir.');
       }
     }catch{if(v===revision)end('Koneksi terputus.')}
   };
   form.onsubmit=async event=>{
     event.preventDefault();
     if(!active||hidden()||busy||seconds()<=0)return;
     if(showing){end('Tampilan ditutup.','done');return}
     if(event.submitter===cancel){end('Dibatalkan.','cancel');return}
     if(event.submitter!==go)return;
     busy=true;revision++;
     const response=send(op,input?field.value:undefined);
     conceal();scope.textContent='Memeriksa hasil…';
     try{
       let result=await response;
       if(!active||hidden()||seconds()<=0){leave();return}
       if(op==='view'){
         const reply=JSON.parse(result);
         if(typeof reply.display==='string'){
           showing=true;busy=false;revision++;
           row('Item',d.label);row('Nilai privat',reply.display);
           details.style.whiteSpace='pre-wrap';
           scope.textContent='Tutup setelah selesai.';
           go.hidden=go.disabled=true;
           field.closest('label').hidden=true;cancel.textContent='Tutup';form.hidden=false;
           return;
         }
         result=reply.status;
       }
       end(({saved:'Tersimpan.',updated:'Diperbarui.',deleted:'Dihapus.',not_found:'Item tidak ditemukan.',
             label_exists:'Label sudah ada. Item lama tidak diubah.',locked:'Penyimpanan terkunci.',
             expired:'Waktu habis.',cancelled:'Dibatalkan.'})[result]||'Hasil belum terkonfirmasi.');
     }catch{end('Hasil belum terkonfirmasi.','cancel')}
   };
   offer();return;
 }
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
   row('Proyek',d.project);row('Kolom',d.field);row('Label',d.label);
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
pristine.querySelector('h1').textContent='Input privat';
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
function openMini(){
 let raw='';
 try{
   const fragment=new URLSearchParams(location.hash.slice(1)), data=fragment.getAll('tgWebAppData');
   const inline=location.pathname==='/private'&&!location.search&&!fragment.has('oc_task')&&
      !fragment.has('tgWebAppStartParam')&&data.length===1;
   history.replaceState(null,'','/');
   if(inline)raw=data[0];
 }catch{}
 retire();
 document.querySelector('main').replaceWith(pristine.cloneNode(true));
 render(raw,'inline');
}
// Retire even on an empty launch. Ignore queued changes superseded by a
// newer navigation; never retire a fresh grant for an earlier event.
addEventListener('hashchange',event=>{if(event.newURL===location.href)openMini()});
openMini();"""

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

LOCAL_PAGE = _SHELL.replace('__LAUNCH__', _LOCAL_LAUNCH)
MINI_PAGE = _SHELL.replace('__LAUNCH__', _MINI_LAUNCH)
