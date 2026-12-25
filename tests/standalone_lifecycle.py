"""Standalone, no Hermes package, environment or session discovery."""
import importlib.util
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from isolated_chrome import browser, server, TestSession
from original_engine.task import Identity
from original_engine.harness import EngineError
from standalone import open_task


def run(runtime):
    assert not any(k.startswith('HERMES') for k in os.environ)
    assert importlib.util.find_spec('hermes_agent') is None
    with tempfile.TemporaryDirectory() as folder, browser(initialized=True) as lab, server() as url:
        workspace = Path(folder).resolve()
        original = lab.pages()
        device = 'local'
        who = Identity(workspace, 'chat-a', 'task-a', device, 'Default')

        def factory(data, profile, *, profile_identity, desktop, check_device):
            assert data == lab.data and profile == 'Default' and desktop is None
            relay = TestSession(lab)
            relay.profile_identity = profile_identity
            relay.check_device = check_device
            return relay

        with open_task(who, runtime, lab.data, selected_device=lambda: device, session_factory=factory) as task:
            home = task.perform('new_tab', url=url)
            assert task.engine.relay.owned_pages=={home['target']} and lab.pages()==original|{home['target']}
            assert home['state']['elements'] == 1
            wire = lab.control
            sid = wire.call('Target.attachToTarget', dict(targetId=home['target'], flatten=True))['sessionId']
            popup = 'about:blank#popup'
            wire.call('Runtime.evaluate', dict(expression='void window.open("about:blank#popup","_blank","width=300,height=200")',
                                               userGesture=True),sid)
            deadline = time.monotonic()+4
            while time.monotonic() < deadline:
                children = [t for t in task.engine.relay._inventory() if t['url']==popup]
                if children:
                    break
                time.sleep(.05)
            assert len(children) == 1 and children[0]['openerId'] == home['target']
            wire.call('Target.closeTarget',dict(targetId=children[0]['targetId']))
            assert task.perform('inspect') == home
            # A user-style tab has no task opener even if it shares a window.
            manual = wire.call('Target.createTarget',dict(url='about:blank#unowned',background=True))['targetId']
            assert manual not in {t['targetId'] for t in task.engine.relay._inventory()}
            assert task.hold('waiting', ttl=5)
            assert not task.resume('chat-b','waiting') and task.phase == 'waiting'
            assert task.resume('chat-a','waiting')
            device = 'unreachable'
            try:
                task.perform('inspect')
            except EngineError as e:
                assert str(e) == 'device_changed'
            else:
                raise AssertionError('device changed silently')
            assert task.engine.target == home['target']
        assert task.phase == 'stopped' and task.engine.proc.poll() is not None
        assert lab.pages() == original | {manual}
        assert not any(name.split('.')[0] in ('hermes_agent','hermes_cli','gateway','agent') for name in sys.modules)
        print(json.dumps(dict(no_host=True, popup=True, wrong_owner_denied=True, manual_preserved=True,
                              device_mismatch_held=True, cleanup=True)))


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
