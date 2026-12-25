"""Check the private surface in real disposable Chrome, outside the agent's relay."""
import json
import secrets
import time

from isolated_chrome import browser
from original_engine.private import Destination, LocalForm, Request


def wait(predicate):
    deadline = time.monotonic() + 4
    while not predicate():
        if time.monotonic() > deadline:
            raise AssertionError('private window did not reach expected state')
        time.sleep(.03)


def run():
    with browser() as lab, lab.task() as session:
        session._start()
        original = set(session.owned_pages)
        d = Destination('owner', 'task', 'default', session.initial_target, 'doc',
                        'https://app.example', 'report', 'test marker')
        for action in ('use', 'cancel', 'close'):
            marker = secrets.token_urlsafe(18)
            request = Request(d, lambda: d, lambda context, value, save: value == marker and not save)
            with LocalForm(request) as form:
                handles = []
                form.open_private(lambda link: handles.append(lab.control.call(
                    'Target.createTarget', dict(url=link,newWindow=True))['targetId']))
                target = handles[0]
                attached = lab.control.call('Target.attachToTarget', dict(targetId=target,flatten=True))
                def js(source):
                    result = lab.control.call('Runtime.evaluate',dict(expression=source,returnByValue=True),
                                              attached['sessionId'])
                    return result.get('result',{}).get('value')
                wait(lambda: js("document.querySelector('form')?.hidden===false"))
                assert js("location.hash==='' && document.querySelector('input').type==='password'")
                assert {t['targetId'] for t in session._inventory()} == original
                # Synthetic value only in this test instrument, never an application tool argument.
                js("document.querySelector('input').value="+json.dumps(marker)+";void(0)")
                if action != 'close':
                    js("document.querySelector('[value="+action+"]').click()")
                    wait(lambda: request.done.is_set())
                    assert js("document.querySelector('input').value==='' && !localStorage.length && !sessionStorage.length")
                lab.control.call('Target.closeTarget', dict(targetId=target))
                wait(lambda: request.done.is_set())
                assert request.status == ('used' if action=='use' else 'cancelled')
        print(json.dumps(dict(used=True,cancelled=True,closed=True,agent_visibility=False)))


if __name__ == '__main__':
    run()
