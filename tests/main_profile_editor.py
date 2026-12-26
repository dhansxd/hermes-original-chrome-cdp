"""V11/V13/A17: original two-tab profile and editor check on HTTPS loopback, no upload."""

import json
import shutil
import sys
from importlib import import_module
from pathlib import Path

from isolated_chrome import Handler, server
from main_channels import Task, call, wait
from main_monitor import run
from reading_chrome import tab

PROFILE = '/profile.php?id=42'
ROUTE = '/reels/create'


class Editor(Handler):
    def do_GET(self):
        from live_facebook_upload import PAGE

        if self.path == ROUTE:
            body = PAGE
        elif self.path == PROFILE:
            body = '<a href="/profile.php?id=42" aria-label="Edit profil">Edit</a>'
        else:
            return self.send_error(404)
        data = body.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def exercise(home, provider, lab, post, identity, notices, *, site_tls):
    route = {'platform': 'telegram', 'chat_id': '42', 'user_id': '42', 'chat_type': 'dm'}
    client = Task(home)

    def ask(action, **fields):
        return call(client, route, {'action': action, **fields})

    with server(Editor, tls=site_tls) as site, server(Editor, tls=site_tls) as other:
        try:
            assert ask('inspect')['success']
            (task,) = provider.independent.values()
            view = task.router.view
            assert view.root.resolve().is_relative_to(home.resolve())
            packages = import_module(type(view).__module__)
            jobs = import_module(type(task).__module__.rpartition('.')[0] + '.jobs')
            profile = task.perform('open', url=site + PROFILE)['target']
            foreign = task.perform('new_tab', url=other + PROFILE)['target']
            editor = task.perform('new_tab', url=site + ROUTE)['target']
            peer = ask('inspect', session='other')['target']
            assert len({profile, foreign, editor, peer}) == 4 and peer not in task._tabs
            account_js, js = tab(lab, profile), tab(lab, editor)
            source = Path(__file__).resolve().parents[1] / 'docs/examples/facebook'
            local = shutil.copytree(source, home / 'facebook')
            manifest = local / 'manifest.json'
            data = json.loads(manifest.read_bytes())
            assert data['origins'] == ['https://web.facebook.com', 'https://www.facebook.com']
            data['origins'] = [site]
            manifest.write_text(json.dumps(data))
            with view.activate():
                packages.install_site(js, local)
            action = 'periksa_editor'
            _, module = view.step(site, ROUTE, 'facebook', action)
            assert module == (source / 'automation.py').read_bytes()
            assert action in ask('capabilities')['packages'][0]['automations']
            values = {
                'origin': site, 'action': action, 'label': 'Periksa editor', 'account': PROFILE,
                'name': 'Test Studio', 'profile_target': profile, 'effect': 'read', 'expect': 'ready',
            }
            assert js("""window.opens=0; menu.addEventListener('click',()=>{
                if(menu.getAttribute('aria-expanded')==='true')window.opens++;
            });true""")
            jobs.review(task.identity.workspace, site, ROUTE, 'facebook', action, 'read')

            def check(expected, opens, **changes):
                reply = ask('act', intent={**values, **changes})
                observed = reply.get('status') or reply.get('error')
                assert observed == expected, (expected, observed)
                assert reply['success'] == (expected == 'verified') and task.phase == 'active'
                if expected == 'verified':
                    assert reply['evidence'] == 'ready' and reply['route'] == 'automation'
                assert not any(item in str(reply) for item in (profile, peer, PROFILE, 'Test Studio'))
                assert task.engine.target == editor and js('profile.hidden && menu.ariaExpanded==="false"')
                assert js('[opens,changes,posts,picker.files.length,decoy.files.length]') == [opens, 0, 0, 0, 0]

            check('verified', 1)
            check('account_mismatch', 1, account='/profile.php?id=43')
            account_js('history.replaceState(null, "", "/profile.php?id=43");true')
            check('account_mismatch', 1)
            account_js('history.replaceState(null, "", "/profile.php?id=42");true')
            check('account_mismatch', 2, name='Different Studio')
            for target in (peer, foreign, editor):
                check('profile_target_unavailable', 2, profile_target=target)
            for html in ('<input type=password>', '<dialog open>Blocked</dialog>'):
                account_js(f"document.body.insertAdjacentHTML('beforeend', {json.dumps(html)});true")
                check('inactive', 2)
                account_js('document.body.lastElementChild.remove();true')
            js('editor.insertAdjacentHTML("beforeend","<input type=checkbox checked>Instagram");true')
            check('extra_destination', 3)
            js('editor.lastElementChild.remove();true')
            check('verified', 4)
            jobs.review(task.identity.workspace, site, ROUTE, 'facebook', action, 'revoke')
            check('read_contract_required', 4)
            jobs.review(task.identity.workspace, site, ROUTE, 'facebook', action, 'read')
            assert profile in task.engine.relay.owned_pages
            assert lab.control.call('Target.closeTarget', {'targetId': profile})['success']
            wait(lambda: profile not in task.engine.relay.owned_pages)
            check('profile_target_unavailable', 4)
            assert ask('inspect', session='other')['target'] == peer and notices.empty()
            assert not task.router.catalog.list(site)
            return {
                'ready': 2,
                'wrong_account': 3,
                'unavailable': 4,
                'blocked_profile': 2,
                'extra_destination': 1,
                'revoked': 1,
                'selections': 0,
                'posts': 0,
                'peer_intact': True,
            }
        finally:
            client.end()


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), turn=exercise, local=True)
