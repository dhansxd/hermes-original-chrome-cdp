"""Exercise temporary focus through native browser_exec on owned blank tabs."""
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys


SETUP = """
import sys, time
from pathlib import Path
sys.path.insert(0, SOURCE)
from relay import temporary_focus

def state(sid=None):
    return cdp('Runtime.evaluate', session_id=sid, returnByValue=True,
               expression='[document.visibilityState, document.hasFocus()]')['result']['value']

hidden = ['hidden', False]
focused = ['visible', True]
"""

BLANK = """
a = new_tab()
b = new_tab()
new_tab()
sb = switch_tab(b)
sa = switch_tab(a)
assert state(sa) == state(sb) == hidden
"""


class LiveFocus(unittest.TestCase):
    def setUp(self):
        self.addCleanup(verify_cleanup, window_keys(), 12)
        home = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'home'
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        self.enterContext(test_host(home, source))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(home)))
        self.home = home
        self.setup = SETUP.replace('SOURCE', repr(str(source)))
        self.task = self.new_task()

    def new_task(self):
        task = Task(self.home)
        self.addCleanup(task.end)
        if profile := os.environ.get('ORIGINAL_CHROME_TEST_PROFILE'):
            task.select(profile)
        return task

    def test_switch_and_interrupt_restore_only_original_tab(self):
        self.task.run(self.setup + BLANK + """
cdp('Emulation.setFocusEmulationEnabled', session_id=sb, enabled=True)
try:
    try:
        with temporary_focus(current_tab):
            assert state(sa) == focused
            switch_tab(b)
            raise KeyboardInterrupt
    except KeyboardInterrupt:
        pass
    assert current_tab()['targetId'] == b
    assert state(sa) == hidden, state(sa)
    assert state(sb) == focused, state(sb)
finally:
    cdp('Emulation.setFocusEmulationEnabled', session_id=sb, enabled=False)
""")

    def test_nested_use_does_not_clear_existing_focus(self):
        self.task.run(self.setup + BLANK + """
with temporary_focus(current_tab):
    assert state(sa) == focused
    with temporary_focus(current_tab):
        assert state(sa) == focused
    assert state(sa) == focused
    switch_tab(a)
assert state(sa) == state() == hidden
""")

    def test_closed_target_does_not_redirect_cleanup(self):
        self.task.run(self.setup + BLANK + """
cdp('Emulation.setFocusEmulationEnabled', session_id=sb, enabled=True)
try:
    with temporary_focus(current_tab):
        assert state(sa) == focused
        switch_tab(b)
        close_tab(a)
    assert current_tab()['targetId'] == b
    assert state(sb) == focused
finally:
    cdp('Emulation.setFocusEmulationEnabled', session_id=sb, enabled=False)
""")

    def test_single_click_can_be_checked_without_repeating_it(self):
        self.task.run(self.setup + BLANK + """
js('window.clicks = 0; document.addEventListener("click", () => window.clicks++)')
click_at_xy(120, 120)
before = state(sa)
assert before[0] == 'hidden'
with temporary_focus(current_tab):
    assert state(sa) == focused
    assert js('window.clicks') == 1
assert state(sa) == before, (before, state(sa))
assert js('window.clicks') == 1
""")

    def expire(self):
        self.task.run(self.setup + BLANK)
        marker = self.home / 'focused'
        result = self.task.call('browser_exec', timeout_s=5, expect_success=False,
                                code=self.setup + f"""
assert state() == hidden
with temporary_focus(current_tab):
    assert state() == focused
    Path({str(marker)!r}).write_text(current_tab()['targetId'])
    time.sleep(12)
""")
        self.assertIn('timed out', str(result).lower())
        self.assertTrue(marker.is_file(), 'Timeout must occur after focus was enabled')
        return self.setup + f"""
assert current_tab()['targetId'] == {marker.read_text()!r}
print(state() == hidden)
"""

    def test_timeout_releases_focus_without_affecting_peer(self):
        peer = self.new_task()
        peer.run(self.setup + BLANK + """
cdp('Emulation.setFocusEmulationEnabled', enabled=True)
assert state() == focused
""")
        try:
            check = self.expire()
            self.assertEqual(self.task.run(check).strip(), 'True')
            peer.run(self.setup + 'assert state() == focused')
        finally:
            peer.run("cdp('Emulation.setFocusEmulationEnabled', enabled=False)")

    def test_timeout_does_not_leak_into_kept_window_next_turn(self):
        self.task.run('current_tab()')
        kept = self.task.call('chrome_profiles', action='keep_window')['session']
        try:
            check = self.expire()
            self.task.end()
            self.task.turn_id = uuid.uuid4().hex
            result = self.task.call('browser_exec', session=kept, code=check)
            self.assertEqual(result['session'], kept)
            self.assertEqual(result['output'].strip(), 'True')
        finally:
            self.task.call('chrome_profiles', action='close_window', session=kept)
