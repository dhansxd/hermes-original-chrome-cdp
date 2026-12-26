"""V39: public CSV export and file selection via bound packages in separate Chrome processes.

No user files, network writes, scheduler, account or model. Only the isolated test
browser receives a download directory. Verify the result independently of the job.
"""

import csv
import json
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from isolated_chrome import browser

from original_engine.distribution import Distribution
from original_engine.jobs import review, scheduled
from original_engine.task import Identity, Task
from site_packages import PackageView, install_site
from site_runner import _automation, bind_automation

ORIGIN = 'https://www.iana.org'
PAGE = '/assignments/media-types'
EXPORT = ORIGIN + PAGE + '/image.csv'
# No generic selector, code or destination argument is accepted from the host.
STEP = '''
count=js("""(()=>{
  if(location.href!=='https://www.iana.org/assignments/media-types'||
     document.querySelector('dialog[open],[role=dialog],[aria-modal=true],[popover]:popover-open'))return 0;
  const links=[...document.links].filter(n=>n.href==='https://www.iana.org/assignments/media-types/image.csv');
  const rows=document.querySelectorAll('table#table-image tbody tr').length;
  if(!rows||links.length!==1)return 0;
  const link=links[0];
  if(link.target||link.innerText.trim()!=='CSV'||link.matches('[ping],[onclick],[aria-disabled=true]'))return 0;
  link.scrollIntoView({block:'center',behavior:'instant'});
  const r=link.getBoundingClientRect();
  if(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)!==link)return 0;
  link.click();
  return rows;
})()""")
result={'status':'dispatched' if count else 'held','count':count}
'''
PICK = '''
cdp('Network.enable')
cdp('Network.emulateNetworkConditions',offline=True,latency=0,downloadThroughput=-1,uploadThroughput=-1)
ready=js("""(()=>{
  if(navigator.onLine||location.href!=='https://www.selenium.dev/selenium/web/upload.html'||
     document.querySelector('dialog[open],[role=dialog],[aria-modal=true],[popover]:popover-open'))return false;
  const list=document.querySelectorAll('input[type=file]'), f=list[0];
  if(list.length!==1||f.disabled||!f.form||f.files.length||!f.checkVisibility())return false;
  const r=f.getBoundingClientRect();
  if(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)!==f)return false;
  window.fileEvents={input:0,change:0,submit:0};
  for(const name of ['input','change'])
    f.addEventListener(name,e=>{if(e.isTrusted)fileEvents[name]++});
  f.form.addEventListener('submit',e=>{e.preventDefault();fileEvents.submit++},true);
  return true;
})()""")
if ready:
    upload_file('input[type=file]',inputs['file'])
result={'status':'dispatched' if ready else 'held'}
'''


@contextmanager
def bound(lab, workspace, runtime, origin, page, program, inputs=None, *, track=None, expected='dispatched'):
    source = workspace / 'source'
    source.mkdir(mode=0o700)
    package = {'format': 2, 'id': 'transfer', 'version': '1', 'origins': [origin], 'automations': ['run']}
    (source / 'manifest.json').write_text(json.dumps(package))
    (source / 'automation.py').write_text(
        f'def run(context, inputs):\n    return context.browser({program!r})\n'
    )
    with PackageView(workspace).activate():
        install_site(lambda _: True, source)
        script = bind_automation(
            'transfer', 'run', url=origin + page, device='local', profile='Default', inputs=inputs
        )
        identifier = Path(script).stem.split('-')[-1]
        binding = _automation('transfer', identifier)[0]
    review(workspace, origin, page, 'transfer', 'run', 'scheduled')
    before = lab.pages()
    with lab.task() as relay:
        task = Task(
            Identity(workspace, 'owner', 'transfer', 'local', 'Default'),
            Distribution(runtime).python(),
            relay,
        )
        try:
            outcome = scheduled(task, 'automation', 'transfer', identifier, binding, track=track)
            if expected is not None:
                assert outcome['status'] == expected, outcome['status']
            target = task.engine.target
            assert target in relay.owned_pages and lab.pages() == before | {target}
            sid = lab.control.call('Target.attachToTarget', {'targetId': target, 'flatten': True})[
                'sessionId'
            ]
            try:
                yield outcome, sid
            finally:
                lab.control.call('Target.detachFromTarget', {'sessionId': sid})
        finally:
            task.stop()
    assert lab.pages() == before


def picker(runtime):
    # A real Selenium web form, with that target offline before choosing a file.
    # File selection is not proof of a server upload. No submit or form navigation.
    origin, page = 'https://www.selenium.dev', '/selenium/web/upload.html'
    with TemporaryDirectory() as tmp, browser(public_selenium=True) as lab:
        workspace = Path(tmp).resolve()
        text = workspace / 'probe.txt'
        text.write_bytes(b'Original Chrome transfer check')
        with bound(lab, workspace, runtime, origin, page, PICK, {'file': str(text)}) as (outcome, sid):
            assert set(outcome) == {'status'}
            frame = lab.control.call('Page.getFrameTree', {}, sid)['frameTree']['frame']
            assert frame['url'] == origin + page
            verified = lab.control.call(
                'Runtime.evaluate',
                {
                    'expression': """(async()=>{
                    const list=document.querySelector('input[type=file]').files;
                    return list.length===1 && list[0].name==='probe.txt' &&
                        await list[0].text()==='Original Chrome transfer check' &&
                        fileEvents.input===1 && fileEvents.change===1 && !fileEvents.submit;
                })()""",
                    'awaitPromise': True,
                    'returnByValue': True,
                },
                sid,
            )
            assert verified['result'].get('value') is True, 'file selection not confirmed'
        print(
            json.dumps({'public_file_selection': 1, 'content_verified': True, 'submits': 0, 'cleanup': True})
        )


def download(runtime):
    with TemporaryDirectory() as tmp, browser(public_iana=True) as lab:
        workspace = Path(tmp).resolve()
        output = workspace / 'downloads'
        output.mkdir(mode=0o700)
        started, finished, done = [], [], Event()

        def event(message):
            method = message.get('method')
            if method == 'Browser.downloadWillBegin':
                started.append(message['params'])
            if method == 'Browser.downloadProgress' and message['params']['state'] != 'inProgress':
                finished.append(message['params'])
                done.set()

        lab.control.on_event = event
        call = lab.control.call
        call(
            'Browser.setDownloadBehavior',
            {
                'behavior': 'allow',
                'downloadPath': str(output),
                'eventsEnabled': True,
            },
        )
        with bound(lab, workspace, runtime, ORIGIN, PAGE, STEP) as (outcome, sid):
            assert done.wait(15), 'download event missing'
            assert len(started) == len(finished) == 1 and started[0]['url'] == EXPORT
            assert finished[0]['guid'] == started[0]['guid'] and finished[0]['state'] == 'completed'
            assert started[0]['suggestedFilename'] == 'image.csv'
            frame = call('Page.getFrameTree', {}, sid)['frameTree']['frame']
            assert frame['id'] == started[0]['frameId'] and frame['url'] == ORIGIN + PAGE
            names = call(
                'Runtime.evaluate',
                {
                    'expression': """[...document.querySelectorAll('table#table-image tbody tr')]
                    .map(row=>row.cells[0].innerText.trim())""",
                    'returnByValue': True,
                },
                sid,
            )['result']['value']
            path = output / 'image.csv'
            until = time.monotonic() + 3
            while not path.is_file() and time.monotonic() < until:
                time.sleep(0.04)
            assert list(output.iterdir()) == [path] and not path.is_symlink()
            size = path.stat().st_size
            assert 0 < size < 1_000_000 and finished[0]['receivedBytes'] == size
            with path.open(encoding='utf-8-sig', newline='') as handle:
                rows = list(csv.DictReader(handle))
            assert len(rows) == len(names) == outcome['count']
            assert [row['Name'] for row in rows] == names, 'registry rows differ'
            assert {'image/jpeg', 'image/png'} <= {row['Template'] for row in rows}
            assert set(outcome) == {'status', 'count'}
        assert len(started) == len(finished) == 1
        print(
            json.dumps(
                {
                    'public_download': 1,
                    'upload': 0,
                    'bytes': size,
                    'rows': len(rows),
                    'same_frame': True,
                    'rows_match': True,
                    'cleanup': True,
                }
            )
        )


if __name__ == '__main__':
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes' or 'HERMES_HOME' in os.environ:
        raise RuntimeError('disposable standalone test home required')
    root = Path(sys.argv[1]).resolve()
    picker(root)
    download(root)
