"""Repeated local comment and publishing trials in the disposable Hermes host."""
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from hermes_cli.plugins import get_plugin_manager
from native_host import Task
from site_action_trials import browser, call, COMMON, N
from tools.registry import discover_builtin_tools


BOTH = COMMON + ('manual', 'edited', 'newer', 'wrong')
COMMENTS = BOTH + ('answered', 'deleted', 'top')
POSTS = BOTH + ('missed', 'expired', 'future', 'first', 'offset', 'later')


def trial(task, kind, fault, barrier=None):
    prefix = 'first' if fault in ('offset', 'later') else fault
    ids = [prefix + kind + str(i) for i in range(N)]
    setup = f"""
ids, kind, fault = {ids!r}, {kind!r}, {fault!r}
""" + """
def apply(target, execute=js, **args):
    if kind == 'post':
        return act_site(execute, 'post', 'shop', target, action='publish', **args)
    return act_site(execute, 'comment', 'shop', target, action='comment', post_id='p', **args)
"""
    drafts = {}
    if kind == 'model':
        tickets = browser(task, setup + """
pending = []
for target in ids:
    focus(target)
    result = apply(target)
    assert result['status']=='needs_draft', result['status']
    pending.append(result['ticket'])
print('TRIAL',json.dumps(pending))
""")
        for target, ticket in zip(ids, tickets):
            result = call(task, 'site_model', ticket=ticket)
            assert result['status'] == 'completed', result['status']
            drafts[target] = result['ticket']
    if barrier:
        barrier.wait(timeout=30)
    return browser(task, setup + f"drafts = {drafts!r}\n" + """
def transport(expr):
    if not expr.endswith(',true)'):
        return js(expr)
    if fault == 'before':
        raise ConnectionError('before dispatch')
    if fault == 'switched':
        js("account.dataset.id='other'")
    if fault == 'duplicate':
        js("e.append(e.querySelector('button').cloneNode(true))")
    if fault == 'deleted':
        js("e.remove()")
    if fault == 'newer':
        js("post ? main.prepend(row(crypto.randomUUID(),'other','changed')) : e.append(row('later','peer','changed',e.id))")
    result = js(expr)
    if fault == 'after':
        raise ConnectionError('after dispatch')
    return result

outcomes = []
for target in ids:
    focus(target)
    if fault == 'manual':
        js("e.querySelector('textarea').value='human'")
    if fault == 'edited':
        js("e.querySelector('textarea').oninput=ev=>ev.target.value='human'")
    if fault == 'expired':
        js("window.savedNow=Date.now;e.querySelector('textarea').oninput=()=>Date.now=()=>savedNow()+90000")
    if fault == 'answered':
        js("e.append(row('human','shop','already answered',e.id))")
    args = {'draft':drafts[target]} if kind=='model' else {'text':'fixed'}
    result = apply(target, transport, **args)
    if fault == 'expired':
        js("Date.now=savedNow;e.querySelector('textarea').oninput=null")
        assert result['status']=='missed', result
        assert js("e.querySelector('textarea').value") == ''
    if fault == 'normal':
        repeated = apply(target, text='fixed')
        assert repeated['status'] == ('already_handled' if kind=='post' else 'already_replied')
    if fault == 'switched':
        js("account.dataset.id='shop'")
    if fault in ('manual','edited'):
        assert js("e.querySelector('textarea').value") == 'human'
        js("e.querySelector('textarea').value='';e.querySelector('textarea').oninput=null")
    if fault == 'duplicate':
        js("e.querySelectorAll('button')[1].remove()")
    if fault in ('before','after','lost','wrong','top'):
        assert result['status'] == 'uncertain', (fault, result)
        result = apply(target, **args)
    outcomes.append(result['status'])
print('TRIAL',json.dumps(outcomes))
""")


def run():
    home = Path(os.environ['HERMES_HOME'])
    assert (home / '.observation-test').is_file()
    discover_builtin_tools()
    get_plugin_manager().discover_and_load()
    first, second = Task(home), Task(home)
    try:
        profiles = call(first, 'chrome_profiles', action='list')['profiles']
        assert len(profiles) >= 2
        for task, profile in zip((first, second), profiles[:2]):
            call(task, 'chrome_profiles', action='select', profile=profile['id'])
        browser(first, """
install_site(js, home / 'sosial')
for name in ('requests','dm','post','comment'):
    install_site(js, home / (name+'.json'))
print('TRIAL','true')
""")
        for name, kinds, faults in [('comment', ('fixed','model'), COMMENTS), ('post', ('post',), POSTS)]:
            groups = [(kind, fault) for kind in kinds for fault in faults]
            for task in (first, second):
                opened = browser(task, f"print('TRIAL',json.dumps(open_list({name!r}, False)))")
                assert opened['status'] == ('baseline' if task is first else 'ok'), opened
            if name == 'comment':
                build = [f"js(\"addCases('{fault}{kind}',{N})\")" for kind, fault in groups]
                build.append("print('TRIAL',json.dumps(observe_site(js,None,'comment','shop')))")
                for task in (first, second):
                    result = browser(task, '\n'.join(build))
                    expected = N*(len(groups)+len(kinds)) if task is first else 0
                    assert result['status']=='ok' and result['new']==expected, result
            base = datetime.now(timezone.utc) - timedelta(seconds=10)
            for kind, fault in groups:
                when = {'missed': base-timedelta(minutes=5), 'future': base+timedelta(minutes=5),
                        'offset': base.astimezone(timezone(timedelta(hours=7))),
                        'later': base+timedelta(seconds=1)}.get(fault, base)
                for task in (first, second):
                    task.schedule = {'scheduled_instant': when.isoformat()}
                if fault == 'peer':
                    barrier = threading.Barrier(2)
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        workers = [pool.submit(trial, t, kind, fault, barrier) for t in (first, second)]
                        both = [f.result() for f in workers]
                    for pair in zip(*both):
                        assert 'verified' in pair and set(pair) <= {'verified','held','already_handled','uncertain'}, pair
                else:
                    outcomes = trial(first, kind, fault)
                    wanted = {'normal': 'verified', 'before': 'uncertain', 'after': 'verified',
                              'lost': 'uncertain', 'switched': 'account_or_route_changed',
                              'duplicate': 'changed_before_click', 'manual': 'manual_draft',
                              'edited': 'changed_before_click', 'answered': 'already_replied',
                              'newer': 'stale_draft', 'wrong': 'uncertain', 'deleted': 'missing_comment',
                              'top': 'uncertain', 'missed': 'missed', 'expired': 'missed', 'future': 'not_due',
                              'first': 'verified', 'offset': 'already_handled', 'later': 'verified'}
                    assert outcomes == [wanted[fault]]*N, (kind, fault, outcomes)
                print('PASS', kind, fault, N, flush=True)
    finally:
        first.end()
        second.end()


def history_trials():
    home = Path(os.environ['HERMES_HOME'])
    assert (home / '.observation-test').is_file()
    discover_builtin_tools()
    get_plugin_manager().discover_and_load()
    slot = {'scheduled_instant': datetime.now(timezone.utc).isoformat()}

    def session(code, job='one'):
        task = Task(home)
        task.job_id, task.schedule = job, slot
        try:
            results = browser(task, """
from site_packages import disable_site
def update(name, version, package=None):
    source = json.loads((home / (name+'.json')).read_text())
    source.update(version=version, id=package or name, origins=[origin])
    file = home / 'update.json'
    file.write_text(json.dumps(source))
    install_site(js, file)
def publish(package='post'):
    focus('case')
    return act_site(js, package, 'shop', 'plan', action='publish', text='fixed')['status']
""" + code + "\nprint('TRIAL',json.dumps(out))")
            print('HISTORY', json.dumps(results), flush=True)
        finally:
            task.end()

    session("""
install_site(js, home / 'sosial')
for name in ('post','comment'):
    install_site(js, home / (name+'.json'))
assert open_list('post', False)['status']=='baseline'
out = [publish(), publish()]
assert open_list('comment', False)['status']=='baseline'
js("addCases('case',1)")
out.append(observe_site(js,None,'comment','shop')['new'])
""")
    session("""
update('post', '2')
visit_list('post')
out = [publish()]
""")
    session("""
disable_site('post')
update('post', '2', 'copy')
visit_list('post')
observe_site(js,None,'copy','shop',start=True)
out = [publish('copy')]
disable_site('copy')
""")
    moved = """
origin = (home / 'origin-b').read_text()
for name in ('post','comment'):
    update(name, '3')
visit_list('post')
out = [publish(), observe_site(js,None,'post','shop',start=True)['status'], publish()]
visit_list('comment')
js("addCases('case',1)")
focus('case0')
out.append(observe_site(js,None,'comment','shop',start=True)['status'])
out.append(act_site(js,'comment','shop','case0',post_id='p',action='comment',text='fixed')['status'])
"""
    session(moved)
    session(moved, job='two')


def disable_trials():
    home = Path(os.environ['HERMES_HOME'])
    assert (home / '.observation-test').is_file()
    discover_builtin_tools()
    get_plugin_manager().discover_and_load()
    task = Task(home)
    try:
        task.schedule = {'scheduled_instant': datetime.now(timezone.utc).isoformat()}
        browser(task, """
from site_packages import disable_site, restore_site
names = ('requests','dm','post','comment')
install_site(js, home / 'sosial')
for name in names:
    install_site(js, home / (name+'.json'))
for name in names:
    assert open_list(name, False)['status']=='baseline'
    for disabled in names:
        target = disabled+'0'
        if name != 'post':
            js("addCases("+json.dumps(disabled)+",1)")
            scan = observe_site(js,None,name,'shop')
            assert scan['status']=='ok' and scan['new']==1, (name,disabled,scan)
        focus(target)
        disable_site(disabled)
        if name == 'requests':
            result = act(name,target)
        elif name == 'dm':
            result = act(name,target,text='fixed')
        elif name == 'post':
            result = act_site(js,name,'shop',target,action='publish',text='fixed')
        else:
            result = act_site(js,name,'shop',target,action='comment',post_id='p',text='fixed')
        assert result['status']==('no_package' if disabled==name else 'verified'), (disabled,name,result)
        restore_site(js,disabled,'1')
print('TRIAL','true')
""")
    finally:
        task.end()
