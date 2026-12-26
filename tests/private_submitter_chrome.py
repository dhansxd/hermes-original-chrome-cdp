"""V26/V27/V30/V35. Check the effective submitter on a disposable HTTPS form."""

import json
import secrets
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from channel_audit import file_scan
from isolated_chrome import Handler, browser, server
from private_chrome import local_tls
from original_engine.distribution import Distribution
from original_engine.harness import EngineError
from original_engine.private_session import prompt
from original_engine.task import Identity, Task


# Controls may be outside the form. No listener in this test ever submits data:
# Chrome raises a real SubmitEvent but the page cancels it before navigation.
BUTTON = '<button form="entry" id="go">Continue</button>'
ALTERNATE = BUTTON.replace('id=', 'formmethod="POST" formaction="/verify" id=')
FIELDS = {
    'login': 'type="password" autocomplete="current-password"',
    'signup': 'type="password" autocomplete="new-password"',
    'verification': 'type="text" autocomplete="one-time-code"',
}
CASES = {
    # HTML, change while the private prompt is open, expected point of completion.
    'post': (BUTTON, '', 'filled'),
    'declared': (ALTERNATE, '', 'filled'),
    'rendered': (ALTERNATE, "go.replaceWith(go.cloneNode(true))", 'filled'),
    'other_form': (BUTTON + '<button form="other" formmethod="get">Find</button>', '', 'filled'),
    'not_submit': (BUTTON + '<button form="entry" type="button" formmethod="get">Show</button>', '', 'filled'),
    'get': (BUTTON.replace('id=', 'formmethod="get" id='), '', 'before_prompt'),
    'invalid_method': ('<input id="go" form="entry" type="submit" formmethod="invalid">', '', 'before_prompt'),
    'foreign_image': ('<input id="go" form="entry" type="image" formaction="https://127.0.0.1:0/">',
                      '', 'before_prompt'),
    'late_get': (BUTTON, "go.formMethod='get'", 'destination_changed'),
    'late_path': (BUTTON, "go.formAction='/another'", 'destination_changed'),
    'late_foreign': (BUTTON, "go.formAction='https://127.0.0.1:0/'", 'destination_changed'),
    'late_same': (BUTTON, "go.formMethod='post';go.formAction='/check'", 'filled'),
    'late_remove': (ALTERNATE, "go.removeAttribute('formaction')", 'destination_changed'),
    'late_switch': (BUTTON + ALTERNATE.replace('id="go"', 'id="alt"'),
                    "go.formAction='/verify'", 'destination_changed'),
    'at_dispatch': (BUTTON, "go.formMethod='get'", 'unconfirmed'),
}


class Form(Handler):
    def do_GET(self):
        purpose, _, case = self.path.lstrip('/').partition('/')
        if purpose not in FIELDS or case not in CASES:
            return self.send_error(404)
        body = f"""<!doctype html><meta http-equiv="Content-Security-Policy" content="form-action 'none'">
          <form id="entry" method="post" action="/check">
          <input autocomplete="username" value="Example">
          <input {FIELDS[purpose]} aria-label="Private" name="entry"></form>
          <form id="other"></form>{CASES[case][0]}
          <script>
          const form=document.getElementById('entry'),button=()=>document.getElementById('go');
          window.counts={{inputs:0, submits:0, withField:0}};
          form.onsubmit=e=>{{
            e.preventDefault();
            if(e.submitter===button())counts.submits++;
            if(new FormData(form).has('entry'))counts.withField++;
          }};
          form.oninput=()=>{{counts.inputs++;form.requestSubmit(button())}};
          </script>""".encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def exercise(task, origin, case, purpose, marker):
    _, mutation, expected = CASES[case]
    relay = task.engine.relay
    task.perform('open', url=origin + '/' + purpose + '/' + case)
    spec = dict(origin=origin, purpose=purpose, kind='otp' if purpose == 'verification' else 'password',
                account='Example', field='Private')
    responses = []

    def js(source):
        assert relay.private_phase and relay.private_observer and not relay.clients
        reply = relay.wire.call('Runtime.evaluate', dict(expression=source, returnByValue=True),
                                relay.private_observer)
        assert 'exceptionDetails' not in reply
        return reply['result']['value']

    def present(request):
        def change():
            assert js("(()=>{const go=document.getElementById('go');" + mutation + ";return true})()")

        if case == 'at_dispatch':
            check = relay.check_device
            changed = []

            def delayed():
                check()
                if task._private_binding and not changed:
                    change()
                    changed.append(True)

            with patch.object(relay, 'check_device', delayed):
                outcome = request.receive('owner', 'use', marker)
            assert changed == [True]
        else:
            if mutation:
                change()
            outcome = request.receive('owner', 'use', marker)
        assert request.receive('owner', 'use', marker) == 'inactive'
        counts = js('window.counts')
        assert counts['inputs'] == counts['submits'] == counts['withField'] == int(outcome == 'used')
        assert js("!!document.querySelector('input[name=entry]').value.length") is (outcome == 'used')
        responses.append(outcome)

    try:
        result = prompt(task, 'owner', spec, present)
    except EngineError as error:
        assert not responses and str(error) == 'private_field_unavailable'
        actual = 'before_prompt'
    else:
        assert marker not in json.dumps(result) and result['storage'] == 'not_requested'
        assert len(responses) == 1 and result['site_result'] == 'not_verified'
        actual = result['status']
        assert actual == ('filled' if responses == ['used'] else responses[0])
    if actual != expected:
        print(json.dumps(dict(purpose=purpose, case=case, expected=expected, actual=actual)), flush=True)
    return actual == expected


def run(runtime):
    python = Distribution(runtime).python()
    markers = set()
    scans = []

    def closed(home):
        report = file_scan((home, Path(space)), markers)
        assert report['files_checked'] and not report['unreadable_files']
        scans.append(report['files_checked'])

    with (TemporaryDirectory() as space, local_tls() as (tls, pin),
          browser(local_cert_pin=pin, after_close=closed, graceful=True) as lab, server(Form, tls=tls) as origin):
        results = []
        for purpose in FIELDS:
            for case in CASES:
                with lab.task() as relay:
                    task = Task(Identity(Path(space), 'owner', purpose + case, 'local', 'Default'), python, relay)
                    try:
                        marker = secrets.token_urlsafe(20)
                        markers.add(marker)
                        results.append(exercise(task, origin, case, purpose, marker))
                    finally:
                        task.stop()
    assert len(scans) == 1 and len(markers) == len(results) == 45
    print(json.dumps(dict(cases=len(results), passed=sum(results), failed=results.count(False), files=scans[0])))
    assert all(results)


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
