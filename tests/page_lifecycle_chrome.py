"""V09: Chrome's own freeze/discard controls, exclusively in a disposable Chrome instance."""

import json
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from isolated_chrome import browser, server
from original_engine.task import Task, Identity
from original_engine.harness import EngineError
from original_engine.distribution import Distribution
from original_engine.private_session import private_page


def until(check):
    end = time.monotonic() + 7
    while time.monotonic() < end:
        if check():
            return
        time.sleep(0.08)
    raise AssertionError('expected Chrome lifecycle transition did not occur')


def run(runtime):
    if 'HERMES_HOME' in os.environ or os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('requires standalone disposable home')
    with TemporaryDirectory() as folder, browser() as lab, server() as url:
        wire = lab.control
        personal = lab.pages()

        def attach(target):
            return wire.call('Target.attachToTarget', dict(targetId=target, flatten=True))['sessionId']

        with lab.task() as relay:
            who = Identity(Path(folder), 'owner', 'test', 'local', 'Default')
            task = Task(who, Distribution(runtime).python(), relay)
            try:
                page = task.perform('open', url=url)
                target = page['target']
                assert task.hold('parked')
                viewer = wire.call('Target.createTarget', dict(url='chrome://discards'))['targetId']
                view = attach(viewer)

                def inspect(expr):
                    query = (
                        """(()=>{const all=[];function walk(node){
                    for(const n of node.querySelectorAll('*')){all.push(n);if(n.shadowRoot)walk(n.shadowRoot)}}
                    walk(document);return """
                        + expr
                        + '})()'
                    )
                    result = wire.call('Runtime.evaluate', dict(expression=query, returnByValue=True), view)
                    return result['result'].get('value')

                until(
                    lambda: inspect(
                        "document.readyState==='complete' && ['discards','debug-webuis-disabled'].includes(location.hostname)"
                    )
                )
                if inspect('location.hostname') == 'debug-webuis-disabled':
                    # Chrome stores this developer-UI setting only in the throwaway user data directory.
                    wire.call('Page.navigate', dict(url='chrome://chrome-urls'), view)
                    button = "all.find(n=>n.tagName==='CR-BUTTON'&&n.innerText==='Enable internal debugging pages')"
                    until(lambda: inspect("location.hostname==='chrome-urls' && !!" + button))
                    inspect(button + '.click()')
                    until(lambda: inspect('!(' + button + ')'))
                    wire.call('Page.navigate', dict(url='chrome://discards'), view)

                def row(expr):
                    return inspect(
                        """(()=>{const rows=all.filter(n=>n.tagName==='TR'&&n.cells[3]?.innerText.trim()==="""
                        + json.dumps(url.rstrip('/') + '/')
                        + """&&n.cells[2]?.innerText.trim()==='Local report');
                        if(rows.length!==1 || location.hostname!=='discards')return null;
                        const row=rows[0];return """
                        + expr
                        + '})()'
                    )

                def press(label):
                    assert label in ('Load', 'Freeze', 'Urgent Discard')
                    command = (
                        """[...row.querySelectorAll('td.actions-cell div:not([disabled])')].filter(n=>n.innerText.trim()==="""
                        + json.dumps('[' + label + ']')
                        + ')'
                    )
                    until(lambda: row(command + '.length') == 1)
                    assert row(command + '.map(n=>n.click()).length') == 1

                def state():
                    return row('row.cells[6].innerText.trim()') or ''

                until(lambda: state() == 'hidden')
                press('Freeze')
                until(lambda: state() == 'frozen')
                assert not task.resume('other', 'parked')
                assert not task.resume('owner', 'parked')
                assert task.phase == 'parked' and target in lab.pages() and state() == 'frozen'
                # Explicit action from the test controller, never an automatic activation by the plugin.
                wire.call('Target.activateTarget', dict(targetId=target))
                until(lambda: state() == 'active')
                assert task.resume('owner', 'parked') and task.perform('inspect') == page
                # A live debugger can prevent discard. Retire the executor through its normal lifecycle.
                with private_page(task):
                    pass
                assert task.engine.proc is None and not relay.clients
                assert task.hold('waiting', ttl=40)
                wire.call('Target.activateTarget', dict(targetId=viewer))
                until(lambda: state() == 'hidden')
                press('Urgent Discard')
                until(lambda: state().startswith('discarded') and target not in lab.pages())
                press('Load')
                until(lambda: state() == 'hidden')
                (new,) = [
                    p['targetId']
                    for p in wire.call('Target.getTargets')['targetInfos']
                    if p.get('url') == url.rstrip('/') + '/'
                ]
                assert new != target and new not in relay.owned
                wire.call('Target.activateTarget', dict(targetId=new))
                sid = attach(new)
                assert wire.call(
                    'Runtime.evaluate', dict(expression='document.wasDiscarded', returnByValue=True), sid
                )['result']['value']
                try:
                    resumed = task.resume('owner', 'waiting')
                except EngineError as exc:
                    assert str(exc) == 'target_lost'
                else:
                    assert not resumed
                assert task.phase == 'waiting' and task.engine.target == target and new not in relay.owned
            finally:
                task.stop()
        assert task.phase == 'stopped' and not task.resume('owner', 'waiting')
        assert lab.pages() == personal | {viewer, new}
        print(
            json.dumps(
                dict(
                    frozen_held=True,
                    same_target_thawed=True,
                    discarded=True,
                    replacement_rejected=True,
                    unrelated_preserved=True,
                    stopped=True,
                )
            )
        )


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
