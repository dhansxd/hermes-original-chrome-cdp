"""T15/A17/A19: bundled TikTok step, real Main dispatcher and Chrome on the existing loopback editor."""

import json
import shutil
import sys
from importlib import import_module
from pathlib import Path

from isolated_chrome import server
from main_channels import Task, call
from main_monitor import run
from overlays_chrome import evaluate


def exercise(home, provider, lab, post, identity, notices, *, site_tls):
    from live_tiktok_upload import Studio

    owner = {'platform': 'telegram', 'chat_id': '42', 'user_id': '42', 'chat_type': 'dm'}
    client = Task(home)

    def ask(action, **fields):
        return call(client, owner, {'action': action, **fields})

    def check(**override):
        return ask('act', intent={**intent, **override})

    try:
        assert ask('inspect')['success']
        (task,) = provider.independent.values()
        view = task.router.view
        assert view.root.resolve().is_relative_to(home.resolve())
        packages = import_module(type(view).__module__)
        jobs = import_module(type(task).__module__.rpartition('.')[0] + '.jobs')
        source = Path(__file__).resolve().parents[1] / 'docs/examples/tiktok'
        path = '/tiktokstudio/upload'
        with server(Studio, tls=site_tls) as origin:
            task.perform('open', url=origin + path)

            def js(code):
                return evaluate(lab, task, code)

            # Same origin substitution as live_tiktok_upload. Never touch the repository manifest.
            local = shutil.copytree(source, home / 'tiktok')
            manifest = local / 'manifest.json'
            data = json.loads(manifest.read_bytes())
            assert data['origins'] == ['https://www.tiktok.com'] and data['paths'] == [path]
            data['origins'] = [origin]
            manifest.write_text(json.dumps(data))
            with view.activate():
                packages.install_site(js, local)
            name = 'periksa_editor'
            package = 'tiktok'
            (_, module) = view.step(origin, path, package, name)
            assert module == (source / 'automation.py').read_bytes()
            assert name in ask('capabilities')['packages'][0]['automations']
            intent = {
                'origin': origin,
                'action': name,
                'label': 'Periksa editor',
                'role': 'button',
                'account': '/@studio',
                'expect': 'ready',
                'effect': 'read',
            }
            assert js("""window.opens=0; avatar.addEventListener('click',()=>{
                if(avatar.getAttribute('aria-expanded')==='true')window.opens++;
            });document.body.insertAdjacentHTML('beforeend','<h1>ready</h1>');true""")

            def scope(effect):
                jobs.review(task.identity.workspace, origin, path, package, name, effect)

            scope('navigate')
            old = check(effect='navigate')
            before = check()
            print(
                json.dumps(
                    {
                        'navigation': old.get('status') or old.get('error'),
                        'inspection': before.get('status') or before.get('error'),
                    }
                )
            )
            assert not old['success'] and not before['success'] and js('opens') == 0
            scope('read')
            missing = check(account='')
            assert missing['status'] == 'account_required' and not missing['success']
            assert js('opens') == 0
            wrong = check(account='/@other')
            assert wrong['status'] == 'account_mismatch' and not wrong['success']
            assert js('opens') == 1
            assert js("form.setAttribute('aria-busy','true');true")
            busy = check()
            assert busy['status'] == 'editor_occupied' and not busy['success']
            assert js("form.removeAttribute('aria-busy');opens") == 2
            result = check()
            assert result['success'] and result['status'] == 'verified'
            assert result['route'] == 'automation' and result['evidence'] == 'ready'
            assert result['package'] == package and result['version'] == data['version']
            assert js('opens') == 3
            assert not check(action='siapkan_video')['success']
            scope('revoke')
            assert not check()['success'] and js('opens') == 3
            assert js('[changes,posts,file.files.length,edits,plays]') == [0, 0, 0, 0, 0]
            assert not task.router.catalog.list(origin) and notices.empty()
            return {
                'ready': 1,
                'missing_account': 1,
                'wrong_account': 1,
                'busy': 1,
                'different_step_denied': 1,
                'revoked': 1,
                'file_changes': 0,
                'posts': 0,
                'module_unchanged': True,
            }
    finally:
        client.end()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), turn=exercise, local=True)
