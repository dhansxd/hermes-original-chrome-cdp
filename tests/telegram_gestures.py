"""V29/V35/V46. Touch input to real Chrome with mobile emulation and a synthetic signer.

No OS input or actual password store: the receiver can only count choices. A
tap started on one request must not accept another, even at the same pixel.
"""

import json
import threading
import time
from dataclasses import replace
from unittest.mock import patch
from urllib.parse import urlencode

from private_window import wait
from telegram_visibility import CLEARED, SHOWN, mini_lab, signal

from original_engine.private import Request
from original_engine.telegram_private import MiniHandler

STORED = '[value=stored]'


class Touch:
    def __init__(self, wire, sid, js):
        self.wire, self.sid, self.js = wire, sid, js
        wire(
            'Emulation.setDeviceMetricsOverride',
            {'width': 390, 'height': 844, 'deviceScaleFactor': 1, 'mobile': True},
            sid,
        )
        wire('Emulation.setTouchEmulationEnabled', {'enabled': True, 'maxTouchPoints': 2}, sid)
        assert js("""(()=>{
          window.presses={start:0,end:0,click:0,blocked:0};
          for(const [type,key] of [['pointerdown','start'],['pointerup','end'],['click','click']]){
             window.addEventListener(type,e=>{
               if(!e.isTrusted)return;
               if(key==='click')setTimeout(()=>{presses.click++;if(e.defaultPrevented)presses.blocked++},0);
               else presses[key]++;
             },true);
          }
          return true;
        })()""")

    def center(self, selector):
        spot = self.js(
            """(()=>{
          const b=document.querySelector("""
            + json.dumps(selector)
            + """);
          if(!b || b.disabled)return;
          b.scrollIntoView({block:'center',behavior:'instant'});
          const rect=b.getBoundingClientRect(), x=rect.left+rect.width/2,y=rect.top+rect.height/2;
          if(document.elementFromPoint(x,y)?.closest('button')!==b)return;
          return {x,y};
        })()"""
        )
        assert spot
        return spot

    def start(self, selector):
        self.position = spot = self.center(selector)
        before = self.js('presses.start')
        self.wire('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [spot]}, self.sid)
        wait(lambda: self.js('presses.start') == before + 1)

    def same_position(self, selector):
        assert self.js(
            'document.elementFromPoint('
            + str(self.position['x'])
            + ','
            + str(self.position['y'])
            + ")?.closest('button')?.matches("
            + json.dumps(selector)
            + ')'
        )

    def end(self):
        before = self.js('presses.end')
        clicks = self.js('presses.click')
        self.wire('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []}, self.sid)
        wait(lambda: self.js('presses.end') == before + 1)
        wait(lambda: self.js('presses.click') == clicks + 1)

    def tap(self, selector):
        self.start(selector)
        self.end()

    def mouse(self, selector):
        point = self.center(selector)
        for kind in ['mousePressed', 'mouseReleased']:
            self.wire(
                'Input.dispatchMouseEvent', dict(type=kind, button='left', clickCount=1, **point), self.sid
            )

    def space(self, selector):
        assert self.js(
            'document.querySelector('
            + json.dumps(selector)
            + ').focus(); document.activeElement.matches('
            + json.dumps(selector)
            + ')'
        )
        for kind in ['rawKeyDown', 'keyUp']:
            self.wire(
                'Input.dispatchKeyEvent',
                {'type': kind, 'code': 'Space', 'key': ' ', 'windowsVirtualKeyCode': 32},
                self.sid,
            )


def panel_gestures(wire, sid, js, selected, control, *, direct=False):
    touch = Touch(wire, sid, js)
    button = '[data-direct=expand]' if direct else '[data-kind=expand]'
    visible = f"document.querySelector('{button}')?.innerText"
    wait(lambda: (js(visible) or '').endswith('Detail'))
    calls = []
    gate, release = threading.Event(), threading.Event()
    receive = control.receive

    def hold(owner, action, value=None):
        if action == 'status' and not gate.is_set():
            gate.set()
            assert release.wait(3)
        if action not in ('status', 'preview'):
            calls.append(action)
        return receive(owner, action, value)

    with patch.object(control, 'receive', side_effect=hold):
        # Send a real tap while the next status poll is on the wire. The
        # changed page places a different offer at the very same location.
        try:
            assert gate.wait(3)
            touch.start(button)
            assert selected("report.querySelector('summary').textContent='Laporan';true")
        finally:
            release.set()
        wait(lambda: (js(visible) or '').endswith('Laporan'))
        touch.same_position(button)
        touch.end()
        assert not calls and selected('!report.open && !openings'), (
            'tap retargeted to another Take Over action'
        )
        assert selected("report.querySelector('summary').textContent='Detail';true")
        wait(lambda: (js(visible) or '').endswith('Detail'))
        touch.start('[data-action=resume]')
        signal(js, False)
        assert js("!document.querySelector('[data-action]')")
        signal(js, True)
        wait(lambda: (js(visible) or '').endswith('Detail'))
        # Hiding the panel can reset the viewport scroll offset. Align the
        # restored control under the still-held finger before releasing.
        touch.center('[data-action=resume]')
        touch.same_position('[data-action=resume]')
        touch.end()
        assert not calls and selected('!report.open && !openings'), 'old tap released the agent'
        assert js('presses.click===2 && presses.blocked===2')

    # Hold the preview on return. The controls already exist and can be
    # pressed while the layout for this same revision is still in flight.
    signal(js, False)
    gate.clear()
    release.clear()

    def hold_preview(owner, action, value=None):
        if action == 'preview' and not gate.is_set():
            gate.set()
            assert release.wait(3)
        return receive(owner, action, value)

    measure = """[...document.querySelectorAll('section button')].map(b=>{
        const r=b.getBoundingClientRect();
        return [b.dataset.action,Math.round(r.top),Math.round(r.left),r.width,r.height];
    })"""
    with patch.object(control, 'receive', side_effect=hold_preview):
        try:
            signal(js, True)
            assert gate.wait(3)
            wait(lambda: js("!!document.querySelector('[data-action=resume]')"))
            before = js(measure)
            assert len(before) == 7 and not js("document.querySelector('canvas').width")
        finally:
            release.set()
        wait(lambda: (js(visible) or '').endswith('Detail'))
        after = js(measure)
        assert before == after, ('preview moved controls', before[-2][1], after[-2][1])
    return touch


def run():
    with mini_lab() as (app, identity, lab):
        wire = lab.control.call
        tab = wire('Target.createTarget', {'url': 'about:blank', 'newWindow': True})['targetId']
        sid = wire('Target.attachToTarget', {'targetId': tab, 'flatten': True})['sessionId']

        def js(source):
            res = wire('Runtime.evaluate', {'expression': source, 'returnByValue': True}, sid)
            return res.get('result', {}).get('value')

        sent, starts = [], []

        def launch(label, *, hold=False):
            d = replace(
                identity.d, task=label, target=label, document=label, origin=f'https://{label}.example'
            )

            def choose(dest, action):
                sent.append((dest.task, action))
                return True

            req = Request(d, lambda: d, lambda *_: False, choose=choose, ttl=60)
            identity.start = app.launches.add(req)
            starts.append(identity.start)
            identity.now = int(time.time())
            link = app.origin + '/#' + urlencode({'tgWebAppData': identity.launch()})
            wire('Page.navigate', {'url': link}, sid)
            if not hold:
                wait(
                    lambda: js(
                        SHOWN
                        + ' && document.querySelector("dl").innerText.includes('
                        + json.dumps(d.origin)
                        + ')'
                    )
                )
            return req

        try:
            first = launch('first')
            touch = Touch(wire, sid, js)
            touch.start(STORED)
            second = launch('other')
            wait(lambda: first.status == 'cancelled')
            touch.same_position(STORED)
            touch.end()
            assert second.status == 'waiting' and not sent, 'tap retargeted to another private request'
            touch.start(STORED)
            signal(js, False)
            assert js(CLEARED)
            signal(js, True)
            wait(lambda: js(SHOWN))
            touch.same_position(STORED)
            touch.end()
            assert second.status == 'waiting' and not sent, 'tap crossed a visibility hold'
            touch.start(STORED)
            touch.end()
            wait(second.done.is_set)
            assert sent == [('other', 'stored')] and second.status == 'used'
            for label, gesture in [('mouse', touch.mouse), ('keyboard', touch.space)]:
                req = launch(label)
                gesture(STORED)
                wait(req.done.is_set)
                assert req.status == 'used' and sent[-1] == (label, 'stored')

            # A late claim for a retired request may cancel its own grant, but
            # must not invalidate a new press on the already verified destination.
            gate, release = threading.Event(), threading.Event()
            reply = MiniHandler._reply

            def delay(handler, status, body='', nonce=None):
                if not gate.is_set() and status == 200 and not nonce and '"access"' in body:
                    gate.set()
                    assert release.wait(5)
                return reply(handler, status, body, nonce)

            with patch.object(MiniHandler, '_reply', delay):
                try:
                    previous = launch('late', hold=True)
                    assert gate.wait(3)
                    fresh = launch('fresh')
                    touch.start(STORED)
                finally:
                    release.set()
                wait(lambda: previous.status == 'cancelled')
                touch.end()
                wait(fresh.done.is_set)
                assert fresh.status == 'used'
            assert sent == [(name, 'stored') for name in ('other', 'mouse', 'keyboard', 'fresh')]
            assert js('presses.click===6 && presses.blocked===2')
            print(
                json.dumps({'trusted': js('presses'), 'stale_deliveries': 0, 'fresh_deliveries': len(sent)})
            )
        finally:
            wire('Target.closeTarget', {'targetId': tab})
            for start in starts:
                app.launches.drop(start)


if __name__ == '__main__':
    run()
