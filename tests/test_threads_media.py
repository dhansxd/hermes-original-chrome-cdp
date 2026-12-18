"""The Threads media step rejects unusable inputs before touching the editor."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from site_packages import disable_site, install_site
from site_runner import run_site_step


class ThreadsMediaInputs(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(self.home), BU_NAME=''))
        install_site(lambda _: True, Path(__file__).resolve().parents[1] / 'docs/examples/threads')

    def attach(self, files):
        def read_page(expression):
            return {'location.origin': 'https://www.threads.com', 'location.pathname': '/'}[expression]

        return run_site_step(read_page, 'threads', 'lampirkan_media',
                             dict(account='/@shop', files=files, cdp=self.fail))

    def test_invalid_batch_does_not_partially_attach(self):
        image = self.home / 'fixture.png'
        image.write_bytes(b'fixture')
        empty = self.home / 'empty.mp4'
        empty.touch()
        for files in [[], str(image), ['relative.png'], [str(self.home)], [str(empty)],
                      [str(image), str(self.home / 'missing.mp4')]]:
            with self.subTest(files=files):
                self.assertEqual(self.attach(files), {'status': 'invalid_media'})

    def test_unrelated_file_and_disabled_package(self):
        text = self.home / 'example.txt'
        text.write_text('fixture')
        self.assertEqual(self.attach([str(text)]), {'status': 'invalid_media'})
        disable_site('threads')
        self.assertEqual(self.attach([str(text)]), {'status': 'inactive'})
