"""Disposable screens only. The production plugin never receives screenshots or field contents."""

import base64
import json
import os
import secrets
import sys
from pathlib import Path
from isolated_chrome import browser
from private_window import covered, edit_test_marker, no_old_edits, wait
from original_engine.private import Destination, LocalForm, Request


def run(output=None):
    if os.getenv('OC_DISPOSABLE_TEST') != 'yes' or 'HERMES_HOME' in os.environ:
        raise RuntimeError('isolated standalone home required')
    if output:
        if not output.is_dir() or output.stat().st_mode & 0o077 or any(output.iterdir()):
            raise RuntimeError('expected a new private directory')
    with browser() as lab, lab.task() as relay:
        relay._start()
        original = set(relay.owned_pages)
        screens = 0
        for kind, size, theme in [
            ('password', (390, 844), 'light'),
            ('otp', (320, 640), 'dark'),
            ('api_key', (860, 760), 'light'),
        ]:
            signup = kind == 'password'
            purpose = 'signup' if signup else 'verification' if kind == 'otp' else 'settings'
            d = Destination('owner', 'task', 'Work', 'tab', 'doc', 'https://portal.example', purpose, kind)
            marker = secrets.token_hex(9)
            account = 'account-example@example.invalid'
            label = 'Portal riset' if kind != 'otp' else None
            project = 'Catatan 2026' if kind == 'api_key' else None
            request = Request(
                d,
                lambda: d,
                lambda *_: False,
                ttl=24 if kind == 'otp' else 300,
                allow_save=label is not None,
                choose=(lambda *_: False) if label else None,
                label=label,
                account=account,
                field={'password': 'Password baru', 'otp': 'Kode verifikasi', 'api_key': 'API key'}[kind],
                project=project,
            )
            with LocalForm(request) as form:
                wire = lab.control
                page = wire.call('Target.createTarget', dict(url='about:blank', newWindow=True))['targetId']
                sid = wire.call('Target.attachToTarget', dict(targetId=page, flatten=True))['sessionId']

                def js(source):
                    return (
                        wire.call('Runtime.evaluate', dict(expression=source, returnByValue=True), sid)
                        .get('result', {})
                        .get('value')
                    )

                wire.call(
                    'Emulation.setDeviceMetricsOverride',
                    dict(width=size[0], height=size[1], deviceScaleFactor=1, mobile=size[0] < 500),
                    sid,
                )
                wire.call(
                    'Emulation.setEmulatedMedia',
                    dict(features=[dict(name='prefers-color-scheme', value=theme)]),
                    sid,
                )
                form.open_private(lambda address: wire.call('Page.navigate', dict(url=address), sid))
                wait(lambda: js("document.querySelector('form')?.hidden===false"))
                assert js('document.documentElement.scrollWidth<=innerWidth')
                assert js("document.querySelector('time').hidden===false")
                assert js("document.querySelector('time').classList.contains('urgent')") == (kind == 'otp')
                assert js("document.querySelector('input').type==='password' && !location.hash")
                assert js("document.querySelectorAll('button:not([hidden])').length") == (
                    5 if signup else 2 if kind == 'otp' else 4
                )
                context = js("document.querySelector('dl').innerText")
                assert d.origin in context and account not in context and 'a•••e' in context
                if project:
                    assert project in context
                edit_test_marker(lab, sid, js, marker)
                for source in (
                    'document.documentElement.outerHTML',
                    'document.body.innerText',
                    'location.href',
                    'document.title',
                ):
                    assert marker not in js(source)
                assert js('!localStorage.length && !sessionStorage.length')
                assert page not in relay.owned and set(relay.owned_pages) == original

                def capture(suffix):
                    nonlocal screens
                    if not output:
                        return
                    png = base64.b64decode(
                        wire.call('Page.captureScreenshot', dict(format='png'), sid)['data']
                    )
                    assert marker.encode() not in png
                    (output / (kind + suffix + '.png')).write_bytes(png)
                    screens += 1

                capture('')
                with covered(lab, page, sid, js):
                    capture('-hidden')
                    assert js('document.hidden')
                wait(lambda: js("!document.querySelector('form').hidden"))
                assert js("!document.querySelector('input').value && !document.querySelector('dl').hidden")
                assert js("document.querySelector('dl').innerText") == context
                assert request.status == 'waiting'
                no_old_edits(js)
                capture('-returned')
                edit_test_marker(lab, sid, js, marker)
                # No second form submission, page navigation or interaction is needed to clear a stopped task.
                assert request.receive('owner', 'cancel') == 'cancelled'
                wait(
                    lambda: js(
                        "document.querySelector('input').value==='' && document.querySelector('form').hidden && document.querySelector('dl').hidden"
                    )
                )
                assert d.origin not in js('document.body.innerText')
                wire.call('Target.closeTarget', dict(targetId=page))
        print(
            json.dumps(
                dict(
                    viewports=3,
                    masked_hints=3,
                    server_cancels=3,
                    undo_redo_checks=3,
                    storage_entries=0,
                    screens=screens,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None)
