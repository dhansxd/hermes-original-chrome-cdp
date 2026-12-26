"""V03: real CLI + fresh profile registries. No activation of a daily installation."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory

PLUGIN = 'original-chrome-default'
ORIGINAL = 'browser-use'
FIRST = '548655d50cc22e5e7b1acf52eca7eac141a2f5db'


def inventory():
    from hermes_agent.compat import install

    install()
    from agent.browser_registry import list_providers
    from browser.session_cloud import get_cloud_provider
    from hermes_cli.plugins import get_plugin_manager
    from hermes_constants import get_hermes_home, get_default_hermes_root
    from tools.registry import discover_builtin_tools, registry

    profile = Path(os.environ['HOME']) / '.hermes'
    assert get_hermes_home().resolve() == get_default_hermes_root().resolve() == profile
    discover_builtin_tools()
    manager = get_plugin_manager()
    manager.discover_and_load()
    selected = get_cloud_provider()
    tools = sorted(registry.get_all_tool_names())
    providers = sorted(p.name for p in list_providers())
    native = {}
    for name in ('browser_exec', 'browser_vault'):
        entry = registry.get_entry(name)
        assert entry, name
        native[name] = [
            entry.handler.__module__,
            entry.handler.__qualname__,
            hashlib.sha256(json.dumps(entry.schema, sort_keys=True).encode()).hexdigest(),
        ]
    plugin = profile / 'plugins' / PLUGIN
    if PLUGIN in providers:
        implementation = next(p for p in list_providers() if p.name == PLUGIN)
        assert Path(sys.modules[type(implementation).__module__].__file__).resolve().parent == plugin
    sections = manager.render_system_prompt_sections({})
    prompts = [s.content for s in sections if s.id == 'original-chrome.mode' and s.content]
    print(
        'INVENTORY '
        + json.dumps(
            dict(
                tools=tools,
                native=native,
                providers=providers,
                selected=selected.name,
                commands=sorted(k for k in manager._cli_commands if k.startswith('original-chrome-')),
                prompts=len(prompts),
            )
        )
    )


def run(target):
    if 'HERMES_HOME' in os.environ or sys.prefix == sys.base_prefix or sys.platform != 'darwin':
        raise RuntimeError('use the isolated host interpreter')
    repo = Path(__file__).resolve().parents[1]
    cli = Path(sys.prefix) / 'bin/hermes'
    assert cli.is_file() and (repo / '.git').is_dir()
    with TemporaryDirectory(prefix='oc-manager-', dir='/tmp') as tmp:
        work = Path(tmp).resolve()
        home = work / 'home'
        profile = home / '.hermes'
        profile.mkdir(mode=0o700, parents=True)
        scratch = work / 'tmp'
        scratch.mkdir()
        env = dict(
            PATH=str(cli.parent) + ':/usr/bin:/bin:/usr/sbin:/sbin',
            HOME=str(home),
            HERMES_HOME=str(profile),
            TMPDIR=str(scratch),
            XDG_CONFIG_HOME=str(home / 'cfg'),
            XDG_CACHE_HOME=str(home / 'cache'),
            XDG_RUNTIME_DIR=str(scratch),
            PYTHONDONTWRITEBYTECODE='1',
            PYTHONNOUSERSITE='1',
            LANG='en_US.UTF-8',
            VIRTUAL_ENV=sys.prefix,
            TERM='dumb',
            GIT_TERMINAL_PROMPT='0',
            OC_DISPOSABLE_TEST='yes',
            DO_NOT_TRACK='1',
            ANONYMIZED_TELEMETRY='false',
        )

        def command(*args):
            out = subprocess.run(
                args,
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=300,
            )
            if out.returncode:
                raise RuntimeError(out.stdout[-1250:])
            return out.stdout.strip()

        def git(root, *args):
            return command('/usr/bin/git', '-C', root, *args)

        # Only move a private, local bare origin. No changes to the source checkout or network remotes.
        last = git(repo, 'rev-parse', '--verify', target + '^{commit}')
        assert last != FIRST
        viewer = 'original_engine/desktop_view.js'
        packaged = git(repo, 'ls-tree', '--name-only', last, '--', viewer) == viewer
        if packaged:
            blob = git(repo, 'rev-parse', last + ':' + viewer)
        git(repo, 'merge-base', '--is-ancestor', FIRST, last)
        origin = work / (PLUGIN + '.git')
        git(work, 'init', '--bare', '-b', 'main', origin)
        git(origin, 'fetch', '--no-tags', repo.as_uri(), last)
        git(origin, 'update-ref', 'refs/heads/main', FIRST)
        (profile / 'config.yaml').write_text(
            'browser:\n  cloud_provider: ' + ORIGINAL + '\n  auto_local_for_private_urls: false\n'
        )
        tree = profile / 'plugins' / PLUGIN
        meta = profile / 'plugins/.install-metadata.json'
        data = profile / 'plugin-data/agent-plugin-original-chrome-default-31c84a78'
        public = {'chrome_profiles', 'site_model'}
        marker = data / 'managed-check'
        random = secrets.token_bytes(32)
        checks = 0

        def snapshot():
            lines = command(sys.executable, '-I', '-B', Path(__file__).resolve(), '--inventory')
            return json.loads(next(line[10:] for line in lines.splitlines() if line.startswith('INVENTORY ')))

        start = snapshot()
        assert start['selected'] == ORIGINAL and not start['prompts'] and not start['commands']
        assert not (public | {'original_chrome'}) & set(start['tools'])
        assert PLUGIN not in start['providers']
        print('fresh', len(start['tools']), len(start['providers']), flush=True)

        def verify(stage, rev, *, enabled=False, selected=False, independent=False):
            nonlocal checks
            value = snapshot()
            assert value['selected'] == (PLUGIN if selected else ORIGINAL), stage
            assert value['native'] == start['native'], stage
            added = set(value['tools']) - set(start['tools'])
            expected = public | ({'original_chrome'} if independent else set()) if enabled else set()
            assert added == expected and not set(start['tools']) - set(value['tools']), (stage, added)
            assert len(value['tools']) == len(start['tools']) + len(expected)
            assert value['providers'] == sorted(start['providers'] + ([PLUGIN] if enabled else [])), stage
            assert value['prompts'] == int(selected), stage
            assert ('original-chrome-engine' in value['commands']) == enabled
            if rev:
                assert git(tree, 'rev-parse', 'HEAD') == rev
                if packaged and rev == last:
                    assert (tree / viewer).is_file() and not (tree / viewer).is_symlink()
                    assert git(tree, 'hash-object', '--no-filters', viewer) == blob
                entry = json.loads(meta.read_text())[PLUGIN]
                assert entry['revision'] == rev and not entry.get('pinned')
                assert not tree.is_symlink() and (tree / 'plugin.yaml').is_file()
            else:
                assert not tree.exists() and (not meta.exists() or PLUGIN not in json.loads(meta.read_text()))
                assert value == start
            if stage != 'installed':
                assert marker.read_bytes() == random and marker.stat().st_ino == inode
            checks += 1
            print(stage, 'registered', len(added), 'selected', value['selected'], flush=True)

        command(cli, 'plugins', 'install', '--no-enable', origin.as_uri())
        verify('installed', FIRST)
        data.mkdir(mode=0o700, parents=True, exist_ok=True)
        marker.write_bytes(random)
        inode = marker.stat().st_ino
        command(cli, 'plugins', 'enable', PLUGIN)
        verify('enabled', FIRST, enabled=True)
        command(cli, 'config', 'set', 'browser.cloud_provider', PLUGIN)
        verify('selected', FIRST, enabled=True, selected=True)
        verify('restarted', FIRST, enabled=True, selected=True)
        key = 'plugins.entries.' + PLUGIN + '.settings.execution_mode'
        command(cli, 'config', 'set', key, 'independent')
        verify('independent', FIRST, enabled=True, selected=True, independent=True)
        git(origin, 'update-ref', 'refs/heads/main', last, FIRST)
        command(cli, 'plugins', 'update', PLUGIN)
        verify('updated', last, enabled=True, selected=True, independent=True)
        command(cli, 'config', 'set', key, 'native')
        verify('native', last, enabled=True, selected=True)
        command(cli, 'config', 'set', 'browser.cloud_provider', ORIGINAL)
        verify('restored', last, enabled=True)
        command(cli, 'plugins', 'disable', PLUGIN)
        verify('disabled', last)
        command(cli, 'plugins', 'remove', PLUGIN)
        verify('removed', None)
        print(
            json.dumps(
                dict(
                    steps=checks,
                    before=FIRST[:8],
                    after=last[:8],
                    desktop_view_packaged=packaged,
                    native_preserved=True,
                    profile_state_preserved=True,
                    old_provider_restored=True,
                    tools=len(start['tools']),
                )
            )
        )


if __name__ == '__main__':
    if not __debug__ or os.getenv('OC_DISPOSABLE_TEST') != 'yes':
        raise RuntimeError('disposable host required')
    parser = argparse.ArgumentParser()
    parser.add_argument('--inventory', action='store_true')
    parser.add_argument('--target', default='HEAD')
    args = parser.parse_args()
    if args.inventory:
        inventory()
    else:
        run(args.target)
