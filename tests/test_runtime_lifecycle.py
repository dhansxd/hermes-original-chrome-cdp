import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine import distribution
from original_engine.harness import EngineError
from original_engine.task import Identity, Task
from standalone import open_task


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.runtime = distribution.Distribution(self.home / 'engine')
        self.identity = Identity(self.home, 'chat', 'a', 'local', 'Default')
        self.now = 0

    def task(self, name='a'):
        task = Task(Identity(self.home,'chat',name,'local','Default'), sys.executable, Mock(),
                    clock=lambda: self.now)
        task.engine.target = 'tab'
        task.engine._check = Mock()
        return task

    def test_missing_and_unsafe_paths_do_not_fall_back(self):
        self.assertEqual(self.runtime.status(), 'engine_not_installed')
        self.assertFalse(self.runtime.root.exists())
        self.runtime.root.symlink_to(self.home)
        self.assertEqual(self.runtime.status(), 'unsafe_runtime_directory')
        with self.assertRaises(EngineError):
            distribution.Distribution(Path('relative'))

    def test_invalid_pointers_never_executed(self):
        self.runtime.root.mkdir(mode=0o700)
        path = self.runtime.root / 'active.json'
        for value in ('invalid', '[]', json.dumps({'format':1, 'current':{'slot':'..','lock':distribution.PIN}})):
            path.write_text(value)
            self.assertEqual(self.runtime.status(), 'invalid_runtime_pointer')

    def test_device_must_be_explicit_before_opening_anything(self):
        factory = Mock()
        with self.assertRaisesRegex(EngineError, 'device_changed'):
            with open_task(self.identity, self.runtime.root, self.home, selected_device=lambda: 'remote',
                           session_factory=factory):
                self.fail()
        factory.assert_not_called()

    def test_terminal_stop_wins_over_resume_and_timeout(self):
        task = self.task()
        self.assertTrue(task.hold('waiting',ttl=15))
        self.assertFalse(task.resume('other','waiting'))
        self.assertFalse(task.resume('chat','manual'))
        self.now = 16
        self.assertFalse(task.resume('chat','waiting'))
        self.assertEqual(task.phase,'expired')
        task.stop()
        self.assertFalse(task.resume('chat','waiting'))
        self.assertEqual(task.phase,'stopped')

    def test_stop_during_recheck_cannot_resurrect(self):
        task = self.task()
        self.assertTrue(task.hold('parked'))
        task.engine._check.side_effect = lambda target: task.stop()
        self.assertFalse(task.resume('chat','parked'))
        self.assertEqual(task.phase,'stopped')

    def test_focus_before_first_workspace_write_and_link_refusal(self):
        path = self.home / 'host' / 'plugin-data' / 'fresh'
        task = Task(Identity(path,'chat','first','local','Default'),sys.executable,Mock())
        self.assertFalse(path.exists())
        with task.native_focus():
            self.assertEqual(path.stat().st_mode & 0o777, 0o700)
            self.assertEqual((path / '.chrome-focus').stat().st_mode & 0o777, 0o600)
        (path / '.chrome-focus').unlink()
        (path / '.chrome-focus').symlink_to(self.home / 'other')
        with self.assertRaisesRegex(EngineError,'focus_unavailable'), task.native_focus():
            self.fail()
        self.assertFalse((self.home / 'other').exists())
        alias = self.home / 'redirect'
        alias.symlink_to(path, target_is_directory=True)
        denied = Task(Identity(alias,'chat','second','local','Default'),sys.executable,Mock())
        with self.assertRaisesRegex(EngineError,'workspace_unavailable'), denied.native_focus():
            self.fail()

    def test_passive_prompt_can_checkpoint_only_the_current_tab_during_focus(self):
        task = self.task()
        for target in (None, 'other', 'tab'):
            with self.subTest(target=target), task.native_focus(observe_target=target):
                self.assertEqual(task._inspection_target, 'tab' if target == 'tab' else None)
                with self.assertRaisesRegex(EngineError, 'writer_busy'), task.writer():
                    self.fail()
            self.assertIsNone(task._inspection_target)
        with self.assertRaisesRegex(ValueError, 'cancel'), task.native_focus(observe_target='tab'):
            raise ValueError('cancel')
        self.assertIsNone(task._inspection_target)
        self.assertFalse(task.lock.locked())

    def test_passive_prompt_cannot_acknowledge_handback_or_uncertain_effects(self):
        task = self.task()
        task._handback = {'agent_tab': 'view_requested'}
        with self.assertRaisesRegex(EngineError, 'inspect_after_takeover'), task.native_focus(observe_target='tab'):
            self.fail()
        self.assertTrue(task._handback)
        task._handback = None
        task._phase = 'unconfirmed'
        with self.assertRaisesRegex(EngineError, 'task_unconfirmed'), task.native_focus(observe_target='tab'):
            self.fail()
        self.assertIsNone(task._inspection_target)

    def test_focus_conflict_does_not_steal_other_writer(self):
        a, b = self.task(), self.task('b')
        with a.native_focus():
            with self.assertRaisesRegex(EngineError,'focus_busy'), b.native_focus():
                self.fail()
            with self.assertRaisesRegex(EngineError,'writer_busy'), a.writer():
                self.fail()
        with b.native_focus():
            self.assertTrue(b.lock.locked())

    def test_failed_action_does_not_admit_another_write(self):
        task = self.task()
        with self.assertRaisesRegex(EngineError,'outcome_unknown'), task.writer():
            raise EngineError('outcome_unknown')
        with self.assertRaisesRegex(EngineError,'task_unconfirmed'), task.writer():
            self.fail()
        with task.writer(read=True):
            self.assertEqual(task.phase,'unconfirmed')
