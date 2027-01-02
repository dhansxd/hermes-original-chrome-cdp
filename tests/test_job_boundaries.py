import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.effects import effect
from original_engine import jobs, job_worker
from original_engine.model_port import ModelPort
from site_packages import PackageView, install_site
from site_runner import bind_automation, run_automation, set_automation_profiles


class JobBoundaries(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_inactive_before_send_does_not_hold_next_attempt(self):
        active = Mock(side_effect=[True, True, False])
        act = Mock()
        args = self.root, 'site', 'owner', 'draft', 'item', 'event'
        self.assertEqual(effect(*args, active=active, inspect=lambda: 'ready', act=act)['status'], 'inactive')
        act.assert_not_called()
        inspect = Mock(side_effect=['ready', 'verified'])
        self.assertEqual(effect(*args, active=lambda: True, inspect=inspect, act=act)['status'], 'verified')
        act.assert_called_once()

    def test_crash_boundaries_do_not_release_held_effects(self):
        code = """
import sys,os
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from original_engine.effects import effect
root=Path(sys.argv[2])
stage=sys.argv[3]
def act():
    if stage=='intent':
        os._exit(29)
    (root/'acted').touch()
    if stage=='after':
        os._exit(29)
def inspect():
    if (root/'acted').exists():
        os._exit(29)
    return 'ready'
effect(root,'https://app.example','owner','draft','report','one',active=lambda:True,inspect=inspect,act=act)
"""
        for stage in ('intent', 'after', 'before_evidence'):
            folder = self.root / stage
            folder.mkdir()
            result = subprocess.run(
                [
                    sys.executable,
                    '-I',
                    '-B',
                    '-c',
                    code,
                    str(Path(__file__).resolve().parents[1]),
                    str(folder),
                    stage,
                ],
                cwd=folder,
                timeout=10,
            )
            self.assertEqual(result.returncode, 29)
            self.assertEqual((folder / 'acted').exists(), stage != 'intent')
            act = Mock()
            args = (folder, 'https://app.example', 'owner', 'draft', 'report')
            for event in ('one', 'two'):
                self.assertEqual(
                    effect(*args, event, active=lambda: True, inspect=lambda: 'ready', act=act)['status'],
                    'held',
                )
            act.assert_not_called()
            self.assertEqual(
                effect(*args, 'one', active=lambda: True, inspect=lambda: 'verified', act=act)['status'],
                'verified',
            )
            act.assert_not_called()

    def test_tickets_bound_to_one_active_job(self):
        now = [0]
        complete = Mock(return_value='summary')
        port = ModelPort('a', ['count'], complete, lambda: True, clock=lambda: now[0])
        request = dict(nonce=port.nonce, owner='a', instructions='summary', data={'count': 2})
        self.assertEqual(port.process(dict(request, owner='b'))['status'], 'invalid_ticket')
        self.assertEqual(port.process(request)['status'], 'completed')
        self.assertEqual(port.process(request)['status'], 'invalid_ticket')
        self.assertEqual(
            port.process(dict(request, nonce=port.nonce, data={'unexpected': 1}))['status'], 'invalid_step'
        )
        now[0] = 121
        self.assertEqual(port.process(dict(request, nonce=port.nonce))['status'], 'invalid_ticket')
        complete.assert_called_once()

    def test_declared_message_batch_keeps_order_and_previous_reply(self):
        complete = Mock(return_value='answer')
        port = ModelPort('task', ['incoming', 'previous_reply'], complete, lambda: True)
        data = dict(incoming=['first', 'second'], previous_reply='previous')
        result = port.process(dict(owner='task', nonce=port.nonce, instructions='reply', data=data))
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(json.loads(complete.call_args.args[0][1]['content']), data)
        complete.assert_called_once()

    def test_launcher_checks_registered_mode_instead_of_a_second_config_path(self):
        from scripts import site_monitor_host as host
        with patch.object(host, '_provider') as load, patch.object(host, 'open_task') as start:
            provider = load.return_value
            provider.get_setting.return_value = 'native'
            self.assertIsNone(host.dispatch_job('automation', 'feed', 'id', {}))
            provider.get_setting.assert_called_with('execution_mode')
            provider.get_setting.return_value = 'unavailable'
            self.assertEqual(host.dispatch_job('automation', 'feed', 'id', {})['status'], 'unknown_mode')
            start.assert_not_called()

    def test_fresh_profile_jobs_use_the_independent_provider(self):
        from scripts import site_monitor_host as host
        with patch.object(host, '_provider') as load, patch.object(host, 'open_task') as start, \
                patch('tools.url_safety.is_safe_url', return_value=True):
            provider = load.return_value
            provider.get_setting.return_value = None
            provider.run_bound_job.return_value = {'status': 'ok'}
            start.return_value.__enter__.return_value = (None, provider, Mock(), Mock())
            result = host.dispatch_job('automation', 'feed', 'id', {'url': 'https://example.org/'})
            self.assertEqual(result, {'status': 'ok'})
            provider.run_bound_job.assert_called_once()

    def test_no_empty_draft_or_provider_exception_output(self):
        for fn in (Mock(return_value='  '), Mock(side_effect=RuntimeError('sensitive-marker'))):
            port = ModelPort('a', ['count'], fn, lambda: True)
            reply = port.process(dict(nonce=port.nonce, owner='a', instructions='summary', data={'count': 2}))
            self.assertEqual(reply, {'status': 'model_unavailable'})

    def test_closed_job_model_port_reports_unavailable_without_calling_provider(self):
        provider = Mock()
        port = ModelPort('job', ['count'], provider, lambda: True)
        with tempfile.TemporaryDirectory(prefix='oc-', dir='/tmp') as root:
            with port.listen(Path(root)) as ticket:
                job = job_worker.BoundJob(('feed', 'id', '1'), {}, dict(port=ticket))
            with patch.object(job, 'check'), self.assertRaisesRegex(RuntimeError, '^model_unavailable$'):
                job.complete('summary', {'count': 1})
        provider.assert_not_called()

    def test_partial_job_preserves_list_progress_but_not_messages_or_drafts(self):
        request = dict(mode='automation', workspace=self.root, binding_home=self.root)
        report = dict(status='partial', inbox=dict(status='ok', observed=2, changed=0, baseline=True),
                      requests=dict(status='obscured'), drafts=dict(created=0, held=1), unresolved=1)
        raw = dict(report, inbox=dict(report['inbox'], events=['private']),
                   drafts=dict(report['drafts'], text='private', failed='private'),
                   conversations={'messages': ['private']}, ticket='private')
        with patch.object(job_worker, '_execute', return_value=raw):
            self.assertEqual(job_worker.run(request, {}), report)
            raw['requests'] = dict(status='private', changed=True)
            self.assertNotIn('requests', job_worker.run(request, {}))

    def test_interrupted_draft_job_reports_only_its_status(self):
        request = dict(mode='automation', workspace=self.root, binding_home=self.root)
        with patch.object(job_worker, '_execute', return_value=dict(status='interrupted', ticket='private')):
            self.assertEqual(job_worker.run(request, {}), {'status': 'interrupted'})

    def test_updated_code_job_reuses_binding_without_inheriting_model_fields(self):
        from contextlib import nullcontext
        from site_runner import _automation
        from original_engine.task import Identity

        source = self.root / 'src'
        source.mkdir()
        origin = 'https://app.example'
        with PackageView(self.root).activate():
            for version in ('1', '2'):
                (source / 'manifest.json').write_text(json.dumps(dict(
                    format=2, id='feed', version=version, origins=[origin], automations=['count'])))
                (source / 'automation.py').write_text(
                    "def count(context, inputs): return dict(status='completed', count=inputs['size'])")
                install_site(lambda _: True, source)
                if version == '1':
                    script = bind_automation('feed', 'count', url=origin, device='local', profile='Default',
                                             inputs={'size': 4})
                    jobs.review(self.root, origin, '/', 'feed', 'count', 'scheduled', fields=['topic'])
            identifier = Path(script).stem.split('-')[-1]
            binding = _automation('feed', identifier)[0]
        task = Mock(identity=Identity(self.root, 'test', 'job', 'local', 'Default'), phase='active')
        task.writer.return_value = nullcontext()
        task.engine.aborted.is_set.return_value = False
        task.engine._call.side_effect = lambda operation, module_root, payload: dict(
            state=job_worker.run(payload, {'js': Mock()}))
        model = Mock()
        inactive = jobs.scheduled(task, 'automation', 'feed', identifier, binding, selected=lambda: False)
        self.assertEqual(inactive, {'status': 'inactive'})
        task.engine._call.assert_not_called()
        result = jobs.scheduled(task, 'automation', 'feed', identifier, binding, complete=model)
        self.assertEqual(result, {'status': 'completed', 'count': 4})
        self.assertIsNone(task.engine._call.call_args.kwargs['payload']['port'])
        model.assert_not_called()

    def test_existing_launcher_switch_and_paused_binding(self):
        src = self.root / 'src'
        src.mkdir()
        (src / 'manifest.json').write_text(
            json.dumps(
                dict(format=2, id='feed', version='1', origins=['https://app.example'], automations=['count'])
            )
        )
        (src / 'automation.py').write_text('def count(context, inputs): return 2')
        routes = []

        def dispatch(kind, package, identifier, binding):
            routes.append((kind, package, identifier))
            return dict(status='completed')

        def native(*args):
            self.fail('unexpected native fallback')

        native.dispatch_job = dispatch
        opts = dict(url='https://app.example/', device='local')
        with PackageView(self.root).activate():
            install_site(lambda _: True, src)
            script = bind_automation('feed', 'count', profile='Default', **opts)
            ident = Path(script).stem.split('-')[-1]
            original = (self.root / 'scripts' / script).read_bytes()
            self.assertEqual(run_automation('feed', ident, native)['status'], 'completed')
            inventory = dict(success=True, device='local', profiles=[{'id': 'Default', 'name': 'A'}])
            set_automation_profiles('feed', 'count', inventory=inventory, profiles=[], url=opts['url'])
            self.assertEqual(run_automation('feed', ident, native)['status'], 'inactive')
            self.assertEqual((self.root / 'scripts' / script).read_bytes(), original)
            self.assertEqual(routes, [('automation', 'feed', ident)])
