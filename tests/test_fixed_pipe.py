import json
import socket
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.fixed import ACTIONS, FixedClient
from original_engine.harness import _CLIENT


class UpstreamArguments(unittest.TestCase):
    def test_discovery_uses_the_running_cli_exports_without_executing_them(self):
        def page_info():
            raise AssertionError('Discovery must not call a helper')

        worker = dict(js=lambda: None, page_info=page_info, _internal=page_info, unrelated=len,
                      version='1.0')
        exec(ACTIONS, worker)
        public = worker['_oc_public_helper']
        self.assertEqual(sorted(name for name in worker if public(name)), ['js', 'page_info'])
        worker['other_version'] = page_info
        self.assertTrue(public('other_version'))
        self.assertFalse(public('missing'))

    def test_discovery_shows_call_shape_without_calling_the_helper(self):
        def scroll(x, y, dy=-300, *, dx=0):
            raise AssertionError('must not scroll')

        worker = dict(js=lambda: None, scroll=scroll, unrelated=len, _hidden=scroll)
        exec(ACTIONS, worker)
        info = worker['_oc_helper_info']()
        self.assertEqual(info['cli_helpers'], ['js', 'scroll'])
        self.assertEqual(info['cli_parameters'], {'scroll': '(x, y, dy=-300, *, dx=0)'})
        scroll.__signature__ = 'unavailable'
        info = worker['_oc_helper_info']()
        self.assertIn('scroll', info['cli_helpers'])
        self.assertNotIn('scroll', info['cli_parameters'])

    def test_cli_program_can_combine_helpers_and_change_selection(self):
        selected = ['first']
        def select(tab):
            selected[0] = tab
        request = dict(operation='cli', target='first', page={'document': 'a'},
                       call=dict(code="print(current_tab()['targetId'])\nswitch_tab('second')\nprint(override())"))
        def override():
            return selected[0]
        override.__module__ = 'another_cli_module'
        worker = dict(json=json, request=request, override=override, switch_tab=select,
                      list_tabs=lambda: [dict(targetId='second', owner='you')],
                      current_tab=lambda: {'targetId': selected[0]},
                      js=lambda _: dict(status='page', page=request['page']))
        with unittest.mock.patch('sys.stdout'):
            exec(_CLIENT, worker)
        self.assertIn('override', worker['_oc_helper_info']()['cli_helpers'])
        self.assertEqual(worker['reply'], dict(target='second', state=dict(status='dispatched',
                         output='first\nsecond\n', attached=['second'])))

    def test_cli_syntax_error_does_not_block_the_next_action(self):
        click = Mock()
        request = dict(operation='cli', target='task', page=None, call={'code': 'click()\nif ('})
        worker = dict(json=json, request=request, click=click, print=lambda _: None,
                      switch_tab=lambda _: None, current_tab=lambda: {'targetId': 'task'},
                      list_tabs=lambda: [dict(targetId='task', owner='you')])
        exec(_CLIENT, worker)
        state = worker['reply']['state']
        self.assertEqual((state['status'], state['line'], state['not_dispatched']), ('cli_syntax_error', 2, True))
        click.assert_not_called()
        request['call']['code'] = 'click()'
        exec(_CLIENT, worker)
        self.assertEqual(worker['reply']['state']['status'], 'dispatched')
        click.assert_called_once()
        # Errors raised after an action must not be called a parse failure.
        request['call']['code'] = 'click()\nraise SyntaxError()'
        with self.assertRaises(SyntaxError):
            exec(_CLIENT, worker)

    def dispatch(self, helper, args, kwargs):
        request = dict(operation='cli', target='task', page={'document': 'a'},
                       call=dict(helper='measure', args=args, kwargs=kwargs))
        worker = dict(request=request, json=json, print=lambda _: None, measure=helper,
                      switch_tab=lambda target: None, current_tab=lambda: {'targetId': 'task'},
                      js=lambda _: dict(status='page', page=request['page']))
        exec(_CLIENT, worker)
        return worker['reply']['state']

    def test_cli_tab_helpers_report_actual_selection_not_the_input_target(self):
        for helper, output in [('new_tab', 'next'), ('switch_tab', 'session')]:
            selected = ['task']
            def switch_tab(target):
                selected[0] = target
                return 'session'
            def new_tab():
                selected[0] = 'next'
                return selected[0]
            request = dict(operation='cli', target='task', page={'document': 'a'},
                           call=dict(helper=helper, args=['next'] if helper == 'switch_tab' else []))
            worker = dict(request=request, json=json, print=lambda _: None, new_tab=new_tab,
                          switch_tab=switch_tab, current_tab=lambda: {'targetId': selected[0]},
                          js=lambda _: dict(status='page', page=request['page']))
            exec(_CLIENT, worker)
            self.assertEqual(worker['reply'], dict(target='next', state=dict(status='dispatched', output=output)))

    def test_invalid_arguments_never_enter_the_helper_or_echo_values(self):
        calls = []

        def measure(x, y, *, offset=0):
            calls.append((x, y, offset))
            return 12

        for args, kwargs in [(['marker'], {}), ([1, 2], {'x': 'marker'}), ([1, 2], {'wrong': 'marker'})]:
            self.assertEqual(self.dispatch(measure, args, kwargs),
                             dict(status='helper_arguments_mismatch', output='measure(x, y, *, offset=0)'))
        self.assertEqual(calls, [])
        self.assertEqual(self.dispatch(measure, [1, 2], {'offset': 3}), dict(status='dispatched', output=12))
        self.assertEqual(calls, [(1, 2, 3)])

    def test_binary_cli_output_survives_json_transport(self):
        self.assertEqual(self.dispatch(lambda: b'abc', [], {}), {
            'status': 'dispatched', 'output': {'encoding': 'base64', 'data': 'YWJj'}})

    def test_named_helper_uses_only_the_current_unique_control(self):
        page = {'origin': 'https://example.org', 'document': 'a'}
        check = dict(mode='preflight', page=page, control={'selectors': ['.field']})
        for name, helper in [('fill_input', lambda selector, text: [selector, text]),
                             ('upload_file', lambda target, path: [target, path])]:
            request = dict(operation='cli', target='task', page=page, preflight=check,
                           call=dict(helper=name, args=['value']))
            worker = dict(request=request, json=json, print=lambda _: None, switch_tab=lambda _: None,
                          current_tab=lambda: {'targetId': 'task'}, js=lambda _: observed)
            worker[name] = helper
            observed = dict(status='page', page=page, selector='.field')
            exec(_CLIENT, worker)
            self.assertEqual(worker['reply']['state'], dict(status='dispatched', output=['.field', 'value']))
            observed = dict(status='ambiguous_control')
            exec(_CLIENT, worker)
            self.assertEqual(worker['reply']['state'], dict(status='ambiguous_control', not_dispatched=True))
        request['call'] = dict(helper='click_at_xy')
        worker['click_at_xy'] = lambda x, y: [x, y]
        observed = dict(status='page', page=page, point=[34, 95])
        exec(_CLIENT, worker)
        self.assertEqual(worker['reply']['state'], dict(status='dispatched', output=[34, 95]))

    def test_unscoped_cli_rejection_is_not_a_dispatch(self):
        page = {'origin': 'https://example.org', 'document': 'a'}
        request = dict(operation='cli', target='task', page=page, call={'helper':'send'},
                       preflight=dict(mode='preflight', page=page, expect='Sent'))
        for state in (dict(status='dialog_pending'), dict(status='page', page=dict(page, document='b'))):
            worker = dict(request=request, json=json, print=lambda _: None, send=lambda: self.fail('sent'),
                          switch_tab=lambda target: None, current_tab=lambda: {'targetId': 'task'}, js=lambda _: state)
            exec(_CLIENT, worker)
            self.assertTrue(worker['reply']['state']['not_dispatched'])

    def test_cli_checks_the_result_again_after_worker_startup(self):
        page = {'origin': 'https://example.org', 'document': 'a'}
        request = dict(operation='cli', target='task', page=page, call={'helper': 'advance'},
                       preflight=dict(mode='preflight', page=page, expect='Ready', effect='interact'))
        calls = []

        def advance():
            calls.append('advance')

        def js(expression):
            if expression.endswith('(' + json.dumps(request['preflight']) + ')'):
                return observed
            return dict(status='page', page=page)

        for observed, outcome in [(dict(status='verified'), 'verified'),
                                  (dict(status='dialog_pending'), 'dialog_pending'),
                                  (dict(status='page', page=dict(page, document='b')), 'document_changed'),
                                  (dict(status='page', page=page), 'dispatched')]:
            worker = dict(request=request, json=json, print=lambda _: None, advance=advance,
                          switch_tab=lambda target: None, current_tab=lambda: {'targetId': 'task'}, js=js)
            exec(_CLIENT, worker)
            self.assertEqual(worker['reply']['state']['status'], outcome)
            self.assertEqual(len(calls), int(outcome == 'dispatched'))

    def test_scoped_cli_change_after_startup_is_not_a_submission(self):
        page = {'document': 'a'}
        request = dict(operation='cli', target='task', page=page, call={'code': 'advance()'},
                       preflight=dict(mode='preflight', page=page, account='acct', object='file'))
        worker = dict(request=request, json=json, print=lambda _: None, advance=lambda: self.fail('dispatched'),
                      switch_tab=lambda _: None, current_tab=lambda: {'targetId': 'task'},
                      js=lambda _: dict(status='account_mismatch'))
        exec(_CLIENT, worker)
        self.assertEqual(worker['reply']['state'], dict(status='account_mismatch', not_dispatched=True))

    def test_type_error_inside_a_running_helper_is_not_a_binding_error(self):
        calls = []

        def measure():
            calls.append(1)
            raise TypeError('after dispatch')

        with self.assertRaisesRegex(TypeError, 'after dispatch'):
            self.dispatch(measure, [], {})
        self.assertEqual(calls, [1])


class NavigationActivation(unittest.TestCase):
    def setUp(self):
        self.cdp = Mock(return_value={'result': {'value': {'status': 'dispatched'}}})
        self.js = Mock(return_value={'status': 'ready'})
        worker = dict(json=json, switch_tab=lambda _: None, current_tab=lambda: {'targetId': 'task'},
                      cdp=self.cdp, js=self.js)
        exec(ACTIONS, worker)
        self.step = worker['_oc_step']
        self.spec = dict(mode='act', role='button', effect='navigate', label='Add')

    def test_only_the_navigation_press_has_activation(self):
        for override in (dict(mode='resolve'), dict(mode='proof'), dict(frame='Login'),
                         dict(effect='submit'), dict(role='link')):
            self.step(dict(operation='ui', target='task', spec={**self.spec, **override}))
        self.cdp.assert_not_called()
        result = self.step(dict(operation='ui', target='task', spec=self.spec))
        self.assertEqual(result, dict(target='task', state={'status': 'dispatched'}))
        self.cdp.assert_called_once()
        args, options = self.cdp.call_args
        self.assertEqual(args, ('Runtime.evaluate',))
        self.assertTrue(options['userGesture'] and options['awaitPromise'])
        self.assertEqual(self.js.call_count, 5)

    def test_uncertain_click_is_not_replayed(self):
        self.cdp.return_value = {'exceptionDetails': {'text': 'page changed'}}
        with self.assertRaisesRegex(RuntimeError, 'navigation outcome unknown'):
            self.step(dict(operation='ui', target='task', spec=self.spec))
        self.cdp.assert_called_once()
        self.js.assert_not_called()


class PublicFieldNames(unittest.TestCase):
    def setUp(self):
        worker = {}
        exec(ACTIONS, worker)
        self.summary = worker['_oc_summary']
        self.labels = worker['_oc_fields']

    def test_only_distinct_indices_can_name_fields(self):
        password = self.labels.index(('password', 'Password'))
        otp = self.labels.index(('otp', 'Kode verifikasi'))
        state = self.summary(dict(interruption='private_or_verification', private_fields=[
            [otp, 'verification'], [-1, None], 'Page label', {'value': 'ignored'}, [True, None], [2.0, None],
            None, [len(self.labels), None], [password, 'login'], [otp, 'verification'], [0, 'arbitrary text'],
        ]))
        self.assertEqual(state['private_fields'], [
            dict(kind='password', field='Password', purpose='login'),
            dict(kind='otp', field='Kode verifikasi', purpose='verification'),
        ])

    def test_signup_and_unspecified_password_do_not_imply_login(self):
        state = self.summary(dict(interruption='private_or_verification',
                                  private_fields=[[0, None], [2, 'signup'], [3, 'verification']]))
        self.assertEqual(state['private_fields'], [
            dict(kind='password', field='Password'),
            dict(kind='password', field='New password', purpose='signup'),
        ])

    def test_no_names_for_other_interruptions_or_invalid_data(self):
        self.assertEqual(self.summary(dict(private_fields=[[0, None]])), {})
        self.assertEqual(self.summary(dict(interruption='dialog_pending', private_fields=[[0, None]])),
                         dict(interruption='dialog_pending'))
        self.assertNotIn('private_fields', self.summary(dict(
            interruption='private_or_verification', private_fields='Password')))

    def test_method_or_origin_failure_is_not_a_field_hint(self):
        for reason in ('post_required', 'wrong_origin', 'arbitrary text'):
            state = self.summary(dict(interruption='private_or_verification', private_fields=[], private_form=reason))
            self.assertEqual(state['private_fields'], [])
            self.assertEqual(state.get('private_form'), reason if reason != 'arbitrary text' else None)
        self.assertNotIn('private_form', self.summary(dict(
            interruption='private_or_verification', private_fields=[[0, None]], private_form='post_required')))


class FixedPipe(unittest.TestCase):
    def setUp(self):
        self.client = FixedClient.__new__(FixedClient)
        self.client.channel, self.server = socket.socketpair()
        self.client.sequence = 0
        self.client.buffer = bytearray()
        self.addCleanup(self.server.close)
        self.addCleanup(self.client.channel.close)
        self.request = json.dumps({'operation': 'inspect', 'target': 'mine'}).encode()

    def test_split_reply_resumes_without_resending(self):
        self.server.sendall(b'1\t{"result":')
        with self.assertRaises(subprocess.TimeoutExpired):
            self.client.communicate(self.request, timeout=0.02)
        self.assertEqual(self.server.recv(2048), b'1\t' + self.request + b'\n')
        self.server.sendall(b'true}\n')
        data, _ = self.client.communicate(None, timeout=0.2)
        self.assertEqual(json.loads(data), dict(result=True))
        self.server.setblocking(False)
        with self.assertRaises(BlockingIOError):
            self.server.recv(1)

    def test_previous_sequence_cannot_answer_a_later_request(self):
        self.server.sendall(b'1\t{}\n')
        self.client.communicate(self.request, timeout=0.2)
        self.server.sendall(b'1\t{}\n')
        with self.assertRaises(ValueError):
            self.client.communicate(self.request, timeout=0.2)

    def test_extra_or_unbounded_reply_stops_channel(self):
        self.server.sendall(b'1\t{}\n2\t{}\n')
        with self.assertRaises(ValueError):
            self.client.communicate(self.request, timeout=0.2)

    def test_oversized_reply_is_rejected_before_decoding(self):
        self.client.LIMIT = 10
        self.server.sendall(b'1\t' + b'x' * 15 + b'\n')
        with self.assertRaises(ValueError):
            self.client.communicate(self.request, timeout=0.2)

    def test_lost_channel_never_supplies_an_empty_result(self):
        self.server.shutdown(socket.SHUT_WR)
        with self.assertRaises(ValueError):
            self.client.communicate(self.request, timeout=0.2)
