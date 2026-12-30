"""Only installed declarations may supply independent browser behavior."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from original_engine import job_worker
from original_engine.job_worker import BoundJob


class InstalledSteps(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(job_worker, '_visit'))
        self.page = self.enterContext(
            patch.object(
                job_worker.jobs,
                '_page_binding',
                return_value={'home': 'binding', 'account': 'demo', 'inputs': {}},
            )
        )
        self.js = Mock(return_value=4)
        self.ctx = BoundJob(
            ('test', 'key', '1'),
            {'js': self.js},
            {'binding_owner': 'binding', 'binding_digest': job_worker.jobs._digest(self.page.return_value)},
        )
        self.ctx.check = Mock(return_value={'url': 'https://example.test/'})

    def test_job_only_restores_its_minimized_window_when_reveal_stalls(self):
        cdp = Mock(return_value={'windowId': 7, 'bounds': {'windowState': 'minimized'}})
        self.ctx.helpers.update(cdp=cdp, current_tab=lambda: {'targetId': 'job'})
        self.js.side_effect = [True, False, True]
        self.assertTrue(self.ctx._after_reveal())
        cdp.assert_not_called()
        self.assertTrue(self.ctx._after_reveal())
        self.ctx.check.assert_called_once()
        self.assertEqual(cdp.call_count, 2)
        self.assertEqual(cdp.call_args_list[0].kwargs, {'targetId': 'job'})
        cdp.assert_called_with('Browser.setWindowBounds', windowId=7, bounds={'windowState': 'normal'})

    def test_stalled_background_tab_does_not_take_focus(self):
        cdp = Mock(return_value={'bounds': {'windowState': 'normal'}})
        self.ctx.helpers.update(cdp=cdp, current_tab=lambda: {'targetId': 'job'})
        self.js.return_value = False
        self.assertFalse(self.ctx._after_reveal())
        cdp.assert_called_once_with('Browser.getWindowForTarget', targetId='job')

    def test_same_profile_different_binding_stops_before_callback(self):
        self.page.return_value['account'] = 'another'
        with self.assertRaises(job_worker.jobs._Inactive):
            self.ctx.invoke(
                b"""def run(context, inputs):
                return context.browser("result = js('probe')")
            """,
                'run',
                {},
            )
        self.js.assert_not_called()

    def test_runtime_text_never_gets_browser_authority(self):
        with self.assertRaisesRegex(RuntimeError, 'unsupported_browser_step'):
            self.ctx.browser("result = js('probe')")
        self.page.assert_not_called()
        self.js.assert_not_called()

    def test_no_runtime_program_from_inputs_even_if_other_job_has_a_literal(self):
        source = b"""
def other(context, inputs):
    return context.browser("result = js('probe')")
def run(context, inputs):
    return context.browser(inputs["text"])
"""
        with self.assertRaisesRegex(RuntimeError, 'unsupported_browser_step'):
            self.ctx.invoke(source, 'run', dict(text="result = js('probe')"))
        self.page.assert_not_called()
        self.js.assert_not_called()
        self.assertEqual(self.ctx.invoke(source, 'other', {}), 4)
        self.js.assert_called_once_with('probe')

    def test_static_callback_and_local_closure(self):
        source = b"""
def run(context, inputs):
    return context.browser('''
def read():
    return js('name'), account, binding['home'], package
result=read()
''')
"""
        self.assertEqual(self.ctx.invoke(source, 'run', {}), (4, 'demo', 'binding', 'test'))
        self.js.assert_called_once_with('name')

    def test_installed_fragment_keeps_native_prelude_dependencies(self):
        source = b"""
def run(context, inputs):
    return context.browser('''
read = partial(js, os.path.basename(str(Path('public') / 'count')))
result = json.loads(json.dumps([read(), sys.version_info.major, callable(time.time)]))
''')
"""
        self.assertEqual(self.ctx.invoke(source, 'run', {}), [4, 3, True])
        self.js.assert_called_once_with('count')

    def test_explicit_callback_not_exposed_to_worker_request(self):
        source = b"""
def count(page):
    assert not {'request','reply','installed','_private'} & page.keys()
    return page['js']('count')
def run(context, inputs):
    return context.browser(count)
"""
        ctx = BoundJob(
            ('a', 'b', '1'),
            dict(js=self.js, request={}, reply={}, installed=True, _private='opaque'),
            self.ctx.request,
        )
        ctx.check = Mock(return_value={'url': 'https://example.test/'})
        self.assertEqual(ctx.invoke(source, 'run', {}), 4)
        self.js.assert_called_once_with('count')

    def test_legacy_typed_prefix_is_data_not_code(self):
        source = b"""
def run(context, inputs):
    ref = inputs['ref']
    scope = f'ref = {ref!r}\\n'
    operation = A if inputs['first'] else B
    return context.browser(scope + operation)

A = "result = js(ref)"
B = "result = dict(value=ref)"
"""
        for param in ('hello\\n', 'not a reference', "x'; result=123", 'x' * 257):
            with self.assertRaisesRegex(RuntimeError, 'unsupported_browser_step'):
                self.ctx.invoke(source, 'run', dict(ref=param, first=True))
        self.page.assert_not_called()
        self.assertEqual(self.ctx.invoke(source, 'run', dict(ref='abc-23', first=False)), {'value': 'abc-23'})
        self.assertEqual(self.ctx.invoke(source, 'run', dict(ref='abc-24', first=True)), 4)
        self.js.assert_called_once_with('abc-24')

    def test_incremental_package_fragments_reuse_the_cli_namespace(self):
        source = b"""
def run(context, inputs):
    step = "value = js('count')\\n"
    step += "result = value + 1" if inputs['more'] else "result = value"
    return context.browser(step)
"""
        self.assertEqual(self.ctx.invoke(source, 'run', {'more': True}), 5)
        self.assertEqual(self.ctx.invoke(source, 'run', {'more': False}), 4)

    def test_static_variants_and_revocation_before_step(self):
        source = b"""
def run(context, inputs):
    return context.browser("result=js('VAR')".replace('VAR', 'read' if inputs else 'count'))
"""
        for data, name in [({}, 'count'), ({'yes': 1}, 'read')]:
            self.assertEqual(self.ctx.invoke(source, 'run', data), 4)
            self.js.assert_called_once_with(name)
            self.js.reset_mock()
        self.ctx.check.side_effect = [None, job_worker.jobs._Inactive()]
        with self.assertRaises(job_worker.jobs._Inactive):
            self.ctx.invoke(source, 'run', {})
        self.js.assert_not_called()

    def test_examples_keep_all_existing_declared_steps(self):
        import ast
        from original_engine.installed_steps import link

        for relative, sizes in [
            ('docs/examples/threads', [1, 1, 1, 1, 1, 2]),
            ('tests/fixtures/sites/riset', [2]),
            ('tests/fixtures/sites/formulir', [1]),
        ]:
            with self.subTest(package=relative):
                source = (ROOT / relative / 'automation.py').read_bytes()
                tree = link(
                    source,
                    {'js', 'effect', 'binding', 'account', 'visit', 'package', 'key', 'version', 'inputs'},
                )
                calls = [
                    n
                    for n in ast.walk(tree)
                    if isinstance(n, ast.Call) and getattr(n.func, 'attr', '') == 'browser'
                ]
                self.assertEqual(sorted(len(n.keywords[0].value.elts) for n in calls), sizes)
                self.assertTrue(all(n.keywords[0].arg == '_steps' for n in calls))
                compile(tree, relative, 'exec')
