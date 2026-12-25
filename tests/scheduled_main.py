"""Hermes local cron storage and no-agent execution with original launcher, no scheduler service."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run(old):
    if os.environ.get('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable environment required')
    here = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve() / 'host'
        home.mkdir(mode=0o700)
        env = dict(os.environ, HOME=tmp, HERMES_HOME=str(home), BU_NAME='', HERMES_INTERACTIVE='0')

        def step(code, body):
            return subprocess.run(
                [
                    sys.executable,
                    '-I',
                    '-B',
                    '-c',
                    'import sys;sys.path.insert(0,sys.argv[1])\n' + body,
                    str(code.resolve()),
                ],
                cwd=tmp,
                env=env,
                check=True,
                text=True,
                capture_output=True,
                timeout=45,
            ).stdout

        shutil.copytree(here / 'tests/fixtures/sites/riset', home / 'source')
        try:
            step(old, INIT)
            launchers = {f.name: f.read_bytes() for f in (home / 'scripts').glob('*.py')}
            assert len(launchers) == 2
            # Only the disabled binding is exercised. No browser or active scheduler is invoked.
            (home / 'plugins').mkdir(exist_ok=True)
            (home / 'plugins' / 'original-chrome-default').symlink_to(here, target_is_directory=True)
            step(here, CHECK)
            assert launchers == {f.name: f.read_bytes() for f in (home / 'scripts').glob('*.py')}
            print(
                json.dumps(
                    dict(
                        legacy_launchers=2,
                        stored=2,
                        schedule_paused=1,
                        binding_paused=1,
                        selected_profiles=1,
                        noop_status='inactive',
                        agent_calls=0,
                        service_started=False,
                    )
                )
            )
        except subprocess.CalledProcessError as e:
            print(e.stderr[-950:])
            raise RuntimeError('schedule_rehearsal_failed') from None


COMMON = """
from hermes_agent.compat import install
install()
import os,json
from pathlib import Path
from cron import jobs
from site_packages import install_site,restore_site
import site_runner as runner
home=Path(os.environ['HERMES_HOME'])
src=home/'source'
config=src/'manifest.json'
def update(version):
    config.write_text(json.dumps(dict(json.loads(config.read_text()),version=version)))
    install_site(lambda _:True,src)
def select(profiles):
    return runner.set_automation_profiles('riset','hitung_baru',url='https://riset.example/riset',
     inventory=dict(success=True,device='local',profiles=[dict(id=p) for p in ('Default','Other')]),
     profiles=profiles,accounts={p:'project' for p in ('Default','Other')})
"""
INIT = (
    COMMON
    + """
update('1')
select('all')
state=select(['Default'])
ids=[]
for file,paused in [(state['paused'][0],False),(state['active']['Default'],True)]:
    job=jobs.create_job(prompt=None,schedule='every 23h',name='integration',script=file,no_agent=True,
                       paused=paused,deliver='local')
    ids.append(job['id'])
(home/'ids').write_text(json.dumps(ids))
"""
)
CHECK = (
    COMMON
    + """
from cron.scheduler import _run_no_agent_job
ids=json.loads((home/'ids').read_text())
initial=[jobs.get_job(i) for i in ids]
assert len(initial)==2 and len(set(ids))==2
assert initial[1].get('state')=='paused' or initial[1].get('enabled') is False
def check():
    assert len(jobs.list_jobs(include_disabled=True,include_paused=True))==2
    entries=[jobs.get_job(i) for i in ids]
    for old,new in zip(initial,entries):
        for field in ('id','script','schedule','state','enabled','next_run_at','no_agent'):
            assert old.get(field)==new.get(field),field
    script=entries[0]['script']
    key=Path(script).stem.split('-')[-1]
    assert not runner._automation('riset',key)
    assert runner._automation('riset',Path(entries[1]['script']).stem.split('-')[-1])
    success,doc,reply,error=_run_no_agent_job(entries[0],ids[0],'integration',None)
    assert success and not error and 'inactive' in str(doc)+str(reply),str(error)[:180]
check()
update('2')
check()
restore_site(lambda _:True,'riset','1')
check()
for i in ids:
    assert jobs.remove_job(i)
"""
)

if __name__ == '__main__':
    run(Path(sys.argv[1]))
