"""A pause binding is not a preview, a page read or a grant to another frame."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.preview import _frame_binding, _observe

ORIGIN = 'https://site.example'
PAGE = dict(id='top', loaderId='page-id', url=ORIGIN + '/', securityOrigin=ORIGIN)
CHILD = dict(PAGE, parentId='top', id='part', loaderId='child-id', url=ORIGIN + '/view?test-only')


def tree(**changes):
    return dict(frame=PAGE, childFrames=[dict(frame=dict(CHILD, **changes))])


class FrameBindingTests(unittest.TestCase):
    def test_selected_tab_window_needs_its_own_interlock_even_when_agent_is_clear(self):
        engine = Mock(target='top')
        with patch('original_engine.preview.NativeSurface') as probe:
            probe.return_value.check.side_effect = [None, 'native_dialog_pending']
            self.assertIsNone(_observe(engine, 'other', ORIGIN))
            self.assertEqual([c.args[0] for c in probe.return_value.check.call_args_list], ['top', 'other'])
        engine.relay.wire.call.assert_not_called()

    def test_no_frames_for_viewer_or_control(self):
        with self.assertRaises(ValueError):
            _frame_binding(tree(), ORIGIN)
        for reading in (None, Mock()):
            engine = Mock(target='top')
            engine.relay.wire.call.side_effect = [dict(sessionId='local'), dict(frameTree=tree()), {}]
            with patch('original_engine.preview.NativeSurface') as probe:
                probe.return_value.check.return_value = None
                with self.assertRaises(ValueError):
                    _observe(engine, 'top', ORIGIN, reading=reading, allow_frames=True)
            self.assertEqual(
                [a.args[0] for a in engine.relay.wire.call.call_args_list],
                ['Target.attachToTarget', 'Page.getFrameTree', 'Target.detachFromTarget'],
            )

    def test_only_distinct_complete_children_of_the_selected_document(self):
        duplicate = tree()
        duplicate['childFrames'].append(dict(frame=CHILD))
        nested = tree()
        nested['childFrames'][0]['childFrames'] = [dict(frame=CHILD)]
        for invalid in (
            duplicate,
            nested,
            tree(id='top'),
            tree(parentId='other'),
            tree(unreachableUrl=ORIGIN),
            tree(loaderId=''),
            tree(securityOrigin='null'),
            tree(url='https://other.example/'),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                _frame_binding(invalid, ORIGIN, allow_frames=True)

    def test_checkpoint_compares_both_cdp_samples_and_keeps_only_a_nonce_bound_digest(self):
        def observe(nonce='first', **changes):
            engine = Mock(target='top')
            engine.relay.wire.call.side_effect = [
                dict(sessionId='local'),
                dict(frameTree=tree()),
                dict(executionContextId=7),
                dict(result=dict(value='1' * 64)),
                dict(frameTree=tree(**changes)),
                {},
            ]
            with patch('original_engine.preview.NativeSurface') as probe:
                probe.return_value.check.return_value = None
                return _observe(engine, 'top', ORIGIN, pause=[nonce, True], allow_frames=True)

        evidence = observe()
        self.assertEqual(evidence[0], 'framed')
        self.assertNotIn('test-only', str(evidence))
        self.assertEqual(evidence, observe())
        self.assertNotEqual(evidence, observe('second'))
        for mutation in (
            dict(urlFragment='#other'),
            dict(url=ORIGIN + '/other'),
            dict(loaderId='new'),
            dict(id='replaced'),
        ):
            self.assertIsNone(observe(**mutation))
