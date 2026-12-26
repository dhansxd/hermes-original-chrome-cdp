"""Negative controls for the isolated V35 evidence, with artificial markers only."""

import base64
from pathlib import Path
import secrets
import tempfile
import unittest

from channel_audit import Audit, check, file_scan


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

    def test_split_marker_in_file_detected_even_after_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'output').write_bytes(b'X' * (512 * 1024 - 8) + self.marker.encode())
            with self.assertRaisesRegex(AssertionError, 'marker in test profile'):
                file_scan((root,), [self.marker])
            (root / 'output').write_text('clean')
            self.assertEqual(file_scan((root,), [self.marker]), {'files_checked': 1, 'unreadable_files': 0})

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

    def test_non_launch_events_are_not_collected(self):
        audit = Audit([self.marker])
        audit.observe_process('open', (self.marker, 'r', 0))
        audit.observe_process('subprocess.Popen', ('test', ['test', 'plain'], None, {}))
        self.assertFalse(audit.found)
        self.assertEqual(audit.launch_events, {'subprocess.Popen': 1})
