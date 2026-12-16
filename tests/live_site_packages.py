"""Stage 2. Two local catalogs, native browser_exec and independent Hermes tasks."""
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from live_site_reader import PAGES, Page
from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys


class Routes(Page):
    def do_GET(self):
        if self.path == '/redirect':
            self.send_response(302)
            self.send_header('Location', self.server.destination)
            self.end_headers()
            return
        if self.path in ('/inbox', '/comments', '/other'):
            self.path = '/'
        super().do_GET()


class LiveSitePackages(unittest.TestCase):
    def test_two_tasks_and_two_packages(self):
        self.addCleanup(verify_cleanup, window_keys(), 10)
        root = Path(__file__).resolve().parents[1]
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', root))
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'profile'
        self.enterContext(test_host(home, source))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(home)))
        config = home / 'config.yaml'
        config.write_text(config.read_text().replace('browser:', 'browser:\n  allow_private_urls: true'))
        origins, servers = {}, []
        for name, (html, catalog, account, target) in PAGES.items():
            site = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Routes))
            site.visits, site.effects = 0, []
            site.html = html + """<script>
                addEventListener('hashchange', () => history.replaceState({}, '', '/other'));
            </script>"""
            threading.Thread(target=site.serve_forever, daemon=True).start()
            self.addCleanup(site.shutdown)
            servers.append(site)
            origins[name] = f'http://127.0.0.1:{site.server_port}'
            for version in ('1', '2', 'bad'):
                control = catalog['control']
                if version == '2':
                    control += ':first-child'
                if version == 'bad':
                    control = '['
                (home / f'{name}-{version}.json').write_text(json.dumps({
                    'id': name, 'version': version, 'format': 1, 'origins': [origins[name]],
                    'paths': ['/' + name], 'catalog': dict(catalog, control=control)}))
        servers[0].destination = origins['comments'] + '/comments'
        servers[1].destination = origins['inbox'] + '/other'
        setup = f"""
import os, sys, time
from pathlib import Path
home = Path(os.environ['HERMES_HOME'])
assert home == Path({str(home)!r})
assert os.environ['BU_NAME'].startswith('hc-')
sys.path.insert(0, {str(source)!r})
from site_packages import install_site, disable_site, restore_site
from site_reader import read_site
origins = {origins!r}
ids = { {name: pair[2:] for name, pair in PAGES.items()}!r}

def visit(url, expected=None):
    goto_url(url)
    for _ in range(100):
        if js('location.href') == (expected or url) and js('document.readyState') == 'complete':
            return
        time.sleep(.05)
    raise AssertionError('Navigation did not reach requested fixture')

def check(name, version=None):
    visit(origins[name] + '/' + name)
    result = read_site(js, *ids[name])
    if version:
        assert result.get('package') == name and result.get('version') == version, result
    else:
        assert result == dict(status='no_package'), result
    assert js("document.body.dataset.unread") == 'yes'
"""
        def run(task, code):
            self.assertIn('SITE_PACKAGES_OK', task.run(setup + code + "\nprint('SITE_PACKAGES_OK')"))

        first = Task(home)
        self.addCleanup(first.end)
        run(first, """
check('inbox')
for name in origins:
    install_site(js, home / (name + '-1.json'))
for name in origins:
    check(name, '1')
""")
        run(first, """
for name in origins:
    try:
        install_site(js, home / (name + '-bad.json'))
    except ValueError:
        pass
    else:
        raise AssertionError('Invalid CSS accepted')
    install_site(js, home / (name + '-2.json'))
    check(name, '1')
""")
        second = Task(home)
        self.addCleanup(second.end)
        run(second, """
for name in origins:
    check(name, '2')
for destination, reason in [(origins['inbox'] + '/other', 'route_changed'),
                            (origins['comments'] + '/comments', 'origin_changed')]:
    check('inbox', '2')
    def navigate_during_lookup(expression):
        result = js(expression)
        if expression == 'location.pathname':
            visit(destination)
        return result
    assert read_site(navigate_during_lookup, *ids['inbox']) == dict(status=reason)
visit(origins['inbox'] + '/redirect', origins['comments'] + '/comments')
assert read_site(js, *ids['comments'])['package'] == 'comments'
visit(origins['comments'] + '/redirect', origins['inbox'] + '/other')
assert read_site(js, *ids['inbox']) == dict(status='no_package')
check('inbox', '2')
visit(origins['inbox'] + '/inbox#move', origins['inbox'] + '/other')
assert read_site(js, *ids['inbox']) == dict(status='no_package')
for name in origins:
    disable_site(name)
    check(name)
""")
        run(first, """
for name in origins:
    check(name)
for name in origins:
    restore_site(js, name, '1')
""")
        third = Task(home)
        self.addCleanup(third.end)
        run(third, """
for name in origins:
    check(name, '1')
""")
        # Compare the same scoped lookup against a known native selector on each fixture.
        # Time only the lookup on an already loaded page, without a model or navigation.
        metrics = third.run(setup + """
from statistics import median
queries = {
    'inbox': '''document.querySelectorAll('header[data-account="shop"] ~ article[data-request="new"] button').length''',
    'comments': '''document.querySelectorAll('aside#author ~ section div[data-comment="chosen"] a').length''',
}
for enabled in (True, False):
    durations = []
    hits = 0
    for name in origins:
        if not enabled:
            disable_site(name)
        visit(origins[name] + '/' + name)
        for _ in range(5):
            started = time.perf_counter()
            result = read_site(js, *ids[name])
            if result['status'] == 'matched':
                assert result['package'] == name
                hits += 1
            else:
                assert result['status'] == 'no_package' and js(queries[name]) == 1
            durations.append((time.perf_counter() - started) * 1000)
    assert hits == (10 if enabled else 0)
    print('LOOKUP_MS', enabled, hits, round(median(durations), 2), round(max(durations), 2))
""")
        self.assertEqual(metrics.count('LOOKUP_MS'), 2)
        print(metrics.strip(), flush=True)
        # A fresh task installs a data-only extension and one carrying dormant Python.
        setup += """
from site_packages import list_sites, remove_site, site_manifests
def versions(site):
    visit(origins[site] + '/' + site)
    return [(m['id'], m['version']) for m in site_manifests(js('location.origin'))]
"""
        fourth = Task(home)
        self.addCleanup(fourth.end)
        run(fourth, """
import json
for name, site in [('riset', 'inbox'), ('formulir', 'comments')]:
    folder = home / name
    folder.mkdir()
    manifest = dict(format=2, id=name, version='1', origins=[origins[site]],
                    controls={'detail': {'selectors': ['article button', 'section a']}})
    if name == 'riset':
        manifest['automations'] = ['hitung']
        (folder / 'automation.py').write_text("raise AssertionError('imported')\\ndef hitung(): return 1")
    (folder / 'manifest.json').write_text(json.dumps(manifest))
    install_site(js, folder)
assert versions('inbox') == [('riset', '1')]
assert versions('comments') == [('formulir', '1')]
""")
        run(fourth, """
import json
path = home / 'riset' / 'manifest.json'
data = json.loads(path.read_text())
data['version'] = '2'
data['controls']['detail']['selectors'].append('[')
path.write_text(json.dumps(data))
try:
    install_site(js, path.parent)
except ValueError:
    pass
else:
    raise AssertionError('Chrome accepted a broken selector')
data['controls']['detail']['selectors'].pop()
path.write_text(json.dumps(data))
install_site(js, path.parent)
assert versions('inbox') == [('riset', '1')]
""")
        fifth = Task(home)
        self.addCleanup(fifth.end)
        run(fifth, """
assert versions('inbox') == [('riset', '2')]
disable_site('riset')
assert versions('inbox') == []
restore_site(js, 'riset', '1')
assert any(p['package'] == 'riset' and p['version'] == '1' and p['enabled'] for p in list_sites())
remove_site('riset')
assert not list((home / 'scripts').glob('site-monitor-*.py'))
assert versions('comments') == [('formulir', '1')]
install_site(js, home / 'riset')
assert versions('inbox') == []
""")
        run(fourth, """
assert versions('inbox') == []
assert versions('comments') == [('formulir', '1')]
remove_site('riset')
remove_site('formulir')
assert {p['package'] for p in list_sites()} == {'inbox', 'comments'}
""")
        for server in servers:
            self.assertGreater(server.visits, 0)
            self.assertEqual(server.effects, [])
