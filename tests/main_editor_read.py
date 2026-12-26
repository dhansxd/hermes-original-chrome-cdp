"""T15/A17/A19: same step in two installed packages through Main and isolated Chrome."""

import json
import shutil
import sys
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from isolated_chrome import server
from main_channels import Task, call
from main_monitor import run
from overlays_chrome import evaluate


def original_inventory(workspace, examples, packages, js):
    """T14/V19. Parse real selectors in Chrome, without activating any remote origin or step."""
    view = packages.PackageView(workspace)
    legacy = examples / 'threads-navigation.json'
    manifests = [json.loads(p.read_bytes()) for p in sorted(examples.glob('*/manifest.json'))]
    assert {m['id'] for m in manifests} == {'threads', 'youtube', 'tiktok', 'facebook', 'instagram'}
    with view.activate():
        for m in manifests:
            assert packages.install_site(js, examples / m['id'])['enabled']
        assert packages.install_site(js, legacy)['enabled']
        assert len(packages.list_sites()) == 6

    probes = 0
    controls = sum(len(m['controls']) for m in manifests)
    operations = sum(len(m['automations']) for m in manifests)
    assert (controls, operations) == (22, 18)
    for m in manifests:
        name = m['id']
        module = (examples / name / 'automation.py').read_bytes()
        route = m.get('paths', ['/'])[0]
        for origin in m['origins']:
            matches = view.packages(origin, route)
            assert [p for p in matches if p['format'] == 2] == [m]
            if name == 'threads':
                assert [p for p in matches if p['format'] == 1] == [json.loads(legacy.read_bytes())]
            if 'paths' in m:
                assert not view.packages(origin, route + '/unrelated')
            for action in m['automations']:
                identity, source = view.step(origin, route, name, action)
                assert source == module and identity['package'] == name and identity['version'] == m['version']
                probes += 1
    assert probes == 22

    # Narrow a multi-origin installation. Neither its previous snapshot nor a
    # new task can re-use the excluded origin. Only this disposable copy changes.
    youtube = next(m for m in manifests if m['id'] == 'youtube')
    web, studio = youtube['origins']
    view.restore(js, 'youtube', youtube['version'], origins=[studio])
    try:
        view.packages(web, '/')
    except ValueError as exc:
        assert str(exc) == 'Package revoked during task'
    else:
        raise AssertionError('previous task retained the excluded origin')
    new = packages.PackageView(workspace)
    assert not new.packages(web, '/') and new.packages(studio, '/') == [youtube]
    return {'packages': 5, 'legacy': 1, 'controls': controls, 'steps': operations, 'origin_steps': probes}


def inspect_studio(task, jobs, ask, check, js, web, studio):
    """Readiness checks must leave the task usable without ever picking a file."""
    from live_youtube_upload import CHANNEL, ROUTE

    def read(expected, *, account=CHANNEL, origin=studio):
        result = check(origin=origin, account=account)
        code = result.get('status', result.get('error'))
        assert code == expected and task.phase == 'active', (expected, code, task.phase)
        assert result['success'] == (expected == 'verified')
        assert 'test-site-message' not in str(result)
        if expected != 'read_contract_required':
            assert result['route'] == 'automation' and result['package'] == 'youtube'
        if result['success']:
            assert result['evidence'] == 'ready'
        assert js('[files,submits,steps,choices.length,file.files.length,unrelated.files.length]') == [0] * 6

    for origin in (web, studio):
        task.perform('open', url=origin + ROUTE)
        entries = ask('capabilities')['packages']
        assert [p['id'] for p in entries] == ['youtube']
        assert 'periksa_editor' in entries[0]['automations']
        read('read_contract_required', origin=origin)
        jobs.review(task.identity.workspace, origin, ROUTE, 'youtube', 'periksa_editor', 'read')
        if origin == web:
            read('studio_required', origin=web)
    read('verified')
    read('channel_required', account='')
    read('channel_mismatch', account=CHANNEL[:-1] + 'b')
    cases = (
        ('dialog.hidden=true', 'no_dialog', 'dialog.hidden=false'),
        ('dialog.after(dialog.cloneNode(true))', 'ambiguous_editor', 'dialog.nextElementSibling.remove()'),
        ('dialog.ariaBusy="true"', 'editor_occupied', 'dialog.removeAttribute("aria-busy")'),
        ('file.disabled=true', 'picker_unconfirmed', 'file.disabled=false'),
        (
            (
                'window.err=document.createElement("div"); err.className="error-area";'
                'err.textContent="Daily upload limit test-site-message"; dialog.append(err)'
            ),
            'upload_limit',
            'err.remove()',
        ),
        ('err.textContent="test-site-message"; dialog.append(err)', 'upload_error', 'err.remove()'),
    )
    for before, expected, after in cases:
        js(before + ';true')
        read(expected)
        js(after + ';true')
    read('verified')
    assert not task.router.catalog.list(studio)
    return {'ready': 2, 'separate_grants': 2, 'denied': len(cases) + 3, 'file_changes': 0, 'submits': 0}


def exercise(home, provider, lab, post, identity, notices, *, site_tls):
    from live_tiktok_upload import Studio
    from live_youtube_upload import ROUTE, Page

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
        with (
            server(Studio, tls=site_tls) as origin,
            server(Page, tls=site_tls) as web,
            server(Page, tls=site_tls) as studio,
        ):
            task.perform('open', url=origin + path)

            def js(code):
                return evaluate(lab, task, code)

            inventory = original_inventory(home / 'inventory', source.parent, packages, js)
            print(json.dumps({'unchanged_manifests': inventory}))

            # Same origin substitution as live_tiktok_upload. Never touch the repository manifest.
            local = shutil.copytree(source, home / 'tiktok')
            manifest = local / 'manifest.json'
            data = json.loads(manifest.read_bytes())
            assert data['origins'] == ['https://www.tiktok.com'] and data['paths'] == [path]
            data['origins'] = [origin]
            manifest.write_text(json.dumps(data))
            # Both packages must be installed before the task's first catalog snapshot.
            youtube = shutil.copytree(source.parent / 'youtube', home / 'youtube')
            video_manifest = youtube / 'manifest.json'
            spec = json.loads(video_manifest.read_bytes())
            assert spec['origins'] == ['https://www.youtube.com', 'https://studio.youtube.com']
            spec['origins'] = [web, studio]
            video_manifest.write_text(json.dumps(spec))
            with view.activate():
                packages.install_site(js, local)
                packages.install_site(js, youtube)
            name = 'periksa_editor'
            (_, video_source) = view.step(studio, ROUTE, 'youtube', name)
            assert video_source == (source.parent / 'youtube/automation.py').read_bytes()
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
            assert js("""document.body.insertAdjacentHTML('afterbegin','<input id="secret" type=password>');
                         true""")
            hidden = check()
            assert not hidden['success'] and hidden['error'] == 'private_or_verification'
            assert js("document.querySelector('#secret').remove();opens") == 3

            # A local administrator can revoke a step between selection and worker admission.
            dispatch = task.engine._call
            def interrupt(replacement):
                scope('read')
                arrivals = []

                def revoked(operation, **options):
                    if operation == 'installed':
                        scope('revoke')
                        if replacement:
                            scope(replacement)
                        arrivals.append(operation)
                    return dispatch(operation, **options)

                with patch.object(task.engine, '_call', revoked):
                    late = check()
                assert arrivals == ['installed']
                return late['status']

            answers = [interrupt(effect) for effect in (None, 'navigate', 'read')]
            extra = js('opens') - 3
            assert extra == 0 and answers == ['inactive'] * 3, ('late menu opens', extra, answers)
            # A decision or a private field can appear after the router's last page check.
            def covered(html):
                arrivals = []

                def insert(operation, **options):
                    if operation == 'installed':
                        assert js(f"document.body.insertAdjacentHTML('beforeend',{json.dumps(html)});true")
                        arrivals.append(operation)
                    return dispatch(operation, **options)

                with patch.object(task.engine, '_call', insert):
                    held = check()
                assert arrivals == ['installed'] and task.phase == 'active'
                assert js("document.querySelector('#late').remove();menu.hidden")
                assert not held['success']
                return held.get('error') or held['status']

            denied = [
                covered('<div id="late" role="dialog" aria-modal="true"><button>Cookies</button></div>'),
                covered('<input id="late" type="password">'),
            ]
            behind = js('opens') - 3
            assert behind == 0 and denied == ['dialog_pending', 'private_or_verification'], (behind, denied)
            # Only a new call can consume a new grant.
            assert check()['success'] and js('opens') == 4
            scope('revoke')
            assert not check()['success'] and js('opens') == 4
            assert js('[changes,posts,file.files.length,edits,plays]') == [0, 0, 0, 0, 0]
            assert not task.router.catalog.list(origin) and notices.empty()
            scope('read')  # Identical operation name, but no grant for either YouTube origin.
            result = inspect_studio(task, jobs, ask, check, js, web, studio)
            assert notices.empty()
            print(json.dumps({'youtube': result}))
            return {
                'ready': 2,
                'missing_account': 1,
                'wrong_account': 1,
                'busy': 1,
                'different_step_denied': 1,
                'revoked': 1,
                'revoked_in_flight': len(answers),
                'late_menu_opens': extra,
                'late_interruptions': len(denied),
                'opens_behind_interruption': behind,
                'private_denied': 1,
                'file_changes': 0,
                'posts': 0,
                'module_unchanged': True,
            }
    finally:
        client.end()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), turn=exercise, local=True)
