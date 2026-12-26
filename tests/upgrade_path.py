"""V36: two real Hermes checkouts, same venv and profile, two official Harness releases."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from isolated_chrome import server
from catalog_chrome import Report
from original_engine import distribution


HOSTS = {
    'release': (
        '4f19896848cf7d09d934ec99c12f1c2e6c7de6ec',
        'ba7950d088fc0ec4f1dc7d89748c63908cdda56157103d189dfcab6b7678fbe1',
    ),
    'main-frozen': (
        'd790f951673bc420ee17a1b6800f20334223b5e2',
        '69a10b5d6bb6471c386ea6d13718b8ecf335a6501f836290c0a0cce7c2a4d0fd',
    ),
}
HOST_LOCK = '82157d14896c0cbef8887584ad78fc2972513415ea4abfb7d3c5778e9714e695'
OLD = dict(
    name='browser_harness-0.1.15-py3-none-any.whl',
    size=154972,
    url='https://files.pythonhosted.org/packages/a6/f4/c9a43db589c78f667e3d858289f8bc2397cf420736c26963c318d12e1de4/browser_harness-0.1.15-py3-none-any.whl',
    sha256='a0d7e2913101278abe6cd7b416d6c84b3d9dd8d65dbb37cc9e7cd23af38d9b5e',
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(work, archives):
    for tag, (pin, digest) in HOSTS.items():
        source = archives / tag
        assert source.with_suffix('.pin').read_text().strip() == pin
        assert sha(source / 'uv.lock') == HOST_LOCK and sha(source / 'agent/agent_init.py') == digest
        assert not any(path.is_symlink() for path in source.rglob('*'))
        shutil.copytree(
            source,
            work / tag,
            symlinks=True,
            ignore=shutil.ignore_patterns('__pycache__', '.pytest*', '.git', '.venv', '*.egg-info'),
        )
    # Build two isolated copies of the same plugin differing only in the engine lock.
    repo = Path(__file__).resolve().parents[1]
    for name in subprocess.check_output(['git', 'ls-files', '-z'], cwd=repo, text=True).split('\0'):
        if not name or name.startswith(('tests/', 'docs/')):
            continue
        source = repo / name
        assert source.resolve().is_relative_to(repo) and not source.is_symlink()
        dest = work / 'plugin' / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
    wheels = work / 'wheels'
    wheels.mkdir()
    for _, wheel in distribution._artifacts():
        distribution._download(wheel, wheels, None)
    distribution._download(OLD, wheels, None)
    current = distribution.LOCK.read_bytes()
    records = json.loads(current)
    engine = next(x for x in records if x['package'] == 'browser-harness')
    assert engine['version'] == '0.1.16' and engine['license'] == 'MIT'
    engine.update(version='0.1.15', files=[OLD])
    return {'0.1.15': (json.dumps(records, indent=2) + '\n').encode(), '0.1.16': current}


def run(archives, uv, cache):
    if (
        not __debug__
        or sys.platform != 'darwin'
        or 'HERMES_HOME' in os.environ
        or os.environ.get('OC_DISPOSABLE_TEST') != 'yes'
        or not cache.is_dir()
        or cache.is_symlink()
    ):
        raise RuntimeError('Use isolated lab with a prepared uv cache')
    with TemporaryDirectory(prefix='oc-upgrade-', dir='/tmp') as tmp:
        work = Path(tmp).resolve()
        locks = prepare(work, archives)
        host = work / 'venv'
        py = host / 'bin/python'
        home = work / 'home'
        scratch = work / 'tmp'
        home.mkdir()
        scratch.mkdir()
        env = dict(
            HOME=str(home),
            TMPDIR=str(scratch),
            PATH=os.defpath,
            LANG='en_US.UTF-8',
            PYTHONNOUSERSITE='1',
            PYTHONDONTWRITEBYTECODE='1',
            UV_PROJECT_ENVIRONMENT=str(host),
            UV_CACHE_DIR=str(cache),
            UV_PYTHON_DOWNLOADS='never',
            UV_OFFLINE='1',
            DO_NOT_TRACK='1',
            ANONYMIZED_TELEMETRY='false',
            OC_DISPOSABLE_TEST='yes',
            HERMES_HOME=str(work / 'bootstrap'),
        )
        active = None
        slots = {}
        steady = None
        emissions = 0
        v1, v2 = '0.1.15', '0.1.16'
        h1, h2 = 'release', 'main-frozen'
        stages = [
            (h1, v1, 'install', 'A'),
            (h2, v1, 'status', 'A'),  # host only
            (h1, v1, 'status', 'A'),
            (h1, v2, 'install', 'B'),  # engine only
            (h2, v2, 'status', 'B'),  # engine -> host
            (h2, v2, 'rebuild', 'C'),
            (h2, v1, 'rollback', 'A'),
            (h1, v1, 'status', 'A'),  # both back
            (h2, v1, 'status', 'A'),
            (h2, v2, 'rollback', 'C'),  # host -> engine
            (h2, v2, 'repair', 'D'),  # installed dependency lost
            (h2, v1, 'rollback', 'A'),
            (h2, v2, 'rollback', 'D'),
        ]
        with server(Report) as url:
            for n, (tag, version, action, slot) in enumerate(stages):
                if tag != active:
                    subprocess.run(
                        [
                            uv,
                            'sync',
                            '--project',
                            work / tag,
                            '--frozen',
                            '--offline',
                            '--no-dev',
                            '--extra',
                            'telegram',
                            '--link-mode',
                            'copy',
                            '--python',
                            sys._base_executable,
                        ],
                        env=env,
                        cwd=work,
                        check=True,
                        timeout=180,
                    )
                    active = tag
                lock = work / 'plugin/original_engine/wheels.json'
                lock.write_bytes(locks[version])
                proc = subprocess.run(
                    [
                        py,
                        '-B',
                        Path(__file__).with_name('upgrade_probe.py').resolve(),
                        work,
                        tag,
                        version,
                        action,
                        url,
                        'first' if not n else 'resume',
                    ],
                    env=env,
                    cwd=work,
                    text=True,
                    stdout=subprocess.PIPE,
                    timeout=230,
                    check=True,
                )
                row = json.loads(next(s[4:] for s in proc.stdout.splitlines() if s.startswith('V36 ')))
                assert row['host_source'] == HOSTS[tag][1]
                if slot not in slots:
                    assert row['slot'] not in slots.values()
                    slots[slot] = row['slot']
                assert slots[slot] == row['slot']
                if not n:
                    steady = row['inodes']
                assert row['inodes'] == steady
                emissions += row['emissions']
                print(n + 1, tag, version, action, slot, row['route'], flush=True)
        assert len(slots) == 4 and emissions == 1
        print(
            json.dumps(
                dict(
                    hosts=2,
                    engines=2,
                    stages=len(stages),
                    reused_state=len(stages) - 1,
                    slots=len(slots),
                    held_replays=0,
                    orphan_processes=0,
                )
            )
        )


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for arg in ('archives', 'uv', 'cache'):
        parser.add_argument(arg, type=lambda s: Path(s).resolve(strict=True))
    run(**vars(parser.parse_args()))
