"""Run the shipped scripts with synthetic markers, no browser profile or Telegram account."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.live_ui import LIVE_PAGE
from original_engine.private_ui import MINI_PAGE


@unittest.skipUnless(shutil.which('node'), 'Node required to run the embedded JavaScript')
class LaunchPrivacy(unittest.TestCase):
    def run_script(self, html, path, check):
        code = html.split('<script nonce="NONCE">', 1)[1].split('</script>', 1)[0]
        subprocess.run(['node', '-e', """
const assert = require('node:assert/strict'), vm = require('node:vm');
const [code,path] = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const marker = require('node:crypto').randomUUID();
const location = new URL('https://example.org'+path+'#tgWebAppData='+marker);
const history = {replaceState(a,b,url){location.href=new URL(url,location).href}};
const ctx = {location,history,URL,URLSearchParams,window:{},addEventListener(){}};
""" + check], input=json.dumps([code,path]), text=True, check=True, timeout=5)

    def test_no_fragment_even_if_ui_initialization_fails(self):
        for page, path in [(MINI_PAGE, '/private'), (LIVE_PAGE, '/live')]:
            with self.subTest(path=path):
                self.run_script(page, path, """
ctx.document=new Proxy({}, {get(){throw Error('UI unavailable')}});
assert.throws(()=>vm.runInNewContext(code,ctx), /UI unavailable/);
assert.ok(!location.href.includes(marker));
""")

    def test_rejected_history_update_drops_fragment_without_claiming(self):
        for page, path in [(MINI_PAGE, '/private'), (LIVE_PAGE, '/live')]:
            with self.subTest(path=path):
                self.run_script(page, path, """
history.replaceState=()=>{throw Error('history unavailable')};
location.replace=url=>{location.href=new URL(url,location).href};
const take=code.slice(code.indexOf('function takeLaunch('),code.indexOf('let initial='));
const launch=vm.runInNewContext(take+';takeLaunch()',ctx);
assert.ok(!launch);
assert.ok(!location.href.includes(marker));
assert.equal(location.pathname,path);
""")

    def test_launch_is_only_in_private_post_body(self):
        self._private_post(MINI_PAGE, '/private')

    def test_signed_start_clears_query_and_fragment_before_private_post(self):
        ref = 'b' * 32
        page = MINI_PAGE.replace('__INLINE_LAUNCH__', 'inline.test/' + ref)
        self._private_post(page, '/private?tgWebAppStartParam=' + ref)

    def _private_post(self, page, path):
        self.run_script(page, path, """
const el={cloneNode(){return el},replaceWith(){},querySelector(){return el},addEventListener(){}};
ctx.document={...el,getElementById(){return el}};
let request;
Object.assign(ctx,{performance,AbortController,setTimeout:()=>0,clearTimeout,fetch(url,options){
  assert.equal(location.href,'https://example.org/');
  request={url,...options};return new Promise(()=>{});
}});
vm.runInNewContext(code,ctx);
assert.ok(request && request.url==='/input' && request.method==='POST');
assert.ok(!JSON.stringify(request.headers).includes(marker));
assert.ok(JSON.parse(request.body).access===marker);
assert.equal(request.headers['X-Private-Request'],'body');
assert.equal(request.redirect,'error');
assert.equal(request.cache,'no-store');
""")

    def test_dm_launch_error_does_not_render_server_message_or_retain_url(self):
        ref = 'a' * 24
        self.run_script(MINI_PAGE.replace('__INLINE_LAUNCH__', 'inline.test/' + ref), '/private/' + ref, """
const el={cloneNode(){return el},replaceWith(){},replaceChildren(){},querySelector(){return el},
          querySelectorAll(){return []},addEventListener(){}};
ctx.document={...el,getElementById(){return el}};
let request;
Object.assign(ctx,{performance,AbortController,setTimeout:()=>0,clearTimeout,fetch(url,options){
  request=JSON.parse(options.body);return Promise.reject(new Error(marker));
}});
vm.runInNewContext(code,ctx);
setImmediate(()=>{
  assert.ok(request.access===marker && request.value==='inline.test/'+path.split('/').pop());
  assert.equal(location.href,'https://example.org/');
  assert.ok(el.hidden && !el.value && el.textContent && !el.textContent.includes(marker));
});
""")

    def test_live_answers_once_when_ice_gathering_stalls(self):
        self.run_script(LIVE_PAGE, '/live', """
const open=code.slice(code.indexOf('async function open(hash)'),code.indexOf('setInterval('));
async function check(stalled){
  const answers=[], timers=[];
  const peer={iceGatheringState:stalled?'gathering':'complete',
    localDescription:{sdp:'a=candidate:1'},setRemoteDescription(){},createAnswer(){},setLocalDescription(){}};
  const start=vm.runInNewContext('(()=>{let peer;'+open+';return open})()',{
    URLSearchParams, RTCPeerConnection:function(){return peer},
    setTimeout:(fn,ms)=>timers.push({fn,ms}), clearTimeout(){},
    signal:async(action,value)=>{
      if(action==='open')return {claim:'one',offer:'offer',iceServers:[]};
      answers.push(value.sdp);
    }
  });
  const done=start(location.hash.slice(1));
  await new Promise(resolve=>setImmediate(resolve));
  if(stalled){
    assert.equal(answers.length,0);
    assert.ok(timers.length && timers[0].ms>0 && timers[0].ms<45000);
    timers[0].fn();
  }
  await done;
  peer.iceGatheringState='complete';peer.onicegatheringstatechange?.();
  assert.deepEqual(answers,['a=candidate:1']);
}
(async()=>{await check(false);await check(true)})().catch(e=>{console.error(e);process.exitCode=1});
""")

    def live_receiver(self, check):
        self.run_script(LIVE_PAGE, '/live', """
let assigned=0;
const node=()=>({remove(){},removeAttribute(){this.image=''},querySelector(){return {}},dataset:{},
                 set src(v){assigned++;this.image=v},get src(){return this.image}});
const row={thumb:node(),mini:node(),tile:node(),rail:node()};
const page=node(), text={value:marker}, controls={text};
const receiver=code.slice(code.indexOf('function clearImage('),code.indexOf('page.onpointerdown='));
const state={status:{},
  page, rows:new Map([['w',row]]), active:{window:'w',tab:'a'}, $:k=>controls[k]??{},
  peer:{connectionState:'connected'}, hidden:false, document:{}, awaitingView:0, last:0,
  tabs:{selectedIndex:0,options:[{value:'a'}]}, states:{private:'private',live:'live',opening:'opening'}, TextDecoder, incoming:null
};
const {receive,input,select}=vm.runInNewContext('(()=>{'+receiver+';return {receive,input,select}})()',state);
const send=(status,size)=>receive({data:JSON.stringify({event:'page',window:'w',tab:'a',tabs:['a'],status,size})});
""" + check)

    def test_live_tab_label_and_input_follow_the_displayed_frame(self):
        self.live_receiver("""
const option=state.tabs.options[0], actions=[];
state.send=data=>actions.push(data);
const frame=id=>receive({data:JSON.stringify({event:'page',window:'w',tab:'a',tabs:['a'],
    origin:'https://example.org',status:'live',frame:id,focus:'field',size:marker.length})});
frame('one');receive({data:Buffer.from(marker)});
assert.equal(option.textContent,'Tab 1 · https://example.org');
page.complete=true;page.naturalWidth=100;
input({action:'tap'});
frame('two');input({action:'tap'});
receive({data:Buffer.from(marker)});input({action:'tap'});
assert.deepEqual(actions.map(a=>a.frame),['one','two']);
receive({data:JSON.stringify({event:'changed',window:'w'})});
assert.equal(row.meta.status,'opening');
assert.equal(option.textContent,'Tab 1');
frame('three');receive({data:Buffer.from(marker)});
send('private',0);
assert.equal(option.textContent,'Tab 1');
assert.ok(!page.src && !row.thumb.src && !row.mini.src);
""")

    def test_select_while_first_frame_arrives_keeps_matching_bytes(self):
        self.live_receiver("""
state.active=null;
state.telegram=state.send=row.rail.setAttribute=state.tabs.replaceChildren=()=>{};
receive({data:JSON.stringify({event:'page',window:'w',tab:'a',tabs:['a'],
    status:'live',frame:'new',focus:'',size:marker.length})});
receive({data:Buffer.from(marker.slice(0,3))});
select('w','a');
assert.ok(!page.src && !row.thumb.src);
receive({data:Buffer.from(marker.slice(3))});
assert.equal(page.dataset.frame,'new');
assert.equal(page.src,'data:image/jpeg;base64,'+marker);
""")

    def test_private_status_discards_an_incomplete_live_frame(self):
        self.live_receiver("""
send('live',marker.length);
send('private',0);
receive({data:Buffer.from(marker)});
assert.ok(!row.thumb.src && !row.mini.src && !page.src && !text.value);
assert.equal(assigned,0); // Not even a transient assignment to an image element.
""")

    def test_private_window_clears_viewer_and_draft_during_tab_change(self):
        self.live_receiver("""
page.src=row.thumb.src=row.mini.src=marker;
const hide=window=>receive({data:JSON.stringify({event:'page',window,tab:'b',tabs:['a','b'],status:'private'})});
state.rows.set('other',{thumb:node(),mini:node(),tile:node()});
hide('other');
assert.ok(page.src && text.value);
hide('w');
assert.ok(!page.src && !text.value && !row.thumb.src && !row.mini.src);
assert.equal(state.active.tab,'a');
""")

    def test_removing_window_drops_partial_image(self):
        self.live_receiver("""
state.active=null;
send('live',marker.length+1);
receive({data:Buffer.from(marker)});
assert.ok(state.incoming?.raw);
receive({data:JSON.stringify({event:'windows',ids:[]})});
assert.ok(!state.incoming);
""")

    def test_failed_interaction_drops_draft_thumbnails_and_late_bytes(self):
        self.live_receiver("""
page.src=row.thumb.src=row.mini.src=marker;
send('live',marker.length);
receive({data:JSON.stringify({event:'changed',window:'w'})});
receive({data:Buffer.from(marker)});
assert.ok(!text.value && !page.src && !row.thumb.src && !row.mini.src);
assert.equal(assigned,3);
""")
