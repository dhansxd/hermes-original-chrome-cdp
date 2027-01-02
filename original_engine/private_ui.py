"""Local and Mini App UI. Only trusted static markup; private context is rendered via textContent."""


def wording(destination):
    """Only public operation/type metadata, never an account, label, site or value."""
    kind = destination.kind
    name = {'password': 'sandi', 'passphrase': 'frasa sandi', 'otp': 'kode sekali pakai',
            'pin': 'PIN', 'token': 'token', 'api_key': 'API key', 'totp_secret': 'secret 2FA',
            '2fa_secret': 'secret 2FA', 'form': 'formulir'}.get(kind, kind)
    operation = getattr(destination, 'operation', None)
    if operation:
        verb = {'save': 'Simpan', 'update': 'Perbarui', 'view': 'Lihat',
                'delete': 'Hapus', 'copy': 'Salin'}[operation]
        title = f'{verb} {name}'
    else:
        title = {'login': 'Masuk', 'signup': 'Daftar', 'verification': 'Verifikasi',
                 'document': 'Buka dokumen', 'settings': 'Pengaturan'}.get(destination.purpose, f'Isi {name}')
    return dict(title=title, type_name=name[:1].upper() + name[1:])


MAX_INPUT_BYTES = 49152

_SHELL = """<!doctype html>
<html lang="id"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Original Chrome · Privat</title>
<style nonce="NONCE">
:root{color-scheme:light dark;--bg:#f5f7fa;--card:white;--ink:#152238;--muted:#53627a;
--edge:#d1dae7;--accent:#1754b4;--fg:white;--danger:#a33822}
@media(prefers-color-scheme:dark){:root{--bg:#111923;--card:#1a2533;--ink:#edf3fa;--muted:#b2c1d3;
--edge:#42546a;--accent:#86bfff;--fg:#111923;--danger:#ffac98}}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;min-height:100vh;min-height:100dvh;padding: max(16px,env(safe-area-inset-top)) 14px
max(18px,env(safe-area-inset-bottom));display:flex;align-items:safe center;justify-content:center;
font:16px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--ink);background:var(--bg)}
main{width:min(100%,472px);padding:clamp(18px,5vw,30px);background:var(--card);border-radius:18px;
border:1px solid var(--edge);overflow-wrap:anywhere}
header,dl>div{display:flex;align-items:center;justify-content:space-between;gap:10px}
header{font-size:13px;font-weight:600;color:var(--muted)}
time{font-variant-numeric:tabular-nums}
time.urgent,button.danger{color:var(--danger)}
h1{margin:19px 0 5px;font-size:25px;line-height:1.18;letter-spacing:-.6px}
p{font-size:14px;color:var(--muted);margin:6px 0 0}
dl{padding:12px 0;border-block:1px solid var(--edge);margin:18px 0}
dl>div{align-items:baseline;font-size:14px}
dl>div+div{margin-top:5px}
dt{color:var(--muted)}
dd{margin:0;text-align:right;font-weight:550;unicode-bidi:isolate}
label{font-size:14px;font-weight:600}
button,input,select,textarea{font:inherit;width:100%;min-height:46px;padding:10px 13px;border:1px solid var(--edge);
border-radius:12px;background:var(--card);color:var(--ink)}
input,select,textarea{display:block;margin:6px 0 14px;min-height:50px;font-size:16px}
input{letter-spacing:2px}
textarea{resize:vertical;min-height:6em}
textarea.secret{-webkit-text-security:disc}
input.code{font-size:23px;letter-spacing:.22em}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
button{font-size:15px;font-weight:600;cursor:pointer}
button:active{transform:translateY(1px)}
button.primary{background:var(--accent);color:var(--fg);border-color:var(--accent)}
button.selected{color:var(--accent);background:var(--bg);border-color:var(--accent)}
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
<header><span>Original Chrome</span>
<time aria-label="Sisa waktu" hidden></time></header>
<h1 hidden></h1><p id="scope" role="status">Memeriksa permintaan…</p>
<dl hidden></dl>
<form hidden autocomplete="off" method="post">
<div id="fields"></div>
<label><span id="label"></span>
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
 // Consume the fragment before any UI or bridge code can fail. This
 // cannot undo a navigation the host recorded before running this script.
 function takeLaunch(){
   const url=new URL(location.href);
   try{history.replaceState(null,'','/');return url}catch{
     // Clear only the fragment, without reloading or using a failed launch.
     if(url.hash)try{location.replace('#')}catch{}
     return null;
   }
 }
 let initial=takeLaunch();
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
 initial=null;

 // Each launch owns a separate DOM, grant, timer set and response handlers.
 // Only the visibility holds live as long as the containing document.
 async function render(key,buttonId){
 const form=document.querySelector('form');
 const group=form.querySelector('#fields');
 let field=document.querySelector('input');
 let pasted=null;
 const blank=field.cloneNode(false);
 function resetField(){
   // Chrome's editor can redo an abandoned value after .value='' on a reused
   // control. Clear and retire that editor; never clone the edited node.
   pasted=null;field.value='';field.disabled=true;
   for(const input of group.querySelectorAll('input,select,textarea')){input.value='';input.disabled=true}
   group.replaceChildren();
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
 function fits(action,value){
   if(new TextEncoder().encode(JSON.stringify({action,value})).length<=__INPUT_BYTES__)return true;
   scope.textContent='Isian terlalu besar untuk dikirim. Kurangi panjang isian.';
   return false;
 }
 async function send(action,value,keepalive=false) {
   const write=['save','update','delete','copy'].includes(action);
   const stop=new AbortController(), timer=setTimeout(()=>stop.abort(),action==='status'?3500:write?32000:12000);
   try{
     const response=await fetch('/input',{method:'POST',cache:'no-store',credentials:'omit',redirect:'error',keepalive,
        signal:stop.signal,headers:{'Content-Type':'application/json','X-Private-Request':buttonId?'body':key},
        body:JSON.stringify({action,value,access:buttonId?key:undefined})});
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
 const elapsed=()=>Math.max(performance.now()-requested,Date.now()-wallStart);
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
   let timer;
   leave=()=>{clearTimeout(timer);list.remove()};
   function refresh(){
     if(departed)return;
     clearTimeout(timer);
     const now=elapsed();
     let next=Infinity;
     for(const choice of Array.from(list.children)){
       const left=Number(choice.dataset.remaining)-now;
       if(left<=0)choice.remove();else next=Math.min(next,left);
     }
     if(!list.childElementCount){retire();scope.textContent='Waktu habis.';return}
     timer=setTimeout(refresh,next);
     list.hidden=hidden();
   }
   visibility=()=>{disarm();refresh()};
   for(const item of d.choices){
     const choice=document.createElement('button');
     choice.textContent=item.text;
     choice.dataset.remaining=item.remaining_ms;
     choice.onclick=()=>{
       if(hidden()||departed)return;
       if(elapsed()>=item.remaining_ms){refresh();return}
       const grant=key;
       retire();render(grant,item.id);
     };
     list.append(choice);
   }
   visibility();
   return;
 }
 if(!d.access){clear();scope.textContent='Permintaan tidak tersedia.';return}
 key=d.access;delete d.access;
 if(departed){
    send('cancel',undefined,true).catch(()=>{});clear();return;
 }
 // Keep the wall clock for sleep, but a clock rollback cannot extend
 // the server's budget. Visibility changes never restart either clock.
 const millis=()=>d.remaining_ms-elapsed();
 if(!d.remaining_ms){clear();scope.textContent='Waktu habis.';return}
 const headingText=d.title,scopeText='Periksa tujuan sebelum mengisi. Hasil situs diperiksa terpisah.';
 const label=document.getElementById('label'),fieldText=d.type_name;
 blank.classList.toggle('code',d.kind==='otp');
 heading.hidden=false;
 const button=name=>form.querySelector('[value='+name+']');
 if(d.operation){
   const op=d.operation, input=op==='save'||op==='update';
   const go=button('use'), cancel=button('cancel');
   if(!['save','update','view','delete','copy'].includes(op)){clear();return}
   let active=true, busy=false, showing=false, revision=0, checking=false;
   const seconds=()=>Math.ceil(millis()/1000);
   function pasteSecret(event){
     // Password inputs strip line breaks. Keep the original paste until edited.
     if(!active||hidden()||busy||event.currentTarget!==field)return;
     const text=event.clipboardData?.getData('text/plain');
     if(!text||!/[\\r\\n]/.test(text))return;
     event.preventDefault();
     const start=field.selectionStart, end=field.selectionEnd;
     const value=field.value.slice(0,start)+text+field.value.slice(end);
     if(value.length>field.maxLength){field.setCustomValidity('Isian terlalu panjang.');field.reportValidity();return}
     const box=document.createElement('textarea');
     box.className='secret';box.maxLength=field.maxLength;box.required=true;
     box.autocomplete='off';box.autocapitalize='off';box.spellcheck=false;box.setAttribute('autocorrect','off');
     box.value=value;pasted=box.value===value?null:value;
     box.oninput=()=>{pasted=null;box.setCustomValidity('')};
     box.onpaste=pasteSecret;
     field.value='';field.replaceWith(box);field=box;box.focus();
     const caret=start+text.replace(/\\r\\n/g,'\\n').length;
     box.setSelectionRange(caret,caret);
   }
   function offer(){
     if(hidden()||!active||busy||showing)return;
     heading.textContent=headingText;
     row('Sumber',d.source_provider);row('Label asal',d.source_label);
     if(d.project){
       row('Situs',d.provider);row('Profil Chrome',d.profile);row('Akun',d.account_hint);
       row('Proyek',d.project);row('Kolom',d.label);
     }else{
       row(op==='copy'?'Tujuan':'Penyimpanan',d.provider);row('Label',d.label);
     }
     if(op==='save'&&!d.label){
       const line=document.createElement('label'),name=blank.cloneNode(false);
       line.textContent='Label';name.type='text';name.disabled=false;name.maxLength=160;
       name.className='';line.append(name);group.append(line);
     }
     scope.textContent=({save:'Hanya disimpan di tujuan berikut.',update:'Mengganti isi yang tersimpan.',
       delete:'Menghapus dari penyimpanan berikut.',copy:'Salinan baru dibuat tanpa mengubah sumber.',
       view:'Hanya ditampilkan di sini, bukan di chat.'})[op];
     label.textContent=op==='update'?fieldText+' baru':fieldText;
     go.textContent=headingText;go.className=op==='delete'?'danger':'primary';
     field.disabled=field.closest('label').hidden=!input;
     if(input){field.onpaste=pasteSecret;field.oninput=()=>field.setCustomValidity('')}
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
     const name=group.querySelector('input');
     if(name&&!name.value.trim()){
       name.setCustomValidity('Isi label untuk item ini.');
       name.oninput=()=>name.setCustomValidity('');
       name.reportValidity();return;
     }
     const value=pasted??field.value;
     const data=name?{label:name.value,value}:input?value:undefined;
     if(!fits(op,data))return;
     busy=true;revision++;
     const response=send(op,data);
     conceal();scope.textContent='Memeriksa hasil…';
     try{
       let result=await response;
       if(!active||hidden()||seconds()<=0){leave();return}
       if(op==='view'){
         const reply=JSON.parse(result);
         if(typeof reply.display==='string'){
           showing=true;busy=false;revision++;
           row('Label',d.label);row(fieldText,reply.display);
           details.style.whiteSpace='pre-wrap';
           scope.textContent='Tutup setelah selesai.';
           go.hidden=go.disabled=true;
           field.closest('label').hidden=true;cancel.textContent='Tutup';form.hidden=false;
           return;
         }
         result=reply.status;
       }
       end(({saved:fieldText+(op==='copy'?' disalin.':' tersimpan.'),updated:fieldText+' diperbarui.',
             deleted:fieldText+' dihapus.',not_found:'Item tidak ditemukan.',
             label_exists:'Label sudah ada. Item lama tidak diubah.',invalid_label:'Label tidak valid.',
             provider_unavailable:'Penyedia tidak tersedia.',provider_configuration_required:'Konfigurasi penyedia belum lengkap.',
             provider_operation_unavailable:'Operasi tidak didukung.',locked:'Penyimpanan terkunci.',
             expired:'Waktu habis.',cancelled:'Dibatalkan.'})[result]||'Hasil belum terkonfirmasi.');
     }catch{end('Hasil belum terkonfirmasi. Periksa penyimpanan sebelum mencoba lagi.','cancel')}
   };
   offer();return;
 }
 const first=['use',...['save','stored','generate','manage'].filter(a=>d[a])];
 if(['google_save','google_update'].includes(d.manager))first.push(d.manager);
 let stage='input',changing=false;
 function addField(item){
   const line=document.createElement('label');
   line.textContent=item.field+(item.required?'':' (opsional)');
   let input=blank.cloneNode(false);
   if(item.type==='select-one'){
     input=document.createElement('select');
     input.add(new Option('Pilih…',''));
     item.choices.forEach((name,i)=>input.add(new Option(name,String(i+1))));
   }else if(item.type==='textarea'){
     input=document.createElement('textarea');
     input.spellcheck=false;input.maxLength=8192;input.autocapitalize='off';
   }else{
     input.classList.toggle('code',item.kind==='otp');
     if(['email','tel','url','number'].includes(item.type))input.inputMode=item.type==='number'?'decimal':item.type;
   }
   input.autocomplete='off';input.disabled=false;input.required=item.required;
   input.oninput=()=>group.querySelector('input,select,textarea').setCustomValidity('');
   line.append(input);group.append(line);
 }
 function show(where){
   disarm();stage=where;
   const actions=where==='input'?first:
     where==='manage'?['prepare_update','prepare_delete','back']:[where,'back'];
   for(const el of form.querySelectorAll('button')){
     el.disabled=el.hidden=el.value!=='cancel'&&!actions.includes(el.value);
   }
   resetField();
   field.disabled=field.closest('label').hidden=!!d.fields||!['input','update'].includes(where);
   if(d.fields)d.fields.forEach(addField);
   label.textContent=where==='update'?fieldText+' baru':d.field||fieldText;
   button('use').textContent=d.fields?'Isi kolom di situs':'Isi '+fieldText+' sekali';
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
   row('Proyek',d.project);row('Label',d.label);
   show('input');remaining(left());form.hidden=false;
 }
 function suspend(){
   if(!active)return;
   revision++;suspended=true;conceal();
   heading.textContent='';scope.textContent='Memeriksa kembali permintaan…';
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
   const inputs=Array.from(group.querySelectorAll('input,select,textarea'));
   if(action==='use'&&d.fields&&!inputs.some(n=>n.value)){
     inputs[0].setCustomValidity('Isi sedikitnya satu kolom.');inputs[0].reportValidity();return;
   }
   const data=action==='use'&&d.fields?inputs.map(n=>n.value):
      action==='update'?{confirmation:approval,replacement:field.value}:
      action==='delete'?{confirmation:approval}:['use','save','google_save','google_update'].includes(action)?field.value:undefined;
   if(!fits(action,data))return;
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
function theme(params){
 const colors={secondary_bg_color:'bg',bg_color:'card',text_color:'ink',hint_color:'muted',
               button_color:'accent',button_text_color:'fg',section_separator_color:'edge',
               destructive_text_color:'danger'};
 for(const [key,role] of Object.entries(colors)){
   const color=params?.[key];
   if(typeof color==='string'&&/^#[0-9a-f]{6}$/i.test(color))
     document.documentElement.style.setProperty('--'+role,color);
 }
}
// Native Mini App callbacks carry only visibility and colors, never actions or identity.
function hostEvent(type,data){
 if(type==='theme_changed'){theme(data?.theme_params);return}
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
function openMini(url){
 let raw='';
 if(url)try{
   const fragment=new URLSearchParams(url.hash.slice(1)), data=fragment.getAll('tgWebAppData');
   const refs=fragment.getAll('tgWebAppStartParam');
   const inline=/^[/]private(?:[/][A-Za-z0-9_-]{24})?$/.test(url.pathname)&&!url.search&&!refs.length;
   const ref=url.searchParams.get('tgWebAppStartParam');
   const direct=url.pathname==='/private'&&ref&&url.search==='?tgWebAppStartParam='+ref&&
      (!refs.length||(refs.length===1&&refs[0]===ref));
   if((inline||direct)&&!fragment.has('oc_task')&&data.length===1)raw=data[0];
   if(fragment.has('tgWebAppThemeParams'))theme(JSON.parse(fragment.get('tgWebAppThemeParams')));
 }catch{}
 retire();
 document.querySelector('main').replaceWith(pristine.cloneNode(true));
 render(raw,'__INLINE_LAUNCH__');
}
// Retire even on an empty launch. Ignore queued changes superseded by a
// newer navigation; never retire a fresh grant for an earlier event.
addEventListener('hashchange',event=>{if(event.newURL===location.href)openMini(takeLaunch())});
openMini(initial);
try{window.TelegramWebviewProxy?.postEvent('web_app_ready','{}')}catch{}"""

_LOCAL_LAUNCH = """{
 let key=initial?.hash.slice(1);
 if(Object.hasOwn(window,'__ocFormTicket')){
   key=window.__ocFormTicket;delete window.__ocFormTicket;
   document.body.classList.add('desktop');
 }
 render(initial?key:'');
 key='';
}"""

_SHELL = _SHELL.replace('__INPUT_BYTES__', str(MAX_INPUT_BYTES))
LOCAL_PAGE = _SHELL.replace('__LAUNCH__', _LOCAL_LAUNCH)
MINI_PAGE = _SHELL.replace('__LAUNCH__', _MINI_LAUNCH)
