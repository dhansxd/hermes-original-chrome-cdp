"""Controlled trials inside a temporary Hermes installation. Invoked by live_site_actions."""
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cron.execution_identity import enter_cron_execution, exit_cron_execution
from hermes_cli.plugins import get_plugin_manager
from model_tools import handle_function_call
from tools.registry import discover_builtin_tools
from native_host import Task
from live_site_actions import PRELUDE


COMMON = ('normal', 'before', 'after', 'lost', 'switched', 'duplicate', 'peer')
REPLY = ('manual', 'edited', 'newer', 'answered')
N = 20


def call(task, tool, **args):
    job = {'id': getattr(task, 'job_id', task.id), 'deliver': 'local'}
    context_handle = enter_cron_execution(job, task.id, getattr(task, 'schedule', {}))
    try:
        if tool == 'site_model':
            result = handle_function_call(tool, args, task_id=task.id, session_id=task.id,
                                          turn_id=task.turn_id, tool_call_id=os.urandom(12).hex())
            return json.loads(result) if isinstance(result, str) else result
        return task.call(tool, session='site-observe', **args)
    finally:
        exit_cron_execution(context_handle)


def browser(task, code):
    result = call(task, 'browser_exec', code=PRELUDE + code, timeout_s=60)
    return json.loads(result['output'].split('TRIAL ', 1)[1])


def trial(task, name, kind, prefix, barrier=None):
    ids = [prefix + kind + str(i) for i in range(N)]
    setup = f"""
ids = {ids!r}
name, kind = {name!r}, {kind!r}
"""
    drafts = {}
    if kind == 'model':
        tickets = browser(task, setup + """
pending = []
for target in ids:
    focus(target)
    result = act(name, target)
    assert result['status'] == 'needs_draft', result['status']
    pending.append(result['ticket'])
print('TRIAL', json.dumps(pending))
""")
        for target, ticket in zip(ids, tickets):
            result = call(task, 'site_model', ticket=ticket)
            assert result.get('status') == 'completed', (list(result), result.get('status'), str(result.get('error'))[:140])
            drafts[target] = result['ticket']
    if barrier:
        barrier.wait(timeout=30)
    return browser(task, setup + f"""
drafts, fault = {drafts!r}, {prefix!r}
""" + """
def transport(expr):
    if not expr.endswith(',true)'):
        return js(expr)
    if fault == 'before':
        raise ConnectionError('before dispatch')
    if fault == 'switched':
        js("account.dataset.id='other'")
    if fault == 'duplicate':
        js("e.append(e.querySelector('button').cloneNode(true))")
    result = js(expr)
    if fault == 'after':
        raise ConnectionError('after dispatch')
    return result

outcomes = []
for target in ids:
    focus(target)
    js("window.e=document.getElementById(" + json.dumps(target) + ")")
    if fault == 'manual':
        js("e.querySelector('textarea').value='human'")
    if fault == 'edited':
        js("e.querySelector('textarea').oninput=ev=>ev.target.value='human'")
    if fault == 'newer':
        js("message(e, 'later', 'customer', 'changed')")
    if fault == 'answered':
        js("message(e, 'human', 'shop', 'already answered')")
    args = {} if kind=='accept' else {'text':'fixed'} if kind=='fixed' else {'draft':drafts[target]}
    result = act(name, target, transport, **args)
    if fault == 'normal':
        repeated = act(name, target)
        assert repeated['status'] == ('already_active' if name=='requests' else 'already_replied'), (kind, target, result['status'], repeated['status'])
    if fault == 'switched':
        js("account.dataset.id='shop'")
    if fault in ('manual','edited'):
        assert js("e.querySelector('textarea').value") == 'human', (kind, target, result['status'])
    if fault in ('before','after','lost'):
        assert result['status'] == 'uncertain', (fault, result)
        result = act(name, target, **args)
    outcomes.append(result['status'])
print('TRIAL', json.dumps(outcomes))
""")


def run():
    home = Path(os.environ['HERMES_HOME'])
    assert (home / '.observation-test').is_file()
    discover_builtin_tools()
    get_plugin_manager().discover_and_load()
    first, second = Task(home), Task(home)
    try:
        listing = call(first, 'chrome_profiles', action='list')
        profiles = [p['id'] for p in listing['profiles']]
        assert len(profiles) >= 2, 'Two local Chrome profiles needed for this test'
        for task, profile in zip((first, second), profiles[:2]):
            call(task, 'chrome_profiles', action='select', profile=profile)
        # The first lookup takes a snapshot for the whole task, including both routes.
        browser(first, """
install_site(js, home / 'sosial')
for package in ('requests', 'dm'):
    install_site(js, home / (package + '.json'))
print('TRIAL', 'true')
""")
        for name, kinds in [('requests', ['accept']), ('dm', ['fixed', 'model'])]:
            groups = [(kind, fault) for kind in kinds for fault in COMMON + (REPLY if name == 'dm' else ())]
            for task in (first, second):
                opened = browser(task, f"print('TRIAL',json.dumps(open_list({name!r}, False)))")
                assert opened['status'] in ('baseline', 'ok'), opened
            build = [f"js(\"addCases('{fault}{kind}',{N})\")" for kind, fault in groups]
            build.append(f"print('TRIAL',json.dumps(observe_site(js,None,{name!r},'shop')))")
            for task in (first, second):
                result = browser(task, '\n'.join(build))
                assert result['status'] == 'ok' and result['new'] == (N*len(groups) if task is first else 0), result
            for kind, prefix in groups:
                if prefix == 'peer':
                    barrier = threading.Barrier(2)
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        workers = [pool.submit(trial, t, name, kind, prefix, barrier) for t in (first, second)]
                        both = [f.result() for f in workers]
                    for pair in zip(*both):
                        assert 'verified' in pair and set(pair) <= {'verified','held','already_handled','uncertain'}, pair
                else:
                    outcomes = trial(first, name, kind, prefix)
                    wanted = {'normal': 'verified', 'before': 'uncertain', 'after': 'verified',
                              'lost': 'uncertain', 'switched': 'account_or_route_changed',
                              'duplicate': 'changed_control' if kind == 'accept' else 'changed_before_click',
                              'manual': 'manual_draft', 'edited': 'changed_before_click',
                              'answered': 'already_replied', 'newer': 'unobserved'}
                    assert outcomes == [wanted[prefix]] * N, (kind, prefix, outcomes)
                print('PASS', kind, prefix, N, flush=True)
    finally:
        first.end()
        second.end()


if __name__ == '__main__':
    run()
