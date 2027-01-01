"""Self-contained Telegram WebView. No desktop capture, persistence or client libraries."""

LIVE_PAGE = r"""<!doctype html>
<html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Live Browser</title>
<style nonce="NONCE">
:root{color-scheme:light dark;--bg:#f5f7fa;--surface:#fff;--ink:#152238;--muted:#516079;--accent:#1754b4;--on:#fff}
@media(prefers-color-scheme:dark){:root{--bg:#111923;--surface:#1c2938;--ink:#edf3fa;--muted:#aabacc;--accent:#86bfff;--on:#102137}}
*{box-sizing:border-box} [hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.35 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:1160px;margin:auto;padding:20px 16px max(16px,env(safe-area-inset-bottom))}
h1{font-size:26px;letter-spacing:-.7px;margin:2px 0 0}
small,#status,.state{font-size:13px;color:var(--muted)}
#status{margin:6px 0 21px}button,select,input{font:inherit;color:inherit;background:var(--surface);border:0;border-radius:12px;padding:9px 12px;min-height:44px}
button,select{cursor:pointer}button:focus-visible,select:focus-visible{outline:3px solid var(--accent)}
#tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr));gap:16px}
.tile{padding:0;overflow:hidden;text-align:start;box-shadow:0 2px 8px #1123400b}
.picture{display:grid;place-items:center;aspect-ratio:16/10;background:#0b1018;color:#c6cfdb;font-size:13px}
.picture>*{grid-area:1/1}.picture img{height:100%;width:100%;object-fit:contain;min-height:0}
.caption{padding:12px 14px;display:block}.caption b{display:block;text-overflow:ellipsis;overflow:hidden;white-space:nowrap;margin-bottom:4px}
#viewer{position:fixed;inset:0 0 auto;height:100dvh;padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left);display:flex;flex-direction:column;background:var(--surface)}
nav,#keys,#rail{display:flex;align-items:center;gap:6px;padding:5px 8px;flex-shrink:0}
nav{flex-wrap:wrap}nav select{min-width:60px;flex:1;font-weight:600}
nav button{color:var(--accent);font-weight:600;padding:7px}
#stage{display:grid;flex:1;min-height:0;place-items:center;position:relative;background:#0b1018;color:#c6cfdb}
#page{position:absolute;max-width:100%;max-height:100%;touch-action:none;user-select:none;-webkit-user-drag:none}
#keys input{flex:1;min-width:0;background:var(--bg)}
#keys button[type=submit]{background:var(--accent);color:var(--on)}
#rail{overflow:auto;gap:10px}
#rail button{position:relative;display:flex;font-size:13px;align-items:center;gap:7px;white-space:nowrap;padding:4px 7px;border-radius:9px}
#rail [aria-current=true]{outline:2px solid var(--accent);color:var(--accent)}
#rail [aria-current=true]::after{content:"✓";font-weight:bold}
#rail img{width:52px;height:36px;object-fit:contain;background:#0b1018}
@media(orientation:landscape) and (max-height:500px){nav,#rail{padding-block:2px}#rail img{height:29px}}
</style></head>
<body><main><small>ORIGINAL CHROME</small><h1>Live Browser</h1>
<p id="status" role="status">Menghubungkan…</p><div id="tiles"></div></main>
<section hidden id="viewer">
<nav><button id="back">‹ Galeri</button><strong id="window"></strong><select id="tabs" aria-label="Tab tugas"></select>
<span class="state" id="health"></span><button id="type" aria-label="Ketik di halaman">Ketik</button></nav>
<div id="stage"><span id="note"></span><img id="page" alt="Halaman Chrome terpilih" draggable="false" hidden></div>
<form id="keys" hidden autocomplete="off"><input id="text" placeholder="Teks untuk halaman" aria-label="Teks untuk halaman" autocomplete="off" autocapitalize="off" spellcheck="false">
<button type="button" id="erase" aria-label="Hapus karakter">⌫</button><button type="submit">Kirim</button></form>
<div id="rail" aria-label="Jendela lain"></div></section>
<script nonce="NONCE">
(()=>{
'use strict';
function takeLaunch(){
 const hash=location.hash.slice(1);
 try{history.replaceState(null,'','/live');return hash}catch{
   if(hash)try{location.replace('#')}catch{}
   return '';
 }
}
let initial=takeLaunch();
// A second fragment must neither linger nor authorize another stream.
addEventListener('hashchange',()=>{if(location.hash)takeLaunch()});
const $=id=>document.getElementById(id), status=$('status'), page=$('page'), tabs=$('tabs');
let peer, channel, seq=0, active=null, start=null, incoming=null, last=0, hidden=false;
let awaitingView=-1;
const windowNumbers=new Map();
const rows=new Map(), states={opening:'Menghubungkan…',live:'Langsung',private:'Tampilan privat',
 waiting:'Gambar terhenti',closed:'Jendela ditutup'};
function theme(params){
 for(const [attr,role] of Object.entries({secondary_bg_color:'bg',bg_color:'surface',text_color:'ink',
     hint_color:'muted',button_color:'accent',button_text_color:'on'})){
   const color=params?.[attr];
   if(typeof color==='string'&&/^#[a-f0-9]{6}$/i.test(color))document.documentElement.style.setProperty('--'+role,color);
 }
}
function send(data){
 if(peer?.connectionState!=='connected'||channel?.readyState!=='open')return;
 channel.send(JSON.stringify({...data,sequence:++seq}));
 return seq;
}
function telegram(event,data={}){
 try{window.TelegramWebviewProxy?.postEvent(event,JSON.stringify(data))}catch{}
}
function clearImage(el){el.hidden=true;el.removeAttribute('src')}
function tabLabel(origin){
 const i=tabs.selectedIndex, option=tabs.options[i];
 if(!option)return;
 const name='Tab '+(i+1)+(origin?' · '+origin:'');
 if(option.textContent!==name)option.textContent=name;
}
function reset(){
 tabLabel();
 clearImage(page);page.dataset.frame=page.dataset.focus='';start=null;$('text').value='';$('keys').hidden=true;$('type').disabled=true;
 $('note').textContent=$('health').textContent=states.opening;
}
function gallery(){
 const old=active;active=null;reset();$('viewer').hidden=true;
 telegram('web_app_setup_swipe_behavior',{allow_vertical_swipe:true});
 send({action:'gallery'});
 const tile=rows.get(old?.window)?.tile;
 tile?.focus({preventScroll:true});tile?.scrollIntoView({block:'nearest'});
}
function select(key,tab){
 const row=rows.get(key);if(!row||!tab)return;
 if(!active){
   telegram('web_app_expand');
   telegram('web_app_setup_swipe_behavior',{allow_vertical_swipe:false});
 }
 reset();active={window:key,tab};$('viewer').hidden=false;$('window').textContent='J'+row.no;
 for(const [k,r] of rows)r.rail.setAttribute('aria-current',String(k===key));
 tabs.replaceChildren();
 send({action:'select',...active});
 paint(row);
}
function make(key){
 if(!windowNumbers.has(key))windowNumbers.set(key,windowNumbers.size+1);
 const no=windowNumbers.get(key),tile=document.createElement('button'),rail=document.createElement('button');
 tile.className='tile';
 tile.innerHTML='<span class="picture"><span></span><img hidden alt=""></span><span class="caption"><b></b><small></small></span>';
 const thumb=tile.querySelector('img'),mini=document.createElement('img');
 mini.alt='';clearImage(mini);rail.append(mini,'J'+no);
 const row={no,tile,rail,thumb,mini,frame:'',meta:null};
 tile.onclick=rail.onclick=()=>select(key,row.meta?.tab);
 $('tiles').append(tile);$('rail').append(rail);rows.set(key,row);
}
function wipe(row,discardIncoming=true){
 if(discardIncoming&&incoming&&incoming.window===row.meta?.window)incoming=null;
 row.frame='';clearImage(row.thumb);clearImage(row.mini);
 row.tile.querySelector('b').textContent='Jendela '+row.no;
}
function paint(r){
 const m=r.meta;if(!m)return;
 const ok=m.status==='live'&&m.frame&&m.frame===r.frame;
 const label=ok?states.live:m.status==='live'?states.opening:states[m.status];
 // Selecting a tile can repaint it between chunks of the same live frame.
 if(!ok)wipe(r,m.status!=='live');
 r.tile.querySelector('.picture span').textContent=ok?'':label;
 r.tile.querySelector('b').textContent=ok?m.origin:'Jendela '+r.no;
 r.tile.querySelector('small').textContent=(ok?'Jendela '+r.no+' · ':'')+label;
 if(active?.window!==m.window)return;
 if(!m.tabs.includes(active.tab)){gallery();return}
 if(m.tab!==active.tab){
   // A private phase can cover the whole window while tab selection is in flight.
   if(m.status==='private'){reset();$('note').textContent=$('health').textContent=label}
   return;
 }
 if([...tabs.options].map(o=>o.value).join()!==m.tabs.join()){
   tabs.replaceChildren(...m.tabs.map((t,i)=>new Option('Tab '+(i+1),t)));
 }
 tabs.value=m.tab;
 if(!ok||page.dataset.focus!==m.focus)reset();
 if(ok)tabLabel(m.origin);
 if(!ok){$('note').textContent=label}
 else if(page.dataset.frame!==r.frame){
   page.dataset.focus=m.focus;
   $('note').textContent='';page.dataset.frame=r.frame;page.src=r.thumb.src;page.hidden=false;
 }
 $('type').disabled=!ok;$('health').textContent=label;
}
function disconnect(message='Koneksi terputus.'){
 if(active)gallery();
 incoming=null;last=0;awaitingView=-1;
 for(const r of rows.values()){wipe(r);r.tile.remove();r.rail.remove()}
 rows.clear();status.textContent=message;
}
function receive(event){
 if(hidden||document.hidden||peer.connectionState!=='connected')return;
 // Ignore frames buffered before the user returned, including partial images.
 if(awaitingView){
   if(typeof event.data==='string'){
     const m=JSON.parse(event.data);
     if(m.event==='visibility'&&m.sequence===awaitingView)awaitingView=0;
   }
   return;
 }
 last=Date.now();
 if(typeof event.data!=='string'){
   if(!incoming)return;
   incoming.raw+=new TextDecoder().decode(event.data);
   if(incoming.raw.length<incoming.size)return;
   const m=incoming;incoming=null;
   const r=rows.get(m.window);if(!r||m.raw.length!==m.size)return;
   r.frame=m.frame;r.last=last;
   r.thumb.src=r.mini.src='data:image/jpeg;base64,'+m.raw;
   r.thumb.hidden=r.mini.hidden=false;paint(r);return;
 }
 const m=JSON.parse(event.data);
 if(m.event==='windows'){
   for(const [key,r] of rows)if(!m.ids.includes(key)){
     if(active?.window===key)gallery();
     wipe(r);r.tile.remove();r.rail.remove();rows.delete(key);
   }
   for(const id of m.ids)if(!rows.has(id))make(id);
   status.textContent=rows.size?rows.size+' jendela · Pilih untuk memperbesar':'Belum ada jendela agent.';
   $('rail').hidden=rows.size<2;
 }else if(m.event==='page'){
   const r=rows.get(m.window);if(!r)return;
   const previous=r.meta;r.meta=m;
   // Never hand late bytes from the previous frame to an image decoder.
   if(incoming?.window===m.window)incoming=null;
   if(m.status==='live'&&m.size){
     if(previous&&(previous.tab!==m.tab||previous.origin!==m.origin))paint(r);
     if(!r.frame)r.last=last;
     incoming={...m,raw:''};return;
   }
   r.last=last;
   if(m.status==='live'&&m.frame&&r.frame!==m.frame)
     send({action:'refresh',window:m.window,tab:m.tab,frame:m.frame});
   paint(r);
 }else if(m.event==='changed'){
   const r=rows.get(m.window);
   if(r?.meta?.status==='live'){r.meta.status='opening';paint(r)}
   else if(r)wipe(r);
   if(active?.window===m.window){reset();$('note').textContent='Halaman berubah. Menunggu gambar baru…'}
 }
}
// Activity on a different window cannot keep a stalled preview live.
function fresh(row){return row?.meta?.status==='live'&&Date.now()-row.last<=5000}
function input(data){
 const row=rows.get(active?.window);
 if(!active||!fresh(row)||row.meta.tab!==active.tab)return;
 const typing=data.action==='text'||data.action==='key';
 if(typing?row.meta.focus!==page.dataset.focus:row.meta.frame!==page.dataset.frame)return;
 if(!page.hidden&&page.complete&&page.naturalWidth&&page.dataset.frame&&!hidden&&!document.hidden)
    return send({...data,...active,frame:page.dataset.frame,focus:page.dataset.focus});
}
function position(e){
 const b=page.getBoundingClientRect(), x=(e.clientX-b.x)/b.width,y=(e.clientY-b.y)/b.height;
 return x>=0&&x<1&&y>=0&&y<1?{x,y}:null;
}
page.onpointerdown=e=>{
 const p=position(e);
 start=e.isPrimary&&p?{...p,frame:page.dataset.frame}:null;
 if(start)page.setPointerCapture(e.pointerId);
};
page.onpointercancel=()=>{start=null};
page.onpointerup=e=>{
 const a=start,b=position(e);start=null;
 if(!a||!b||!e.isPrimary||a.frame!==page.dataset.frame)return;
 const dx=a.x-b.x,dy=a.y-b.y;
 input(Math.hypot(dx*page.width,dy*page.height)<7?{action:'tap',...b}:{action:'scroll',x:a.x,y:a.y,dx,dy});
};
page.onwheel=e=>{const p=position(e);if(p){e.preventDefault();input({action:'scroll',...p,dx:e.deltaX/page.width,dy:e.deltaY/page.height})}};
$('back').onclick=gallery;tabs.onchange=()=>select(active.window,tabs.value);
$('type').onclick=()=>{$('keys').hidden=!$('keys').hidden;if(!$('keys').hidden)$('text').focus();else $('text').value=''};
$('keys').onsubmit=e=>{
 e.preventDefault();const text=$('text').value;
 if(input(text?{action:'text',text}:{action:'key',key:'Enter'}))$('text').value='';
};
$('erase').onclick=()=>input({action:'key',key:'Backspace'});
function visibility(){
 const visible=!document.hidden&&!hidden;
 if(!visible)disconnect('Tampilan dijeda.');
 else if(last)return;
 awaitingView=send({action:'visibility',visible})||-1;
}
document.addEventListener('visibilitychange',visibility);
addEventListener('pagehide',()=>{peer?.close();disconnect()});
function resize(){
 start=null;
 const viewport=window.visualViewport;
 if(!viewport)return;
 $('viewer').style.height=viewport.height+'px';
 $('viewer').style.top=viewport.offsetTop+'px';
}
addEventListener('resize',resize);
window.visualViewport?.addEventListener('resize',resize);
window.visualViewport?.addEventListener('scroll',resize);
resize();
function hostEvent(event,data){
 if(event==='theme_changed')theme(data?.theme_params);
 if(event==='visibility_changed'){hidden=!data.is_visible;visibility()}
}
window.Telegram={WebView:{receiveEvent:hostEvent}};
window.TelegramGameProxy={receiveEvent:hostEvent};window.TelegramGameProxy_receiveEvent=hostEvent;
telegram('web_app_ready');
async function signal(action,value){
 const reply=await fetch('SIGNAL_ORIGIN/live/signal',{method:'POST',cache:'no-store',credentials:'omit',
    redirect:'error',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,value})});
 if(!reply.ok)throw Error();
 return reply.json();
}
async function open(hash){
 const params=new URLSearchParams(hash);
 if(params.getAll('tgWebAppData').length!==1)throw Error();
 try{theme(JSON.parse(params.get('tgWebAppThemeParams')))}catch{}
 const {claim,offer,iceServers}=await signal('open',{data:params.get('tgWebAppData'),button:'__LIVE_BUTTON__'});
 peer=new RTCPeerConnection({iceServers});
 peer.onconnectionstatechange=()=>{
   if(peer.connectionState==='connected')visibility();
   if(['failed','closed','disconnected'].includes(peer.connectionState)){
     if(peer.connectionState==='failed')peer.close();
     disconnect();
   }
 };
 peer.ondatachannel=event=>{
   channel=event.channel;channel.binaryType='arraybuffer';
   channel.onmessage=receive;channel.onclose=()=>disconnect();
   channel.onopen=visibility;
 };
 await peer.setRemoteDescription({type:'offer',sdp:offer});
 await peer.setLocalDescription(await peer.createAnswer());
 if(peer.iceGatheringState!=='complete')await new Promise(resolve=>{
   // One answer per claim. Don't let a slow network interface exhaust the 45s offer.
   const done=()=>{clearTimeout(timer);peer.onicegatheringstatechange=null;resolve()};
   const timer=setTimeout(done,5000);
   peer.onicegatheringstatechange=()=>{if(peer.iceGatheringState==='complete')done()};
 });
 if(peer.connectionState==='closed')return;
 await signal('answer',{claim,sdp:peer.localDescription.sdp});
}
setInterval(()=>{
 for(const r of rows.values())if(r.meta?.status==='live'&&!fresh(r)){
   r.meta.status='waiting';paint(r);
 }
},1000);
open(initial).catch(()=>{peer?.close();disconnect('Live Browser tidak terhubung. Buka dari tombol di chat.')});
initial='';
})();
</script></body></html>"""
