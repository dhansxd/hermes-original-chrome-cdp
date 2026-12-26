"""V35: measure when a synthetic launch first reaches a fresh Chrome profile.

Only loopback, random test keys and a disposable test directory. The stalled
response withholds every script byte until the first disk sample has finished.
Print counts, never the URL, identity, signature, session or path.
"""

import json
import os
import secrets
import stat
import time
from pathlib import Path
from threading import Event
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode

from channel_audit import file_scan
from private_window import wait
from telegram_visibility import SHOWN, mini_lab

from original_engine.private import Request
from original_engine.telegram_private import MiniHandler

# No SDK, plugin UI, form, external resources or access exchange in this control.
EARLIEST = """<!doctype html><script nonce="NONCE">history.replaceState(null,'','/');</script>"""


def active_sinks(lab, marker):
    """Count direct byte matches only, in three known test sinks while the writer is live."""
    data = lab.data.resolve()
    assert data.parent.parent == Path('/tmp').resolve() and data.parent.name.startswith('oc-chrome-')
    assert data.name == 'data' and not (data / 'Default').is_symlink()
    assert len(marker) >= 80
    pattern = marker.encode()
    seen = set()
    root = data / 'Default'
    for name, group in [
        ('History*', 'history'),
        ('Sessions/*', 'session'),
        ('segmentation_platform/ukm_db*', 'local_metrics'),
    ]:
        for path in root.glob(name):
            assert path.resolve().is_relative_to(data)
            try:
                if not stat.S_ISREG(path.lstat().st_mode):
                    continue
                with path.open('rb') as stream:
                    previous = b''
                    while block := stream.read(131072):
                        if pattern in previous + block:
                            seen.add(group)
                            break
                        previous = block[-len(pattern) :]
            except FileNotFoundError:
                # The profile is active: absence here is not evidence of non-retention.
                continue
    return seen


def exercise(kind):
    assert kind in ('stalled', 'first_script', 'normal')
    audit = {}
    marker = ''
    # A negative control is not a real grant. Only count actually issued
    # session markers when reporting the grant sample size.
    grants = []
    control = secrets.token_urlsafe(32)
    observed = set()
    started, release = Event(), Event()
    replies = []

    def closed(home):
        if marker:
            audit.update(file_scan((home,), grants + [control], spent={'telegram': [marker]}))

    with mini_lab(after_close=closed, graceful=True) as (app, identity, lab):
        request = Request(identity.d, lambda: identity.d, lambda *_: False, ttl=45)
        identity.start = app.launches.add(request)
        identity.now = int(time.time())
        data = identity.launch()
        marker = parse_qs(data)['signature'][0]
        url = app.origin + '/#' + urlencode({'tgWebAppData': data})
        call = lab.control.call
        tab = call('Target.createTarget', {'url': 'about:blank', 'newWindow': True})['targetId']
        sid = call('Target.attachToTarget', {'targetId': tab, 'flatten': True})['sessionId']

        def js(expr):
            result = call('Runtime.evaluate', {'expression': expr, 'returnByValue': True}, sid)
            return result['result'].get('value')

        reply = MiniHandler._reply

        def handle(handler, status, body='', nonce=None):
            if not nonce:
                if status == 200 and '"access"' in body:
                    grants.append(json.loads(body)['access'].split('.')[1])
                return reply(handler, status, body, nonce)
            assert status == 200 and handler.path == '/'
            replies.append(1)
            if kind == 'first_script':
                return reply(handler, status, EARLIEST.replace('NONCE', nonce), nonce)
            if kind != 'stalled':
                return reply(handler, status, body, nonce)

            # Preserve all response headers and the exact byte stream. The
            # only difference from the product is a pause in network delivery.
            encoded = body.encode()
            cut = encoded.index(b'<script')
            write = handler.wfile.write

            def split(content):
                if content != encoded:
                    return write(content)
                write(content[:cut])
                handler.wfile.flush()
                started.set()
                assert release.wait(18)
                write(content[cut:])
                return len(content)

            with patch.object(handler.wfile, 'write', split):
                return reply(handler, status, body, nonce)

        def loading():
            return js("""document.readyState==='loading' && !!location.hash &&
                !document.scripts.length && !!document.querySelector('form[hidden]')""")

        try:
            with patch.object(MiniHandler, '_reply', handle):
                call('Page.navigate', {'url': url}, sid)
                if kind == 'stalled':
                    assert started.wait(5)
                    wait(loading)
                    stop = time.monotonic() + 4
                    while time.monotonic() < stop:
                        observed.update(active_sinks(lab, marker))
                        if len(observed) == 3:
                            break
                        time.sleep(0.25)
                    assert loading() and not grants and app.launches.pending[identity.start].session is None
                    release.set()
                wait(
                    lambda: js(
                        "location.protocol==='https:' && document.readyState==='complete' && !location.hash"
                    )
                )
                if kind == 'first_script':
                    assert js('document.scripts.length===1 && !document.querySelector("form")')
                    assert not grants and app.launches.pending[identity.start].session is None
                else:
                    wait(lambda: js(SHOWN))
                    assert len(grants) == 1 and request.status == 'waiting'
                    assert js("document.querySelector('input').value===''")
                # Keep the post-load dwell identical; immediately terminating a
                # fresh Chrome can race its normal history/session flush.
                time.sleep(4)
                after_load = active_sinks(lab, marker)
                assert not js('!!location.hash')
                assert len(replies) == 1 and js('!localStorage.length && !sessionStorage.length')
        finally:
            release.set()
            app.launches.drop(identity.start)
            call('Target.closeTarget', {'targetId': tab})
        assert request.status == 'cancelled' and not app.launches.pending
    assert audit['files_checked'] and not audit['unreadable_files']
    return {
        'kind': kind,
        'before_script': sorted(observed) if kind == 'stalled' else None,
        'active_after_load': sorted(after_load),
        'grants': len(grants),
        'files': audit['files_checked'],
        'retained_after_revocation': audit['spent_launch']['telegram'],
    }


if __name__ == '__main__':
    if not __debug__ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable host required')
    for variant in ('stalled', 'first_script', 'normal'):
        print(json.dumps(exercise(variant)), flush=True)
