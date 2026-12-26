"""Negative controls for the isolated V35 evidence, with artificial markers only."""

import base64
import gzip
import io
import json
import tarfile
from pathlib import Path
import secrets
import tempfile
import unittest
from unittest.mock import Mock, patch

import psutil

from channel_audit import Audit, STAGES, check, file_scan, read_profile_export, read_session_export


class ChannelAuditTests(unittest.TestCase):
    def setUp(self):
        self.marker = secrets.token_urlsafe(23)

    def test_binary_and_embedded_base64_with_non_aligned_prefix_and_suffix(self):
        check('ordinary status', [self.marker])
        for encoding in ('utf-8', 'utf-16le', 'utf-16be'):
            with self.assertRaises(AssertionError):
                check(self.marker.encode(encoding), [self.marker])
        for encode in (base64.b64encode, base64.urlsafe_b64encode):
            for offset in range(3):
                data = encode(b'<' * offset + self.marker.encode() + b'>>').rstrip(b'=')
                with self.subTest(offset=offset, encoding=encode.__name__), self.assertRaises(AssertionError):
                    check(data, [self.marker])

    def test_spent_url_evidence_deduplicates_tickets_and_never_exempts_private_data(self):
        local, signed, absent = (secrets.token_urlsafe(32) for _ in range(3))
        groups = {'desktop': [local, absent], 'telegram': [signed]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'Sessions').mkdir()
            (root / 'segmentation_platform').mkdir()
            # Split the longer signature across the scanner's block boundary.
            data = b'.' * (512 * 1024 - 60) + signed.encode('utf-16le')
            for name in ('one', 'two'):
                (root / 'Sessions' / name).write_bytes(data)
            (root / 'History-wal').write_text(local)
            (root / 'segmentation_platform' / 'ukm_db').write_bytes(base64.b64encode(local.encode()))
            extra = root / 'other'
            extra.write_text(signed)
            result = file_scan((root,), [self.marker], spent=groups)
            self.assertEqual(result['files_checked'], 5)
            self.assertEqual(
                result['spent_launch'],
                {
                    'desktop': {'tested': 2, 'found': 1, 'sinks': {'history': 1, 'local_metrics': 1}},
                    'telegram': {'tested': 1, 'found': 1, 'sinks': {'session': 1, 'other': 1}},
                },
            )
            check(json.dumps(result), [local, signed, absent])
            for invalid in ({'desktop': [local, local]}, {'desktop': [local], 'telegram': [local]}):
                with self.assertRaises(AssertionError):
                    file_scan((root,), [self.marker], spent=invalid)
            with self.assertRaises(AssertionError):
                file_scan((root,), [local], spent=groups)
            extra.write_text(signed + self.marker)
            with self.assertRaisesRegex(AssertionError, 'marker in test profile'):
                file_scan((root,), [self.marker], spent=groups)

    def test_navigation_index_identifies_spent_launch_without_exempting_session_access(self):
        signed = secrets.token_urlsafe(32)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('Top Sites', 'Top Sites-journal'):
                (root / name).write_text(signed)
            spent = {'telegram': [signed]}
            result = file_scan((root,), [self.marker], spent=spent)
            self.assertEqual(result['spent_launch']['telegram'], {
                'tested': 1, 'found': 1, 'sinks': {'navigation_index': 1},
            })
            check(json.dumps(result), [signed, self.marker])
            (root / 'Top Sites').write_text(signed + self.marker)
            with self.assertRaisesRegex(AssertionError, 'marker in test profile'):
                file_scan((root,), [self.marker], spent=spent)

    def test_split_marker_in_file_detected_even_after_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'output').write_bytes(b'X' * (512 * 1024 - 8) + self.marker.encode())
            with self.assertRaisesRegex(AssertionError, 'marker in test profile'):
                file_scan((root,), [self.marker])
            (root / 'output').write_text('clean')
            self.assertEqual(file_scan((root,), [self.marker]), {'files_checked': 1, 'unreadable_files': 0})

    def test_export_requires_each_session_and_each_tool_result_exactly_once(self):
        events = [{'session_id': 'a', 'tool_call_id': 'first'}, {'session_id': 'b', 'tool_call_id': 'second'}]
        rows = [
            json.dumps(
                {'id': e['session_id'], 'messages': [{'role': 'tool', 'tool_call_id': e['tool_call_id']}]}
            )
            for e in events
        ]
        clean = '\n'.join(rows)
        self.assertEqual(read_session_export(clean, [self.marker], events), 2)
        for broken in ('', rows[0], clean + '\n' + rows[1], clean.replace('second', 'first')):
            with self.assertRaises(AssertionError):
                read_session_export(broken, [self.marker], events)

    def test_archive_checks_unrelated_members_and_rejects_corruption(self):
        events = [{'session_id': 'a', 'tool_call_id': 'one'}]
        row = json.dumps({'id': 'a', 'messages': [{'role': 'tool', 'tool_call_id': 'one'}]}).encode()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'profile.tar.gz'
            for extra in (b'ordinary', self.marker.encode('utf-16le')):
                with tarfile.open(path, 'w:gz') as archive:
                    for name, data in [('sessions/oc-audit.jsonl', row), ('extra', extra)]:
                        entry = tarfile.TarInfo('default/' + name)
                        entry.size = len(data)
                        archive.addfile(entry, io.BytesIO(data))
                if extra == b'ordinary':
                    self.assertEqual(read_profile_export(path, [self.marker], events), 1)
                    path.write_bytes(path.read_bytes()[:-4])
                    with self.assertRaises((gzip.BadGzipFile, EOFError)):
                        read_profile_export(path, [self.marker], events)
                else:
                    with self.assertRaisesRegex(AssertionError, 'private marker'):
                        read_profile_export(path, [self.marker], events)

    def test_process_event_canary_in_binary_argv_or_environment_is_detected(self):
        for event, args in (
            ('subprocess.Popen', ('test', ['test', self.marker.encode()], None, {})),
            ('os.posix_spawn', ('test', ['test'], {b'X': self.marker.encode()})),
            ('os.exec', ('test', ['test', self.marker], {})),
            ('os.putenv', (b'X', self.marker.encode())),
            ('os.system', (self.marker,)),
        ):
            with self.subTest(event=event):
                audit = Audit([self.marker])
                audit.observe_process(event, args)
                self.assertTrue(audit.found)
                self.assertEqual(audit.launch_events, {event: 1})

    def test_markers_issued_during_run_cover_later_launches_and_process_samples(self):
        audit = Audit([self.marker])
        ticket = secrets.token_urlsafe(32)
        audit.watch(ticket)
        audit.observe_process('os.posix_spawn', ('test', ['test'], {b'X': ticket.encode()}))
        self.assertTrue(audit.found)
        with patch('channel_audit.psutil.Process') as proc:
            proc.return_value.children.return_value = []
            proc.return_value.cmdline.return_value = ['test', ticket]
            with self.assertRaisesRegex(AssertionError, 'private marker'):
                audit.sample()
        with self.assertRaises(AssertionError):
            audit.watch(ticket)

    def test_missing_argv_is_not_a_clean_sample(self):
        audit = Audit([self.marker])
        children = [Mock() for _ in range(5)]
        children[0].cmdline.side_effect = psutil.ZombieProcess(1)
        children[1].cmdline.side_effect = psutil.NoSuchProcess(2)
        children[2].cmdline.side_effect = psutil.AccessDenied(3)
        children[3].cmdline.return_value = []
        children[4].cmdline.return_value = ['worker']
        with patch('channel_audit.psutil.Process') as proc:
            proc.return_value.children.return_value = children
            proc.return_value.cmdline.return_value = ['runner']
            audit.sample()
        self.assertEqual(audit.args, 2)
        self.assertEqual(audit.missing, {'zombie': 1, 'exited': 1, 'denied': 1, 'empty': 1})

    def test_non_launch_events_are_not_collected(self):
        audit = Audit([self.marker])
        audit.observe_process('open', (self.marker, 'r', 0))
        audit.observe_process('subprocess.Popen', ('test', ['test', 'plain'], None, {}))
        self.assertFalse(audit.found)
        self.assertEqual(audit.launch_events, {'subprocess.Popen': 1})

    def test_all_tool_events_are_paired_and_checked_including_native_refusals(self):
        def trial():
            audit = Audit([self.marker])
            for stage in STAGES:
                for tool in ('browser_exec', 'original_chrome'):
                    if tool == 'browser_exec' and stage != 'post_tool_call':
                        continue
                    event = dict(
                        tool_name=tool,
                        session_id='test',
                        tool_call_id=tool,
                        telemetry_schema_version='hermes.observer.v1',
                    )
                    if stage != 'on_tool_start':
                        event.update(
                            result='writer denied' if tool == 'browser_exec' else 'ok',
                            status='blocked' if tool == 'browser_exec' else 'ok',
                        )
                    self.assertIsNone(audit.observer(stage)(**event))
            return audit

        audit = trial()
        self.assertEqual(audit.telemetry(1, 1), dict(telemetry_stages=3, telemetry_events=4))
        self.assertEqual(len(audit.events), 1)
        for stage in ('on_tool_start', 'transform_tool_result'):
            unexpected = trial()
            unexpected.observed[stage].append(unexpected.observed['post_tool_call'][0])
            with self.assertRaises(AssertionError):
                unexpected.telemetry(1, 1)
        for stage in STAGES:
            for index, event in enumerate(trial().observed[stage]):
                bad_pair = (
                    ('status', 'ok')
                    if event['tool_name'] == 'browser_exec'
                    else ('tool_call_id', 'different')
                )
                with self.subTest(stage=stage, index=index):
                    for key, value in (
                        ('error_message', self.marker),
                        ('middleware_trace', [self.marker]),
                        bad_pair,
                    ):
                        audit = trial()
                        audit.observed[stage][index][key] = value
                        with self.assertRaises(AssertionError):
                            audit.telemetry(1, 1)
                    audit = trial()
                    audit.observed[stage].pop(index)
                    with self.assertRaises(AssertionError):
                        audit.telemetry(1, 1)
