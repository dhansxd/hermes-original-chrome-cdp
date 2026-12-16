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


# Format 2. The same two loopback pages serve direct and ordinary-request tests.
CONTROL_PAGES = {
    'riset': (
        '<button data-action="old">Hasil lama</button>'
        '<button data-action="latest" aria-label="Terbaru"><span>Terbaru</span></button>'
        '<input type="search">',
        {'hasil_terbaru': {'selectors': ['[data-action="latest"]', '[aria-label="Terbaru"]']},
         'cari': {'selectors': ['input[type=search]']}},
        'Buka hasil paling baru', 'latest'),
    'pesanan': (
        '<header data-account="demo">Demo</header>'
        '<article data-order="B18">Pesanan B18 <button data-action="detail">Rincian</button></article>'
        '<article data-order="A17">Pesanan A17 <button data-action="detail">Rincian</button></article>',
        {'rincian_pesanan': {'selectors': ['button[data-action="detail"]'],
                              'target': {'selector': 'article', 'attribute': 'data-order'}}},
        'Buka rincian pesanan contoh A17', 'A17'),
}


class ControlPage(Page):
    def do_GET(self):
        if self.path == '/redirect':
            self.send_response(302)
            self.send_header('Location', self.server.destination)
            self.end_headers()
            return
        if self.path.startswith('/record/'):
            self.server.effects.append(self.path.split('/')[-1])
            self.send_response(204)
            self.end_headers()
            return
        if self.path != '/':
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(('''<!doctype html><meta charset="utf-8"><body>''' + self.server.html + '''
            <h1>Daftar</h1><script>
            document.addEventListener('click', event => {
                const button = event.target.closest('button');
                if (!button) return;
                const id = button.closest('article')?.dataset.order || button.dataset.action;
                const label = id === 'latest' ? 'Hasil paling baru' : 'Rincian pesanan ' + id;
                document.querySelector('h1').textContent = label;
                fetch('/record/' + encodeURIComponent(id));
            });
            </script>''').encode())


def control_sites(case, home):
    sites = {}
    for name, (html, controls, _, _) in CONTROL_PAGES.items():
        site = case.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), ControlPage))
        site.html, site.effects = html, []
        site.origin = f'http://127.0.0.1:{site.server_port}'
        sites[name] = site
        threading.Thread(target=site.serve_forever, daemon=True).start()
        case.addCleanup(site.shutdown)
        folder = home / name
        folder.mkdir()
        (folder / 'manifest.json').write_text(json.dumps(dict(
            format=2, id=name, version='1', origins=[site.origin], paths=['/'], controls=controls)))
    sites['riset'].destination = sites['pesanan'].origin + '/'
    return sites


class LiveControls(unittest.TestCase):
    def test_recheck_before_native_input_on_two_sites(self):
        self.addCleanup(verify_cleanup, window_keys(), 10)
        source = Path(__file__).resolve().parents[1]
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'profile'
        self.enterContext(test_host(home, source))
        self.enterContext(patch.dict(os.environ, HERMES_HOME=str(home)))
        config = home / 'config.yaml'
        config.write_text(config.read_text().replace('browser:', 'browser:\n  allow_private_urls: true'))
        sites = control_sites(self, home)
        owner = Task(home)
        self.addCleanup(owner.end)
        setup = f"""
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, {str(source)!r})
from site_packages import install_site, disable_site, restore_site
from site_reader import list_controls, resolve_control
home = Path(os.environ['HERMES_HOME'])
assert home == Path({str(home)!r})
urls = { {name: site.origin + '/' for name, site in sites.items()}!r}
def visit(url, expected=None):
    goto_url(url)
    for _ in range(100):
        if js('location.href') == (expected or url) and js('document.readyState') == 'complete':
            return
        time.sleep(.05)
    raise AssertionError('Navigation failed')
def resolve(name, expected, **kwargs):
    hit = resolve_control(js, None, name, **kwargs)
    assert hit['status'] == expected, hit
    if expected != 'matched':
        assert 'point' not in hit and 'selector' not in hit
    return hit
"""
        def run(code):
            self.assertIn('CONTROLS_OK', owner.run(setup + code + "\nprint('CONTROLS_OK')"))

        run("""
visit(urls['riset'])
assert list_controls(js) == []
for name in urls:
    install_site(js, home / name)
folder = home / 'pesanan'
data = json.loads((folder / 'manifest.json').read_text())
data['version'] = '2'
data['controls']['rincian_pesanan']['account'] = dict(selector='header', attribute='data-account')
(folder / 'manifest.json').write_text(json.dumps(data))
install_site(js, folder)
assert {row['name'] for row in list_controls(js)} == {'hasil_terbaru', 'cari'}
hit = resolve('cari', 'matched')
fill_input(hit['selector'], 'contoh')
assert js('document.querySelector("input").value') == 'contoh'
resolve('hasil_terbaru', 'matched')
js('''(() => {const b=document.querySelector('[data-action="latest"]');
      b.outerHTML='<div><button data-action="latest">Latest</button></div>' })()''')
resolve('hasil_terbaru', 'matched')
js('''(() => {const b=document.querySelector('button[data-action="latest"]'); b.disabled=true})()''')
resolve('hasil_terbaru', 'disabled')
js('''document.querySelector('button[data-action="latest"]').disabled=false;
      document.body.insertAdjacentHTML('beforeend','<div id="overlay" style="position:fixed;inset:0;z-index:2"></div>')''')
resolve('hasil_terbaru', 'obscured')
js("document.querySelector('#overlay').remove()")
js('''(() => {const b=document.querySelector('[data-action="latest"]'); b.style.opacity=0})()''')
resolve('hasil_terbaru', 'no_control')
js('''document.querySelector('[data-action="latest"]').style.cssText='position:absolute;top:200vh' ''')
resolve('hasil_terbaru', 'offscreen')
js('''document.querySelector('[data-action="latest"]').remove()''')
resolve('hasil_terbaru', 'no_control')
js('''setTimeout(() => document.body.insertAdjacentHTML('afterbegin',
      '<button data-action="latest">Latest</button>'), 30)''')
assert wait_for_element('button[data-action="latest"]')
hit = resolve('hasil_terbaru', 'matched')
click_at_xy(*hit['point'])
assert js('document.querySelector("h1").textContent') == 'Hasil paling baru'
""")
        run("""
tab = current_tab()
new_tab(urls['riset'])
assert current_tab()['targetId'] != tab['targetId']
assert wait_for_element('button')
def switch_during_read(expression):
    value = js(expression)
    if isinstance(value, list):
        switch_tab(tab)
    return value
assert resolve_control(switch_during_read, 'riset', 'hasil_terbaru')['status'] == 'document_changed'
def navigate(expression):
    value = js(expression)
    if isinstance(value, list):
        js("history.pushState({}, '', '/other')")
    return value
assert resolve_control(navigate, 'riset', 'hasil_terbaru')['status'] == 'route_changed'
assert list_controls(js) == []
visit(urls['riset'])
def redirect(expression):
    value = js(expression)
    if isinstance(value, list):
        visit(urls['riset']+'redirect', urls['pesanan'])
    return value
assert resolve_control(redirect, 'riset', 'hasil_terbaru')['status'] == 'origin_changed'
assert [entry['name'] for entry in list_controls(js)] == ['rincian_pesanan']
""")
        run("""
def order(expected):
    return resolve('rincian_pesanan', expected, target='A17', account='demo')
order('matched')
def change_account(expression):
    value = js(expression)
    if isinstance(value, list):
        js("document.querySelector('header').dataset.account='other'")
    return value
assert resolve_control(change_account, 'pesanan', 'rincian_pesanan', account='demo',
                       target='A17')['status'] == 'account_mismatch'
js("document.querySelector('header').dataset.account='demo'")
js('''(() => {const row=document.querySelector('[data-order="A17"]'); row.after(row.cloneNode(true))})()''')
order('ambiguous_target')
js('''(() => {const row=document.querySelector('[data-order="A17"]'); row.remove();
      const b=document.querySelector('[data-order="A17"] button'); b.after(b.cloneNode(true))})()''')
order('ambiguous_control')
js('''(() => {const row=document.querySelector('[data-order="A17"]'); row.lastChild.remove(); row.hidden=true})()''')
order('missing_target')
js('''(() => {const row=document.querySelector('[data-order="A17"]'); row.hidden=false; document.body.prepend(row)})()''')
disable_site('pesanan')
order('no_package')
assert list_controls(js) == [] and js('document.querySelectorAll("article").length') == 2
restore_site(js, 'pesanan', '2')
hidden = js('document.visibilityState') == 'hidden'
if hidden:
    cdp('Emulation.setFocusEmulationEnabled', enabled=True)
try:
    hit = order('matched')
    assert 'selector' not in hit
    click_at_xy(*hit['point'])
    assert js('document.querySelector("h1").textContent') == 'Rincian pesanan A17'
finally:
    if hidden:
        cdp('Emulation.setFocusEmulationEnabled', enabled=False)
""")
        for name, site in sites.items():
            self.assertEqual(site.effects, [CONTROL_PAGES[name][-1]])
