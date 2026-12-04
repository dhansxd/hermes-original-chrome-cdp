"""Real browser upload, download and scrolling with a disposable Hermes profile."""
import hashlib
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import urlopen

from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys
from startup import PERSONAL


class RealFileTransfers(unittest.TestCase):
    def test_w3c_upload_and_pypi_download(self):
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        windows = window_keys()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / 'hermes'
            page = root / 'native-upload-check.html'
            page.write_text('<!doctype html><html lang="en"><meta charset="utf-8">'
                            '<title>Native upload check</title><p>Browser verification.</p></html>')
            with test_host(home, source):
                task = Task(home)
                try:
                    task.run("goto_url('https://validator.w3.org/#validate_by_upload')")
                    task.run("wait_for_element('#uploaded_file', timeout=25)")
                    task.run("root=cdp('DOM.getDocument')['root']['nodeId']\n"
                             "node=cdp('DOM.querySelector', nodeId=root, selector='#uploaded_file')['nodeId']\n"
                             f"cdp('DOM.setFileInputFiles', nodeId=node, files=[{str(page)!r}])")
                    task.run("js(\"document.querySelector('#uploaded_file').form.requestSubmit()\")")
                    deadline = time.monotonic() + 25
                    result = ''
                    while time.monotonic() < deadline:
                        receipt = task.call('browser_exec', code='print(js("document.body.innerText"))',
                                            expect_success=False)
                        result = receipt.get('output', '')
                        if receipt.get('success') and page.name in result and 'No errors' in result:
                            break
                        time.sleep(.25)
                    self.assertIn(page.name, result)
                    self.assertIn('No errors', result)
                    print('W3C_FILE_RECEIVED', flush=True)

                    task.run("goto_url('https://www.rfc-editor.org/rfc/rfc9110.html')")
                    task.run("wait_for_element('main,article,#content', timeout=25)")
                    scroll_y = 'print(js("Math.round(window.scrollY)"))'
                    before_scroll = int(task.call('browser_exec', code=scroll_y)['output'])
                    task.run("scroll(250, 300, dy=420)")
                    for _ in range(12):
                        after_scroll = int(task.call('browser_exec', code=scroll_y)['output'])
                        if after_scroll > before_scroll:
                            break
                        time.sleep(.1)
                    self.assertGreater(after_scroll, before_scroll)
                    print('RFC_SCROLL_VERIFIED', before_scroll, after_scroll, flush=True)

                    task.run("goto_url('https://docs.python.org/3/search.html')")
                    task.run("wait_for_element('[role=main] input[name=q]', timeout=25)")
                    query = 'pathlib'
                    task.run(f"fill_input('[role=main] input[name=q]', {query!r})")
                    typed = task.call('browser_exec', code='print(js("document.querySelector(\'[role=main] input[name=q]\').value"))')
                    self.assertEqual(typed['output'].strip(), query)
                    print('PYTHON_DOCS_TYPING_VERIFIED', flush=True)

                    metadata = json.load(urlopen('https://pypi.org/pypi/six/1.17.0/json', timeout=20))
                    archive = next(file for file in metadata['urls'] if file['packagetype'] == 'sdist')
                    task.run("goto_url('https://pypi.org/project/six/1.17.0/#files')")
                    task.run('wait_for_element(\'a[href*="six-1.17.0.tar.gz"]\', timeout=25)')
                    preferences = json.loads((PERSONAL / 'Default' / 'Preferences').read_text())
                    directory = Path(preferences.get('download', {}).get('default_directory') or
                                     Path.home() / 'Downloads')
                    old = set(directory.glob('six-1.17.0*.gz'))
                    task.run("""js("Array.from(document.links).find(a=>a.href.endsWith('six-1.17.0.tar.gz')).click()")""")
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
