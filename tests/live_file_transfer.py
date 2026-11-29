"""Real browser upload, download and scrolling with a disposable Hermes profile."""
import hashlib
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import urlopen

from live_catalog_transfer import Task, test_host
from native_windows import verify_cleanup, window_keys


class RealFileTransfers(unittest.TestCase):
    def test_w3c_upload_and_pypi_download(self):
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        windows = window_keys()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / 'hermes'
            page = root / 'catalog-upload-check.html'
            page.write_text('<!doctype html><html lang="en"><meta charset="utf-8">'
                            '<title>Catalog upload check</title><p>Browser verification.</p></html>')
            with test_host(home, source):
                task = Task(home)
                try:
                    task.browser('navigate', url='https://validator.w3.org/#validate_by_upload')
                    task.browser('wait', mode='element', selector='#uploaded_file')
                    task.browser('upload', path=str(page), selector='#uploaded_file')
                    task.browser('click', target='Check')
                    task.browser('wait', mode='element', selector='#results')
                    result = task.browser('read', max_chars=6000)
                    self.assertIn(page.name, result['output'])
                    self.assertIn('No errors', result['output'])
                    print('W3C_FILE_RECEIVED', flush=True)

                    task.browser('navigate', url='https://www.rfc-editor.org/rfc/rfc9110.html')
                    task.browser('wait', mode='element', selector='main,article,#content')
                    scroll_y = 'print(js("Math.round(window.scrollY)"))'
                    before_scroll = int(task.call('browser_exec', code=scroll_y)['output'])
                    task.browser('scroll', dy=420)
                    for _ in range(12):
                        after_scroll = int(task.call('browser_exec', code=scroll_y)['output'])
                        if after_scroll > before_scroll:
                            break
                        time.sleep(.1)
                    self.assertGreater(after_scroll, before_scroll)
                    print('RFC_SCROLL_VERIFIED', before_scroll, after_scroll, flush=True)

                    task.browser('navigate', url='https://docs.python.org/3/search.html')
                    task.browser('wait', mode='element', selector='[role=main] input[name=q]')
                    query = 'pathlib'
                    task.browser('type', selector='[role=main] input[name=q]', text=query)
                    typed = task.call('browser_exec', code='print(js("document.querySelector(\'[role=main] input[name=q]\').value"))')
                    self.assertEqual(typed['output'].strip(), query)
                    print('PYTHON_DOCS_TYPING_VERIFIED', flush=True)

                    metadata = json.load(urlopen('https://pypi.org/pypi/six/1.17.0/json', timeout=20))
                    archive = next(file for file in metadata['urls'] if file['packagetype'] == 'sdist')
                    task.browser('navigate', url='https://pypi.org/project/six/1.17.0/#files')
                    task.browser('wait', mode='element', selector='a[href*="six-1.17.0.tar.gz"]')
                    directory = Path.home() / 'Downloads'
                    old = set(directory.glob('six-1.17.0*.gz'))
                    clicked = task.browser('click', target=archive['filename'])
                    self.assertTrue(clicked['dispatched'])
                    for _ in range(80):
                        files = set(directory.glob('six-1.17.0*.gz')) - old
                        matches = [p for p in files if p.stat().st_size == archive['size']
                                   and hashlib.sha256(p.read_bytes()).hexdigest() == archive['digests']['sha256']]
                        if len(matches) == 1:
                            matches[0].unlink()
                            print('PYPI_DOWNLOAD_VERIFIED', archive['size'], flush=True)
                            break
                        time.sleep(.25)
                    else:
                        self.fail('No new download matched the official archive checksum.')
                finally:
                    task.end()
        verify_cleanup(windows)
