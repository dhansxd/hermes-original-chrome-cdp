"""Rehearse interrupted upgrades against two disposable revision roots, never a running scheduler."""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from release_inventory import inventory


def trial(old, current, phase):
    with TemporaryDirectory() as folder:
        home = Path(folder).resolve()
        shutil.copytree(current / 'tests/fixtures/sites/riset', home / 'package')

        def step(code, name, exitcode=0):
            result = subprocess.run(
                [sys.executable, '-I', '-B', '-c', _WORK, str(code.resolve()), name, phase],
                cwd=home,
                env={'HOME': str(home), 'HERMES_HOME': str(home), 'PATH': os.defpath, 'TMPDIR': str(home)},
            )
            assert result.returncode == exitcode, (name, result.returncode)

        step(old, 'init')
        before = inventory(home)
        assert before['paused_bindings'] == 1 and before['launchers'] == before['schedule_references'] == 2
        step(current, phase, 73)
        after = inventory(home)
        assert after['effects']['held'] == int(phase in ('intent', 'performed', 'proof'))
        started = time.monotonic()
        step(old, 'restore')
        took = time.monotonic() - started
        restored = inventory(home)
        for k in set(before) - {'versions', 'effects'}:
            assert before[k] == restored[k], k
        assert after['effects'] == restored['effects']
        assert restored['effects']['total'] == (1 if phase == 'switch' else 2)
        assert restored['missing_launchers'] == 0 and restored['versions'] == 2
        assert (home / 'actions').read_text() in ('A', 'AB')
        assert (home / 'actions').read_text() == (
            'AB' if phase in ('performed', 'proof', 'recorded') else 'A'
        )
        if restored['effects']['held'] and phase != 'intent':
            step(old, 'verify')
            assert inventory(home)['effects']['held'] == 0
        return dict(
            stage=phase,
            restored_ms=round(took * 1000, 1),
            retained=restored['effects'],
            launches=restored['launchers'],
            paused=restored['paused_bindings'],
        )


_WORK = """
import sys,os,json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import site_runner as r
from site_packages import install_site,restore_site
stage=sys.argv[2]
source=Path('package').resolve()
manifest=source/'manifest.json'
jobs=Path('cron/jobs.json')
account='shop'
def install(version):
    manifest.write_text(json.dumps(dict(json.loads(manifest.read_text()),version=version)))
    install_site(lambda _:True,source)

if stage=='init':
    install('1')
    opts=dict(inventory=dict(success=True,device='local',profiles=[dict(id='Default'),dict(id='Other')]),
              url='https://riset.example/riset')
    def select(ids):
        return r.set_automation_profiles('riset','hitung_baru',profiles=ids,accounts={i:account for i in ids},**opts)
    select(['Default','Other'])
    plan=select(['Default'])
    jobs.parent.mkdir()
    jobs.write_text(json.dumps(dict(jobs=[dict(script=plan['active']['Default'],enabled=True),
        dict(script=plan['paused'][0],enabled=False)])))
plan=json.loads(jobs.read_text())['jobs']
current,paused=[Path(i['script']).stem.split('-')[-1] for i in plan]
assert [i['enabled'] for i in plan]==[True,False]
assert not r._automation('riset',paused)
if stage=='restore':
    restore_site(lambda _:True,'riset','1')
if stage not in ('init','restore','verify'):
    install('2')
    if stage=='switch':
        os._exit(73)
version='1' if stage in ('init','restore','verify') else '2'
assert r._automation('riset',current,version)
context=r._Context(None,'riset',current,version)
def effect(event,observe,apply):
    return r._effect('riset',current,version,'mark','record',event,observe,apply)['status']
file=Path('actions')
def forbidden():
    raise AssertionError('replay')
if stage=='init':
    assert context.record_new(['seen'])==1
    assert effect('a',lambda:'verified' if file.exists() else 'ready',lambda:file.write_text('A'))=='verified'
elif stage=='restore':
    assert context.record_new(['seen'])==0
    if stage=='restore' and sys.argv[3]!='switch':
        assert context.record_new(['new'])==0
    assert effect('a',lambda:'ready',forbidden)=='verified'
    import sqlite3
    from site_packages import _sites
    with sqlite3.connect(_sites().parent/'automations.sqlite3') as db:
        count,held=db.execute('SELECT count(*),sum(verified=0) FROM effects').fetchone()
    if count==2:
        assert effect('b',lambda:'ready',forbidden)==('held' if held else 'verified')
        if held:
            assert effect('new',lambda:'ready',forbidden)=='held'
elif stage=='verify':
    # Supply independent late evidence only after recovery; never replay the action.
    assert file.read_text()=='AB'
    assert effect('b',lambda:'verified' if file.read_text()=='AB' else 'ready',forbidden)=='verified'
else:
    assert context.record_new(['seen','new'])==1
    def apply():
        if stage=='intent':
            os._exit(73)
        file.write_text('AB')
        if stage=='performed':
            os._exit(73)
    def observe():
        if file.read_text()=='AB':
            if stage=='proof':
                os._exit(73)
            return 'verified'
        return 'ready'
    assert effect('b',observe,apply)=='verified'
    os._exit(73)
"""

if __name__ == '__main__':
    previous, development = map(Path, sys.argv[1:])
    for boundary in ('switch', 'intent', 'performed', 'proof', 'recorded'):
        print(json.dumps(trial(previous, development, boundary)))
