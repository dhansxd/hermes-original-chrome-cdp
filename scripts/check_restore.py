"""Exercise both code pins against one disposable store. Never use an existing store."""
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def check(previous, current):
    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        # Use a new interpreter for every release boundary, as on restart.
        for code, before, after in ((previous, None, '1'), (current, '1', '2'), (previous, '2', '1')):
            subprocess.run([sys.executable, '-I', '-B', '-c', _STEP, str(code.resolve()), before or '', after],
                           check=True, cwd=root, env={'HOME': folder, 'HERMES_HOME': folder,
                                                     'PATH': os.defpath, 'TMPDIR': folder})
        print(json.dumps({'versions_retained': 2, 'active': '1', 'restore': 'verified'}))


_STEP = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from site_packages import install_site, restore_site, site_manifests, _sites
origin = 'https://catalog.example'
def active():
    return [item['version'] for item in site_manifests(origin)]
_, _, before, after = sys.argv
if active() != ([before] if before else []):
    raise RuntimeError('Unexpected active set at startup')
if before == '2':
    restore_site(lambda expr: True, 'check', after)
    if len(list(_sites().glob('check/*/manifest.json'))) != 2:
        raise RuntimeError('Lost versions')
else:
    manifest = dict(format=2, id='check', version=after, origins=[origin],
                    controls={'read': {'selectors':['button']}})
    Path('manifest.json').write_text(json.dumps(manifest))
    install_site(lambda expr: True, Path.cwd())
if active() != [after]:
    raise RuntimeError('Version did not activate')
"""


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Usage: check_restore.py PREVIOUS_CODE CURRENT_CODE')
    check(*map(Path, sys.argv[1:]))
