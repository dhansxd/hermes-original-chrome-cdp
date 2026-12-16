"""Install the same local extension in unit and native browser tests."""
import json
import shutil
from pathlib import Path


def prepare_social(home, *origins):
    folder = home / 'sosial'
    shutil.copytree(Path(__file__).parent / 'fixtures' / 'sites' / 'sosial', folder, dirs_exist_ok=True)
    path = folder / 'manifest.json'
    manifest = json.loads(path.read_text())
    manifest['origins'] = list(origins)
    path.write_text(json.dumps(manifest))
    return folder


def act_site(js, package, account, target, *, action, **options):
    from site_runner import run_site_step
    return run_site_step(js, 'sosial', action, dict(package=package, account=account, target=target, **options))
