"""T44–45: actual signed Mini App UI via loopback with a second, isolated mobile-size Chrome.

The Telegram test issuer and an invisible AppKit AX peer are test fixtures. No
physical phone, bot traffic, real credentials, desktop input or daily Chrome.
"""

import base64
import json
import os
import sys
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlencode

from isolated_chrome import browser, server
from native_surface_chrome import ax_peer
from private_chrome import local_tls
from private_window import wait
from reading_chrome import Page, tab
from viewport_chrome import settings
from test_private_identity import PrivateIdentity
from telegram_visibility import signal
from original_engine.channels import Channels
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.task import Identity, Task
from original_engine.telegram_private import MiniHandler, verify


def check_writer_notice(task, panel, js, update, current):
    """No new agent action should be necessary to clear a dismissed native notice."""
    canvas = "document.querySelector('canvas').width"
    notice = "document.querySelector('dl').textContent.includes('Dialog Chrome')"
    wait(lambda: js(canvas))
    control, target = panel.controller, task.engine.target
    update(b's')
    try:
        task.perform('inspect')
    except EngineError as exc:
        assert str(exc) == 'native_dialog_pending', str(exc)
    else:
        raise AssertionError('agent ignored the dialog')
    wait(lambda: js(notice) and not js(canvas))
    assert panel.view()['private'] and task.engine.surface.held
    before = task.engine.fixed.sequence
    update(b'c')
    try:
        wait(lambda: not js(notice) and js(canvas))
    except AssertionError:
        print(json.dumps({'notice_after_close': bool(js(notice)), 'frame_after_close': bool(js(canvas)),
                          'heartbeats_active': not control.expired}), flush=True)
        raise
    assert panel.controller is control and task.engine.target == target
    assert task.phase == 'active' and not task.engine.surface.held and not panel.view()['private']
    assert task.engine.fixed.sequence == before and current('!presses && scrollY===0')
    print(json.dumps({'writer_notice_cleared': True, 'replayed_actions': 0}), flush=True)


def check_direct_layout(js, selected):
    # Same labels elsewhere in the page are never enough to locate a control.
    # Two different offers can be a few pixels apart in a phone-sized preview.
    assert selected("""(()=>{
      const near=document.createElement('details');
      near.id='adjacent';
      near.innerHTML='<summary>Ringkasan</summary>';
      report.after(near);return true
    })()""")
    wait(lambda: js("document.querySelectorAll('[data-kind=expand]').length===2"))
    assert js("!document.querySelector('[data-direct]')"), 'overlapping buttons must use the list'
    assert selected("adjacent.querySelector('summary').textContent='Detail';true")
    wait(lambda: js("!!document.querySelector('[data-kind=down]') && !document.querySelector('[data-kind=expand]')"))
    assert js("!document.querySelector('[data-direct]')")
    assert selected("adjacent.remove();true")
    wait(lambda: js("!!document.querySelector('[data-direct=expand]')"))
    # The WebView changed width, without a window resize. Even before the
    # observer runs, an event from the old layout must not dispatch anything.
    assert js("""(()=>{
      window.oldSpot=document.querySelector('[data-direct=expand]');
      const parent=document.querySelector('.viewport');
      parent.style.width='70%';oldSpot.click();
      return !!document.querySelector('[data-kind=expand]') && oldSpot.isConnected
    })()""")
    wait(lambda: js("!oldSpot.isConnected"))
    assert js("""(()=>{
       const parent=document.querySelector('.viewport');
       oldSpot.click();delete window.oldSpot;parent.style.width='';
       return !!document.querySelector('[data-kind=expand]')
    })()""")
    wait(lambda: js("!!document.querySelector('[data-direct=expand]')"))
    assert selected("!report.open && !openings && !presses")


def check_preview_age(js, selected, control, touch):
    """Simulate elapsed sleep in the viewer only, never change the task or OS clock."""
    ready, release = threading.Event(), threading.Event()
    receive = control.receive
    sent, cleared = [], []

    def hold(owner, action, value=None):
        if action == 'read_step':
            sent.append(action)
        result = receive(owner, action, value)
        if action == 'preview' and not ready.is_set():
            assert json.loads(result)['choices']
            ready.set()
            assert release.wait(3)
        return result

    empty = """!document.querySelector('canvas').width &&
        !document.querySelector('[data-action=read_step]') &&
        !!document.querySelector('[data-action=resume]') && !!document.querySelector('[data-action=stop]')"""
    fresh = "!!document.querySelector('[data-direct=expand]')"
    signal(js, False)
    with patch.object(control, 'receive', side_effect=hold):
        try:
            signal(js, True)
            assert ready.wait(3) and js(empty)
            assert js("window.testWall=Date.now;Date.now=()=>testWall()+3000;true")
            release.set()
            wait(lambda: js(fresh) or js("document.querySelector('figcaption').innerText.includes('Menunggu')"))
            retired = js(empty)
            for selector in ('[data-direct=expand]', '[data-kind=expand]'):
                signal(js, False)
                assert js("Date.now=testWall;true")
                signal(js, True)
                wait(lambda: js(fresh))
                # Release a trusted touch before a suspended erase timer can run.
                touch.start(selector)
                if selector == '[data-direct=expand]':
                    assert js("Date.now=()=>testWall()+3000;true")
                else:
                    # A wall clock rollback cannot extend the monotonic budget.
                    assert js("""Date.now=()=>testWall()-60000;
                        const tick=performance.now.bind(performance);
                        performance.now=()=>tick()+3000;performance.now()>tick()+2500""")
                touch.end()
                wait(lambda: sent or js(empty))
                cleared.append(js(empty))
                if sent:
                    break
        finally:
            release.set()
            js("delete performance.now;if(window.testWall){Date.now=testWall;delete window.testWall}")
    print(json.dumps(dict(late_frame_retired=retired, old_buttons_removed=cleared, stale_steps=len(sent))), flush=True)
    assert retired and cleared == [True, True] and not sent
    assert selected('!report.open && !openings && !presses')
    wait(lambda: js(fresh))


def check_pending_stop(js, selected, ctl, choose, task, *, before, offline=None):
    """Delay the reply or hold the final check before a disclosure."""
    from original_engine import reading

    held, release = threading.Event(), threading.Event()
    calls = []
    receive = ctl.receive
    ready = reading.ready

    def pending():
        held.set()
        assert release.wait(9)

    def check(*args):
        if before and step == 'collapse':
            pending()
        return ready(*args)

    def delay(owner, action, value=None):
        if action not in ('status', 'preview'):
            calls.append(action)
        result = receive(owner, action, value)
        if action == 'read_step':
            if before and step == 'collapse':
                assert result == 'reconcile'
            else:
                assert result == 'view_changed'
                pending()
        return result

    assert js("""(()=>{
      const text=Response.prototype.text;
      window.stepReplies=0;
      Response.prototype.text=async function(){
        const body=await text.call(this);
        if(body==='view_changed'||body==='reconcile'){
          if(window.deferStep)await new Promise(resolve=>window.finishStep=resolve);
          stepReplies++;
        }
        return body;
      };
      return true;
    })()""")
    if offline:
        assert js("window.deferStep=true")
    stopped = "document.body.innerText.includes('Tugas dihentikan') && !document.querySelector('[data-action]')"
    with patch.object(ctl, 'receive', side_effect=delay), patch.object(reading, 'ready', check):
        for step in ('expand', 'collapse'):
            held.clear()
            release.clear()
            try:
                choose('[data-kind=' + step + ']')
                assert held.wait(3) and task.phase == 'paused'
                expected = 'true' if step == 'expand' or before else 'false'
                wait(lambda: selected('openings===1&&report.open===' + expected))
                assert ctl.panel.moving == (before and step == 'collapse')
                wait(lambda: js("!!document.querySelector('[data-action=stop]')"))
                assert js("""document.querySelectorAll('[data-action]').length===1 &&
                    !document.querySelector('canvas').width &&
                    document.body.innerText.includes('Menunggu hasil tindakan')""")
                assert js('stepReplies') == int(step == 'collapse')
                if offline:
                    # The site changed and the HTTPS response reached the viewer,
                    # but the WebView hasn't delivered its result to the panel yet.
                    release.set()
                    wait(lambda: js("typeof window.finishStep==='function'"))
                    previous = ctl.panel.seq
                    offline(True)
                    wait(lambda: js("!navigator.onLine && !document.querySelector('[data-action]')"))
                    offline(False)
                    wait(lambda: js("navigator.onLine && !!document.querySelector('[data-action=stop]')"))
                    assert ctl.panel.seq == previous + 1 and ctl.panel.controller is ctl
                    assert task.phase == 'paused' and js("""document.querySelectorAll('[data-action]').length===1 &&
                        !document.querySelector('canvas').width && document.body.innerText.includes('Koneksi pulih')""")
                if step == 'expand':
                    assert js("window.heldStop=document.querySelector('[data-action=stop]');true")
                else:
                    choose('[data-action=stop]')
                    wait(lambda: task.phase == 'stopped' and js(stopped))
            finally:
                release.set()
                if offline:
                    js("window.finishStep?.();delete window.finishStep")
            if step == 'expand':
                wait(lambda: js("stepReplies===1 && !!document.querySelector('[data-kind=collapse]')"))
                assert js("heldStop.click();!heldStop.isConnected") and task.phase == 'paused'
        wait(lambda: js('stepReplies===2'))
        # The next heartbeat must not repaint or resume after the old reply.
        time.sleep(1.3)
        expected = ['read_step', 'resync'] if offline else ['read_step']
        assert js(stopped) and calls == expected * 2 + ['stop'], calls


def run(runtime, links=False, reconnect=False, gestures=False, direct=False, stop_pending=None):
    if direct and not (gestures and links and reconnect):
        raise ValueError('direct requires the full gestural recovery test')
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires disposable host')
    auth = PrivateIdentity()
    auth.setUp()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        pem = root / 'test.pem'
        with (
            local_tls(export=pem) as (tls, pin),
            browser(local_cert_pin=pin) as lab,
            browser(local_cert_pin=pin) as phone,
            server(Page, tls=tls) as site,
            server(Page, tls=tls) as sibling,
            lab.task() as first,
            lab.task() as other,
            patch(
                'original_engine.telegram_private.verify',
                side_effect=lambda s, b, n: verify(s, b, n, public_key=auth.public),
            ),
            ExitStack() as native,
        ):
            config = settings(pem)
            notices = []
            channels = Channels(lambda: config, lambda text: notices.append(text) or SimpleNamespace(ok=True))
            python = Distribution(runtime).python()
            task = Task(Identity(root, 'chat', 'a', 'local', 'Default'), python, first)
            peer = Task(Identity(root, 'peer', 'b', 'local', 'Default'), python, other)
            private = lab.pages()
            wire = phone.control
            screens = []
            try:
                peer.perform('open', url=sibling + '/peer')
                chosen = task.perform('open', url=sibling + '/' + Page.marker)['target']
                for i in range(4):
                    task.perform('new_tab', url=site + '/page/' + str(i))
                ctx = dict(platform='telegram', actor='42', chat_id='42', chat_type='dm')
                assert channels.monitor(task, **ctx)['status'] == 'monitor_sent'
                panel = task.panel
                agent = task.engine.target
                update = native.enter_context(ax_peer(root, first, agent))
                current = tab(lab, agent)
                selected = tab(lab, chosen)
                assert len(notices) == 1 and agent != chosen
                assert len(panel.view()['tabs']) == 5
                slot = panel.slots[chosen]
                auth.start = notices[0].split('=')[-1]
                auth.now = int(time.time())
                viewer = wire.call('Target.createTarget', dict(url='about:blank', newWindow=True))['targetId']
                sid = wire.call('Target.attachToTarget', dict(targetId=viewer, flatten=True))['sessionId']
                wire.call(
                    'Emulation.setDeviceMetricsOverride',
                    dict(width=390, height=844, deviceScaleFactor=1, mobile=True),
                    sid,
                )
                wire.call('Network.enable', {}, sid)

                def connect():
                    auth.now = int(time.time())
                    link = config['origin'] + '/#' + urlencode({'tgWebAppData': auth.launch()})
                    wire.call('Page.navigate', dict(url=link), sid)

                def js(source):
                    reply = wire.call('Runtime.evaluate', dict(expression=source, returnByValue=True), sid)
                    return reply.get('result', {}).get('value')

                touch = None

                def choose(selector):
                    if direct and selector in ('[data-kind=expand]', '[data-kind=follow]'):
                        selector = selector.replace('data-kind', 'data-direct')
                    wait(lambda: js('!!document.querySelector(' + json.dumps(selector) + ')'))
                    if touch:
                        touch.tap(selector)
                        return
                    assert js(
                        '(()=>{const b=document.querySelector('
                        + json.dumps(selector)
                        + '); if(!b)return false;b.click();return true})()'
                    )

                def act(name):
                    choose('[data-action=' + name + ']')

                def offline(value):
                    wire.call(
                        'Network.emulateNetworkConditions',
                        dict(offline=value, latency=0, downloadThroughput=-1, uploadThroughput=-1),
                        sid,
                    )

                def audit(tag):
                    assert js('location.origin') == config['origin']
                    assert js('!location.hash&&!localStorage.length&&!sessionStorage.length')
                    assert js('document.documentElement.scrollWidth<=innerWidth')
                    content = js('document.documentElement.outerHTML')
                    assert all(
                        marker not in content
                        for marker in (Page.marker, agent, chosen, peer.engine.target, auth.start)
                    )
                    if os.getenv('OC_VIEW_AUDIT') == 'yes':
                        path = Path.home() / ('read-' + tag + '.png')
                        with path.open('xb') as out:
                            out.write(
                                base64.b64decode(
                                    wire.call(
                                        'Page.captureScreenshot', dict(captureBeyondViewport=True), sid
                                    )['data']
                                )
                            )
                        screens.append(tag)

                connect()
                check_writer_notice(task, panel, js, update, current)
                act('pause')
                act('takeover')
                wait(
                    lambda: panel.view()['takeover'] and js("!!document.querySelector('[data-kind=expand]')")
                )
                assert task.phase == 'paused'
                assert js("document.querySelectorAll('[data-action=select]').length===5")
                choose(f'[data-action=select]:nth-child({slot})')
                wait(lambda: panel.selected == slot and js("!!document.querySelector('[data-kind=expand]')"))
                assert js("document.querySelector('figcaption').innerText").endswith(sibling)
                assert 'Kendali Anda' in js("document.querySelector('figcaption').innerText")
                if direct:
                    assert js("!!document.querySelector('[data-direct=expand]')"), 'missing tap on the preview'
                    assert js("""(()=>{
                        const btn=document.querySelector('[data-direct=expand]');
                        const area=document.querySelector('canvas').getBoundingClientRect();
                        const b=btn.getBoundingClientRect();
                        return b.width>=44 && b.height>=44 && b.left>=area.left && b.right<=area.right &&
                           b.top>=area.top && b.bottom<=area.bottom && btn.innerText.includes('Detail') &&
                           !document.querySelector('[data-direct=down]') &&
                           document.querySelectorAll('[data-direct]').length===1;
                    })()""")
                audit('selected')
                ctl = panel.controller
                # Even another signed launch on the same account cannot take a live lease.
                try:
                    channels._app.launches.claim(auth.launch())
                except ValueError:
                    pass
                else:
                    raise AssertionError('second controller admitted')
                assert ctl is panel.controller
                if gestures:
                    from telegram_gestures import panel_gestures

                    if direct:
                        check_direct_layout(js, selected)
                    touch = panel_gestures(wire.call, sid, js, selected, ctl, direct=direct)
                    if direct:
                        check_preview_age(js, selected, ctl, touch)
                    assert task.phase == 'paused' and panel.selected == slot and panel.view()['takeover']
                if stop_pending:
                    before_step = stop_pending == 'before'
                    check_pending_stop(
                        js, selected, ctl, choose, task, before=before_step,
                        offline=offline if stop_pending == 'reconnect' else None,
                    )
                    assert not channels._app.launches.pending
                    assert first.close() and lab.pages() == private | other.owned_pages
                    assert peer.perform('inspect')['success']
                    print(json.dumps(dict(requests=2, changes=1 if before_step else 2,
                                          step_replies=2, stops=1, replays=0, peer_active=True)))
                    return
                if reconnect:
                    js("window.oldExpand=document.querySelector('[data-kind=expand]');void 0")
                    signal(js, False)
                    assert js("""!document.hidden && document.querySelector('canvas').hidden &&
                        !document.querySelector('canvas').width && !document.querySelector('dl').textContent &&
                        !document.querySelector('[data-action]')"""), 'inactive host kept task controls'
                    js('window.oldExpand.click();delete window.oldExpand')
                    time.sleep(0.25)
                    last = ctl.seen
                    time.sleep(1.5)
                    assert ctl.seen == last and task.phase == 'paused' and panel.selected == slot
                    signal(js, True)
                    wait(lambda: js("!!document.querySelector('[data-kind=expand]')"))
                    assert ctl is panel.controller and panel.selected == slot and task.phase == 'paused'
                    assert js("document.querySelector('figcaption').innerText").endswith(sibling)
                    # Real expansion, but the HTTPS socket closes before its result
                    # reaches the owner. Do not send that command a second time.
                    calls = []
                    send_reply = MiniHandler._reply
                    receive = ctl.receive

                    def record(who, action, value=None):
                        calls.append(action)
                        return receive(who, action, value)

                    def interrupt(handler, status, body='', nonce=None):
                        if body == 'view_changed':
                            handler.close_connection = True
                            return
                        return send_reply(handler, status, body, nonce)

                    with (
                        patch.object(MiniHandler, '_reply', interrupt),
                        patch.object(ctl, 'receive', side_effect=record),
                    ):
                        choose('[data-kind=expand]')
                        wait(lambda: selected('report.open&&openings===1'))
                        wait(lambda: js("!!document.querySelector('[data-kind=collapse]')"))
                        assert calls.count('read_step') == 1
                        assert calls[calls.index('read_step') + 1 :][:2] == ['resync', 'preview'], calls
                        assert panel.controller is ctl and panel.view()['takeover']
                        assert task.phase == 'paused' and selected('openings===1')
                        audit('recovered')
                else:
                    choose('[data-kind=expand]')
                wait(
                    lambda: (
                        selected('report.open&&openings===1')
                        and js("!!document.querySelector('[data-kind=collapse]')")
                    )
                )
                assert js("document.querySelectorAll('[data-kind=collapse]').length===1")
                if direct:
                    assert js("document.querySelectorAll('[data-direct=collapse]').length===1")
                assert task.phase == 'paused' and task.engine.target == agent
                assert current('scrollY===0&&!report.open&&!presses')
                assert panel.view()['change_slot'] == slot
                assert js("document.body.innerText.includes('Tampilan Tab " + str(slot) + "')")
                audit('opened')
                update(b'p')
                wait(
                    lambda: js(
                        "!document.querySelector('canvas').width && !document.querySelector('[data-action=read_step]')"
                    )
                )
                assert selected('scrollY===0 && openings===1') and task.phase == 'paused'
                wait(
                    lambda: js(
                        "document.body.innerText.includes('Periksa dialog di Chrome pada perangkat asal')"
                    )
                )
                audit('native')
                update(b'd')
                wait(lambda: js("document.body.innerText.includes('Jendela Chrome belum dapat dipastikan')"))
                assert not js(
                    "document.querySelector('canvas').width || document.querySelector('[data-action=read_step]')!==null"
                )
                assert selected('scrollY===0 && !presses') and task.phase == 'paused'
                update(b'c')
                choose('[data-kind=down]')
                wait(lambda: selected('scrollY>0') and js("!!document.querySelector('[data-kind=up]')"))
                assert selected('!presses && openings===1')
                assert task.router.catalog.list(sibling) == []
                assert peer.perform('inspect')['success']
                try:
                    task.perform(
                        'act', intent=dict(origin=site, action='next', label='Berikutnya', expect='Hasil')
                    )
                except EngineError as exc:
                    assert str(exc) == 'task_paused'
                else:
                    raise AssertionError('concurrent action admitted')

                def pending_step():
                    return {'revision': panel.seq, 'serial': ctl.offer.serial, 'index': 0}

                pending = pending_step()
                if reconnect:
                    offline(True)
                    wait(lambda: js("document.body.innerText.includes('Koneksi terputus')"))
                    assert js(
                        "!document.querySelector('canvas').width && !document.querySelector('section button')"
                    )
                    assert not js("document.body.innerText.includes('Tab kendali')")
                    assert task.phase == 'paused'
                    offline(False)
                    wait(lambda: js("!!document.querySelector('[data-kind=up]')"))
                    assert panel.controller is ctl and panel.selected == slot and panel.view()['takeover']
                    assert task.phase == 'paused' and task.engine.target == agent
                    assert ctl.receive('42', 'read_step', pending) == 'stale'
                    assert selected('scrollY>0 && report.open && openings===1 && !presses')
                    assert len(notices) == 1
                    pending = pending_step()
                offline(True)
                wait(
                    lambda: js(
                        "!document.querySelector('canvas').width && !document.querySelector('[data-action=read_step]')"
                    )
                )
                wait(lambda: js("document.body.innerText.includes('Koneksi terputus')"))
                audit('offline')
                assert task.phase == 'paused'
                time.sleep(15.1)
                if reconnect:
                    assert js("document.body.innerText.includes('Buka kembali tautan status')")
                    assert ctl.receive('42', 'resync') == 'inactive'
                assert ctl.receive('42', 'read_step', pending) == 'stale' and selected('scrollY>0')
                assert ctl.receive('42', 'resume', dict(revision=panel.seq)) == 'inactive'
                offline(False)
                connect()
                wait(
                    lambda: (
                        panel.controller is not ctl
                        and js("!!document.querySelector('[data-action=takeover]')")
                    )
                )
                assert not panel.view()['takeover'] and not js(
                    "document.querySelector('[data-action=read_step]')!==null"
                )
                assert task.phase == 'paused' and ctl.receive('42', 'read_step', pending) == 'stale'
                act('takeover')
                choose('[data-kind=up]')
                wait(
                    lambda: selected('scrollY===0') and js("!!document.querySelector('[data-kind=collapse]')")
                )
                if direct:
                    # The resumed controller still owes proof of the account on
                    # the tab it scrolled, even though the agent is on another tab.
                    assert selected("document.querySelector('p').textContent='Different';true")
                    wait(lambda: js(
                        "!document.querySelector('canvas').width && "
                        "!document.querySelector('[data-action=read_step]') && "
                        "document.body.innerText.includes('Tampilan dilindungi')"
                    ))
                    act('resume')
                    wait(lambda: js("document.body.innerText.includes('Masih dijeda')"))
                    assert task.phase == 'paused' and panel.view()['takeover']
                    assert task.engine.target == agent and peer.perform('inspect')['success']
                    audit('account-changed')
                    assert selected("document.querySelector('p').textContent=" + json.dumps(Page.marker) + ";true")
                    wait(lambda: js("!!document.querySelector('[data-kind=collapse]')"))
                    assert task.phase == 'paused' and selected('report.open && openings===1 && !presses')
                act('resume')
                wait(lambda: task.phase == 'active' and js("!!document.querySelector('[data-action=pause]')"))
                inspected = task.perform('inspect')
                assert not panel.view()['takeover'] and inspected['target'] == agent
                if direct:
                    wait(lambda: js("!!document.querySelector('canvas')?.width"))
                    assert js("!document.querySelector('[data-direct], [data-action=read_step]')")
                assert inspected['handback'] == {'other_tabs': 'view_requested'}
                assert selected('report.open && !presses && openings===1')
                assert current('scrollY===0&&!report.open&&!presses')
                if links:
                    # The site presents a real, same-origin anchor on the selected tab.
                    # The private panel must operate through its own one-use control.
                    assert selected("""(()=>{
                        const a=document.createElement('a');
                        a.href='/manual-help';
                        a.style='display:inline-block;padding:12px';
                        a.textContent='Help';
                        document.querySelector('main').prepend(a);
                        a.addEventListener('click',()=>{sessionStorage.visits=1+Number(sessionStorage.visits||0)});
                        return true;
                    })()""")
                    act('pause')
                    act('takeover')
                    wait(
                        lambda: js("document.querySelector('[data-kind=follow]')?.innerText.includes('Help')")
                    )
                    assert js("!document.body.innerText.includes('/manual-help')")
                    if direct:
                        assert js("document.querySelector('[data-direct=follow]')?.innerText.includes('Help')")
                    audit('offered')
                    choose('[data-kind=follow]')
                    wait(
                        lambda: selected(
                            "location.pathname==='/manual-help' && document.readyState==='complete'"
                        )
                    )
                    wait(
                        lambda: js(
                            "document.body.innerText.includes('Halaman baru di Tab " + str(slot) + "')"
                        )
                    )
                    assert selected("sessionStorage.visits==='1' && !presses")
                    assert task.phase == 'paused' and task.engine.target == agent
                    assert current('!presses && scrollY===0')
                    assert task.router.catalog.list(sibling) == []
                    audit('followed')
                    if reconnect:
                        # Fragment-only navigation without a signed identity: the
                        # old view must vanish without handing back the task.
                        old = panel.controller
                        assert js("""(()=>{
                            window.previousResume=document.querySelector('[data-action=resume]');
                            if(!previousResume)return false;
                            location.assign('/#'); previousResume.click(); return location.href.endsWith('#');
                        })()""")
                        wait(lambda: old.released)
                        assert js("""!previousResume.isConnected && !document.querySelector('canvas') &&
                            !document.querySelector('[data-action]') && !location.hash""")
                        assert task.phase == 'paused' and not panel.view()['takeover']
                        assert old.receive('42', 'resume', {'revision': panel.seq}) == 'inactive'
                        wait(lambda: int(time.time()) > old.issued)
                        connect()
                        wait(lambda: panel.controller is not old and js(
                            "!!document.querySelector('[data-action=resume]')"
                        ))
                        assert task.phase == 'paused' and not panel.view()['takeover']
                        assert selected("sessionStorage.visits==='1' && !presses")
                    act('resume')
                    wait(
                        lambda: (
                            task.phase == 'active' and js("!!document.querySelector('[data-action=pause]')")
                        )
                    )
                    inspected = task.perform('inspect')
                    assert inspected['target'] == agent and task._handoff is None
                    assert inspected['handback'] == {'other_tabs': 'navigation_verified'}
                    assert 'handback' not in task.perform('inspect')
                    assert selected("sessionStorage.visits==='1' && location.pathname==='/manual-help'")
                act('stop')
                wait(
                    lambda: (
                        task.phase == 'stopped' and js("document.body.innerText.includes('Tugas dihentikan')")
                    )
                )
                assert not channels._app.launches.pending
                if touch:
                    assert js('presses.blocked===2 && presses.start===presses.end && presses.click===presses.end')
                assert first.close() and lab.pages() == private | other.owned_pages
                assert peer.perform('inspect')['success']
                print(
                    json.dumps(
                        dict(
                            tabs=5,
                            ax_popover_hidden=True,
                            device_notices=2,
                            changes=3 + int(links),
                            disclosures=1,
                            owner_denials=1,
                            stale_denials=3 + int(reconnect),
                            network_loss='paused',
                            transient_recovery=reconnect,
                            empty_relaunch_held=links and reconnect,
                            telegram_visibility=reconnect,
                            trusted_touch=js('presses') if touch else None,
                            lost_step_reply=reconnect,
                            manual_reclaim=True,
                            peer_active=True,
                            learning=0,
                            clicks_on_site=int(links),
                            account_change_held=direct,
                            direct_steps=2 if direct else 0,
                            collision_and_resize=direct,
                            verified_targets=True,
                            cleanup=True,
                            screens=len(screens),
                        )
                    )
                )
            finally:
                task.stop()
                peer.stop()
                channels.close()
                auth.doCleanups()


if __name__ == '__main__':
    run(
        Path(sys.argv[1]).resolve(),
        '--links' in sys.argv[2:],
        '--reconnect' in sys.argv[2:],
        '--gestures' in sys.argv[2:],
        '--direct' in sys.argv[2:],
        next((name for flag, name in (
            ('--stop-before-step', 'before'), ('--stop-pending', 'reply'), ('--stop-reconnect', 'reconnect'),
        ) if flag in sys.argv[2:]), None),
    )
