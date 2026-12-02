"""Exercise the public Hermes dispatcher against real sites in an isolated Hermes home."""
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from native_host import Task, test_host
from native_windows import verify_cleanup, window_keys


class MacButtonCatalog(unittest.TestCase):
    def setUp(self):
        self.addCleanup(verify_cleanup, window_keys())
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.home = Path(root) / 'home'
        source = Path(os.environ.get('ORIGINAL_CHROME_TEST_SOURCE', Path(__file__).resolve().parents[1]))
        self.provider = self.enterContext(test_host(self.home, source))

    def task(self, profile):
        task = Task(self.home)
        self.addCleanup(task.end)
        task.select(profile)
        return task

    def open_iana(self, task, page):
        task.run(f"goto_url('https://www.iana.org/{page}'); wait_for_element('header a, nav a', timeout=20)")

    def native_domains_click(self, task):
        task.run("""point=js('''(() => {
            const el=[...document.querySelectorAll("header a, nav a")].find(e => e.textContent.trim()==="Domains");
            const r=el.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()''')
click_at_xy(*point)
wait_for_load()""")
        self.assertEqual(task.run('print(js("location.pathname"))').strip(), '/domains')

    def test_native_iana(self):
        first = self.task('Default')
        self.open_iana(first, 'about')
        self.native_domains_click(first)

    @unittest.skipUnless(os.environ.get('ORIGINAL_CHROME_VOICE_PROFILE'), 'requires a signed-in test profile')
    def test_native_voice_design(self):
        task = self.task(os.environ['ORIGINAL_CHROME_VOICE_PROFILE'])
        task.run("goto_url('https://elevenlabs.io/app/voice-lab'); wait_for_load()")
        task.run("""import time
for attempt in range(30):
    url=js("Array.from(document.links).find(e=>e.innerText.trim()==='Voice Creation')?.href || null")
    if url: break
    time.sleep(.5)
assert url
goto_url(url)
wait_for_load()""")
        task.run("""import time
for attempt in range(40):
    point=js('''(() => {
      let card = [...document.querySelectorAll('p,h2,h3')].find(e => e.textContent.trim() === 'Voice Design');
      // The preview has its own Play button. Find the innermost container with this card's CTA.
      for (; card && card !== document.body; card=card.parentElement) {
        const buttons = [...card.querySelectorAll('button')].filter(e => e.innerText.trim() === 'Create new');
        if (!buttons.length) continue;
        if (buttons.length !== 1 || buttons[0].disabled) return null;
        const b=buttons[0]; b.scrollIntoView({block:'center',behavior:'instant'});
        const r=b.getBoundingClientRect(), x=r.x+r.width/2, y=r.y+r.height/2;
        return b.contains(document.elementFromPoint(x,y)) ? [x,y] : null;
      }
      return null;
    })()''')
    if point: break
    time.sleep(.5)
assert point, 'Voice Design card has no available Create new button'
click_at_xy(*point)""")
        visible = task.run("""import time
for attempt in range(20):
    found=js("Array.from(document.querySelectorAll('textarea,[contenteditable=true]')).some(e=>e.checkVisibility())")
    if found: break
    time.sleep(.4)
print(found)""")
        self.assertEqual(visible.strip(), 'True', task.run('print(js("location.pathname"))'))

    @unittest.skipUnless(os.environ.get('ORIGINAL_CHROME_VOICE_PROFILE'), 'requires a signed-in test profile')
    def test_reuse_named_button_in_its_card(self):
        for source in ('dom', 'catalog'):
            task = self.task(os.environ['ORIGINAL_CHROME_VOICE_PROFILE'])
            task.run("""import time
goto_url('https://elevenlabs.io/app/create-voice')
for attempt in range(40):
    count=js("Array.from(document.querySelectorAll('button:enabled')).filter(e=>e.checkVisibility() && e.innerText.trim()==='Create new').length")
    if count >= 2: break
    time.sleep(.5)
assert count >= 2, 'expected repeated Create new buttons'
wait_for_network_idle(timeout=10, idle_ms=1000)""")
            def click(**context):
                return json.loads(task.run('import json; print(json.dumps(cdp("OriginalChrome.click", '
                                           f'target="Create new", **{context!r})))'))
            self.assertEqual(click(), {'dispatched': False, 'reason': 'ambiguous'})
            self.assertEqual(click(within='Nonexistent test card'), {'dispatched': False, 'reason': 'not_found'})
            self.assertEqual(click(within='Voice Design'), {'dispatched': True, 'source': source})
            result = task.run("""import time
for attempt in range(30):
    ready=js('''new URL(location.href).searchParams.get('creationType') === 'voiceDesign' &&
      [...document.querySelectorAll('textarea,[contenteditable=true]')].some(e=>e.checkVisibility())''')
    if ready: break
    time.sleep(.3)
print(ready)""")
            self.assertEqual(result.strip(), 'True')
            task.end()

    @unittest.skipUnless(os.environ.get('ORIGINAL_CHROME_INSTAGRAM_PROFILE') and
                         os.environ.get('ORIGINAL_CHROME_DRAFT_VIDEO'), 'requires a signed-in profile and a draft video')
    def test_icon_clicks_are_recorded_and_reused_in_another_task(self):
        profile = os.environ['ORIGINAL_CHROME_INSTAGRAM_PROFILE']
        url = os.environ.get('ORIGINAL_CHROME_INSTAGRAM_URL', 'https://www.instagram.com/')
        upload = Path(os.environ['ORIGINAL_CHROME_DRAFT_VIDEO']).resolve(strict=True)
        for mode in ('learn', 'named', 'native'):
            task = self.task(profile)
            page = url if mode == 'learn' else 'https://www.instagram.com/'
            task.run(f'goto_url({page!r})')
            session = next(iter(self.provider.sessions.values()))
            for label in ('Postingan baru', 'Pilih pangkas'):
                selector = f'svg[aria-label="{label}"]'
                search = f'document.querySelector({selector!r})'
                owner = f':is(a,button,[role=button]):has({selector})'
                task.run(f'assert wait_for_element({owner!r}, timeout=20, visible=True), {label!r}')
                if mode == 'named':
                    result = task.run(f'import json; print(json.dumps(cdp("OriginalChrome.click", target={label!r})))')
                    self.assertEqual(json.loads(result), {'dispatched': True, 'source': 'catalog'}, label)
                else:
                    click = f"{search}.closest('a,button,[role=button]').click()"
                    forward = session.wire.call

                    def observe(method, params=None, *args, **kwargs):
                        if method == 'Runtime.evaluate' and search in params.get('expression', ''):
                            code = params['expression'].replace(search, f'(globalThis.__fullIconQuery=true,{search})')
                            params = {**params, 'expression': code}
                        return forward(method, params, *args, **kwargs)

                    task.run('js("globalThis.__fullIconQuery=false")')
                    with patch.object(session.wire, 'call', observe):
                        task.run(f'js({click!r})')
                    self.assertEqual(task.run('print(js("globalThis.__fullIconQuery"))').strip(),
                                     str(mode == 'learn'), label)
                if label == 'Postingan baru':
                    file_input = 'input[type=file][accept*="video"]'
                    task.run(f'assert wait_for_element({file_input!r}, timeout=15)')
                    task.run(f"""doc=cdp('DOM.getDocument')['root']['nodeId']
node=cdp('DOM.querySelector', nodeId=doc, selector={file_input!r})['nodeId']
cdp('DOM.setFileInputFiles',nodeId=node,files=[{str(upload)!r}])""")
                else:
                    self.assertEqual(task.run("""print(js("document.body.innerText.includes('9:16')"))""").strip(), 'True')
            for label in ('Postingan baru', 'Pilih pangkas'):
                self.assertTrue(session.buttons.catalog.entries('https://www.instagram.com', label), label)
            task.end()

    @unittest.skipUnless(os.environ.get('ORIGINAL_CHROME_INSTAGRAM_PROFILE'), 'requires a signed-in Instagram profile')
    def test_mobile_story_click_reaches_and_remembers_the_requested_button(self):
        label = 'Cerita Anda'
        for source in ('dom', 'catalog'):
            task = self.task(os.environ['ORIGINAL_CHROME_INSTAGRAM_PROFILE'])
            task.run("""cdp('Emulation.setDeviceMetricsOverride',width=390,height=844,deviceScaleFactor=2,mobile=True)
cdp('Emulation.setUserAgentOverride',userAgent='Mozilla/5.0 (iPhone; CPU iPhone OS 18_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Mobile/15E148 Safari/604.1',platform='iPhone')
cdp('Emulation.setTouchEmulationEnabled',enabled=True,maxTouchPoints=1)
cdp('Page.setInterceptFileChooserDialog',enabled=True)
goto_url('https://www.instagram.com/')
import time
for _ in range(60):
    if js("Array.from(document.querySelectorAll('[role=button]')).some(e=>e.checkVisibility() && e.innerText.trim()==='Cerita Anda')"): break
    time.sleep(.3)
else: raise AssertionError('Story button unavailable')
js('''window.addEventListener('click', event => {
    const owner=event.target.closest('button,a[href],[role=button],[role=link]');
    sessionStorage.storyRecipient=owner?.innerText.trim() || '(unnamed)';
}, {capture:true, once:true})''')""")
            result = task.run(f'import json; print(json.dumps(cdp("OriginalChrome.click",target={label!r})))')
            self.assertEqual(json.loads(result), {'dispatched': True, 'source': source})
            self.assertEqual(task.run('print(js("sessionStorage.storyRecipient"))').strip(), label)
            catalog = next(iter(self.provider.sessions.values())).buttons.catalog
            self.assertTrue(catalog.entries('https://www.instagram.com', label))
            task.end()

    def test_reuse_in_another_profile(self):
        first = self.task('Default')
        self.open_iana(first, 'about')
        self.native_domains_click(first)
        catalog = next(iter(self.provider.sessions.values())).buttons.catalog
        self.assertTrue(catalog.entries('https://www.iana.org', 'Domains'), 'the native pointer click was not saved')
        first.end()
        second = self.task(os.environ.get('ORIGINAL_CHROME_SECOND_PROFILE', 'Profile 2'))
        self.open_iana(second, 'numbers')
        outcome = second.run('import json; print(json.dumps(cdp("OriginalChrome.click", target="Domains")))')
        self.assertEqual(json.loads(outcome)['source'], 'catalog')
        second.run('wait_for_load()')
        self.assertEqual(second.run('print(js("location.pathname"))').strip(), '/domains')

    def test_scripted_click_and_changed_locator(self):
        task = self.task('Default')
        self.open_iana(task, 'about')
        task.run("""js("[...document.querySelectorAll('header a,nav a')].find(a=>a.textContent.trim()==='Domains').click()")
wait_for_load()""")
        catalog = next(iter(self.provider.sessions.values())).buttons.catalog
        origin = 'https://www.iana.org'
        self.assertTrue(catalog.entries(origin, 'Domains'))
        # Represent a previous layout without modifying the live website.
        with closing(sqlite3.connect(catalog.path)) as db, db:
            db.execute('UPDATE native_buttons SET selectors=?', (json.dumps(['#retired-layout']),))
        self.open_iana(task, 'about')
        click = 'import json; print(json.dumps(cdp("OriginalChrome.click", target="Domains")))'
        self.assertEqual(json.loads(task.run(click)), {'dispatched': True, 'source': 'dom'})
        task.run('wait_for_load()')
        self.assertEqual(task.run('print(js("location.pathname"))').strip(), '/domains')
        self.open_iana(task, 'numbers')
        self.assertEqual(json.loads(task.run(click)), {'dispatched': True, 'source': 'catalog'})
        task.run('wait_for_load()')
        self.assertEqual(task.run('print(js("location.pathname"))').strip(), '/domains')

    def test_native_script_reuses_domains_without_a_full_link_query(self):
        # Original unmodified Telegram click, including its return value.
        click = """(() => {const a=[...document.querySelectorAll('a')].find(a=>a.textContent.trim()==='Domains');
        if(!a)return null; a.click();return true})()"""
        for i, page in enumerate(('about', 'numbers')):
            task = self.task('Default' if not i else os.environ.get('ORIGINAL_CHROME_SECOND_PROFILE', 'Profile 2'))
            self.open_iana(task, page)
            # Mark the provider's actual hit branch in the test tab, without
            # replacing document.querySelectorAll or changing the agent's query.
            wire = next(iter(self.provider.sessions.values())).wire
            forward = wire.call
            def instrument(method, params=None, *args, **kwargs):
                if method == 'Runtime.evaluate' and 'function savedLookup(' in params.get('expression', ''):
                    code = params['expression'].replace('return saved;', 'sessionStorage.nativeLookupHit="yes"; return saved;')
                    params = {**params, 'expression': code}
                return forward(method, params, *args, **kwargs)
            with patch.object(wire, 'call', instrument):
                self.assertEqual(task.run('print(js(' + repr(click) + ')); wait_for_load()').strip(), 'True')
            self.assertEqual(task.run('print(js("location.pathname"))').strip(), '/domains')
            marker = task.run('print(js("sessionStorage.nativeLookupHit || null")); js("sessionStorage.removeItem(\'nativeLookupHit\')")')
            self.assertEqual(marker.strip(), 'yes' if i else 'None')
            task.end()

    def test_last_of_repeated_links_is_reused_without_changing_the_target(self):
        search = "document.querySelectorAll('a')"
        query = f"[...{search}].filter(e=>e.textContent.trim()==='Protocols').pop()"
        click = "(() => {const target=" + query + ";target.click();return target===globalThis.expected})()"
        for stage in ('cold', 'warm', 'stale', 'repaired'):
            task = self.task('Default' if stage == 'cold' else os.environ.get('ORIGINAL_CHROME_SECOND_PROFILE', 'Profile 2'))
            self.open_iana(task, 'about')
            task.run("""assert js('''(() => {
              const links=Array.from(document.links).filter(e=>e.textContent.trim()==='Protocols');
              if (links.length < 2) return false;
              links[0].setAttribute('data-old-control','');
              globalThis.expected=links.at(-1);
              globalThis.delivered=0;
              document.addEventListener('click',e=>{
                e.preventDefault(); globalThis.delivered += e.target===globalThis.expected ? 1 : 10;
              },true);
              return true;
            })()''')""")
            session = next(iter(self.provider.sessions.values()))
            if stage == 'warm':
                # Sites can wrap layout methods even though this click only reads text.
                task.run("""js('''(() => {
                  const original = Element.prototype.getClientRects;
                  Element.prototype.getClientRects = function () { return original.call(this) };
                })()''')""")
            if stage == 'stale':
                with closing(sqlite3.connect(session.buttons.catalog.path)) as db, db:
                    db.execute('UPDATE native_buttons SET selectors=? WHERE name=?',
                               (json.dumps(['[data-old-control]']), 'protocols'))
            forward = session.wire.call

            def observe(method, params=None, *args, **kwargs):
                if method == 'Runtime.evaluate' and search in params.get('expression', ''):
                    marker = '(globalThis.fullLinkSearch=true,' + search + ')'
                    params = {**params, 'expression': params['expression'].replace(search, marker)}
                return forward(method, params, *args, **kwargs)

            with patch.object(session.wire, 'call', observe):
                self.assertEqual(task.run('print(js(' + repr(click) + '))').strip(), 'True')
            self.assertEqual(task.run('print(js("globalThis.delivered"))').strip(), '1')
            self.assertEqual(task.run('print(js("!!globalThis.fullLinkSearch"))').strip(),
                             str(stage in ('cold', 'stale')), stage)
            task.end()

    def test_native_pointer_reuses_or_repairs_the_exact_control(self):
        task = self.task('Default')
        self.open_iana(task, 'about')
        self.native_domains_click(task)
        catalog = next(iter(self.provider.sessions.values())).buttons.catalog
        self.open_iana(task, 'numbers')
        with patch.object(catalog, 'remember', wraps=catalog.remember) as remember:
            self.native_domains_click(task)
            remember.assert_not_called()
            with closing(sqlite3.connect(catalog.path)) as db, db:
                db.execute('UPDATE native_buttons SET selectors=?', (json.dumps(['#retired-layout']),))
            self.open_iana(task, 'about')
            self.native_domains_click(task)
            remember.assert_called_once()
        self.assertNotEqual(catalog.entries('https://www.iana.org', 'Domains')[0]['selectors'], ['#retired-layout'])

    def test_native_cdp_click_on_a_resolved_element(self):
        task = self.task('Default')
        self.open_iana(task, 'about')
        catalog = next(iter(self.provider.sessions.values())).buttons.catalog
        click = """element=cdp('Runtime.evaluate', expression="[...document.links].find(a=>a.textContent.trim()==='Domains')")['result']['objectId']
print(cdp('Runtime.callFunctionOn',objectId=element,functionDeclaration="function(){this['click']();return true}",returnByValue=True)['result']['value'])
wait_for_load()"""
        for page, writes in (('about', 1), ('numbers', 0)):
            self.open_iana(task, page)
            with patch.object(catalog, 'remember', wraps=catalog.remember) as remember:
                self.assertEqual(task.run(click).strip(), 'True')
                self.assertEqual(remember.call_count, writes)
            self.assertEqual(task.run('print(js("location.pathname"))').strip(), '/domains')

    def test_native_lookup_preserves_first_match_and_script_side_effects(self):
        task = self.task('Default')
        self.open_iana(task, 'about')
        self.native_domains_click(task)
        self.open_iana(task, 'about')
        # The saved Domains link is later than the first link on the real page.
        # Intercept navigation only in this test tab to inspect the clicked element.
        code = """(() => {
          const first = document.links[0];
          let delivered = 0;
          const record = e => { e.preventDefault(); if (e.target === first) delivered++; };
          document.addEventListener('click', record, true);
          const chosen = document.querySelector('a[href]');
          chosen.click(); document.removeEventListener('click', record, true); return delivered;
        })()"""
        self.assertEqual(task.run('print(js(' + repr(code) + '))').strip(), '1')
        # Compare the page's own find with the cached click, including the capture
        # visible to later JavaScript. The privacy link is after the saved header.
        for pattern in ('/^(.+)$/s', '/(privacy)/i'):
            query = f"[...document.querySelectorAll('a[href]')].find(e => {pattern}.test(e.textContent.trim()))"
            read = "(() => {const a=" + query + "; return [a.href, RegExp.$1]})()"
            expected = json.loads(task.run('import json; print(json.dumps(js(' + repr(read) + ')))'))
            click = """(() => {const a=QUERY; const result=[a.href, RegExp.$1]; let count=0;
              document.addEventListener('click', e=>{e.preventDefault(); if(e.target===a) count++}, {capture:true,once:true});
              a.click(); return [...result,count]})()""".replace('QUERY', query)
            actual = json.loads(task.run('import json; print(json.dumps(js(' + repr(click) + ')))'))
            self.assertEqual(actual, [*expected, 1])

    @unittest.skipUnless(os.environ.get('ORIGINAL_CHROME_THREADS_PROFILE'), 'requires a signed-in Threads test profile')
    def test_native_leaf_text_click_reuses_the_control_before_searching_the_document(self):
        # The two different scripts from the real CLI conversations that opened the same editor.
        first = """(() => { const e = [...document.querySelectorAll('body *')].find(e => e.childElementCount === 0 &&
            e.textContent.trim() === 'Apa yang baru?' && e.getClientRects().length);
            if (!e) return false; e.click(); return true; })()"""
        second = r"""(() => {const e = [...document.querySelectorAll('body *')].find(e => !e.children.length &&
            e.textContent.trim().replace(/\?$/, '') === 'Apa yang baru' && e.getClientRects().length);
            if (!e) return 'Teks tidak ditemukan'; const t=e.closest('button,[role=button]') || e;
            t.click(); return e.textContent;})()"""
        geometry = r"""(() => { const e=[...document.querySelectorAll('body *')].find(e=>e.children.length===0 &&
            /^Apa yang baru\?$/.test(e.textContent.trim()) && e.getBoundingClientRect().width>0);
            if(!e)return null; const r=e.getBoundingClientRect(); return [r.x+r.width/2,r.y+r.height/2]; })()"""
        search = "document.querySelectorAll('body *')"
        for index, expression in enumerate((first, second, geometry)):
            task = self.task(os.environ['ORIGINAL_CHROME_THREADS_PROFILE'])
            task.run("""goto_url('https://www.threads.com/'); wait_for_load()
wait_for_element('[role=button][aria-label*="posting" i]',timeout=20)""")
            wire = next(iter(self.provider.sessions.values())).wire
            forward = wire.call

            def observe(method, params=None, *args, **kwargs):
                if method == 'Runtime.evaluate' and search in params.get('expression', ''):
                    # Mark the original search at the wire, after the provider has selected the lookup.
                    marker = '(globalThis.__fullSearch = true, ' + search + ')'
                    code = params['expression'].replace(search, marker)
                    code = code.replace('if (predicate(node)) return node;',
                                        'if (predicate(node)) {globalThis.__usedAnchor = anchors.has(node); return node;}')
                    code = code.replace('methods.querySelectorAll.call(doc, selector)',
                                        '(globalThis.__fullSearch = true, methods.querySelectorAll.call(doc, selector))')
                    params = {**params, 'expression': code}
                return forward(method, params, *args, **kwargs)

            with patch.object(wire, 'call', observe):
                if expression == geometry:
                    task.run('point=js(' + repr(expression) + '); click_at_xy(*point)')
                else:
                    result = task.run('print(js(' + repr(expression) + '))').strip()
                    self.assertEqual(result, 'Apa yang baru?' if index else 'True')
            task.run("""wait_for_element('[role=dialog] [contenteditable=true]',timeout=10)
assert js("document.querySelector('[role=dialog] [contenteditable=true]').textContent.trim()")==''""")
            catalog = next(iter(self.provider.sessions.values())).buttons.catalog
            self.assertTrue(catalog.entries('https://www.threads.com'))
            self.assertEqual(task.run('print(js("!!globalThis.__fullSearch"))').strip(),
                             'False' if index else 'True')
            if index:
                self.assertEqual(task.run('print(js("!!globalThis.__usedAnchor"))').strip(), 'True')
            task.end()

    @unittest.skipUnless(os.environ.get('ORIGINAL_CHROME_THREADS_PROFILE'), 'requires a signed-in Threads test profile')
    def test_visible_composer_label_and_accessible_alias(self):
        task = self.task(os.environ['ORIGINAL_CHROME_THREADS_PROFILE'])
        task.run("goto_url('https://www.threads.com/'); wait_for_load()")
        # Select the real localized composer, then discard the draft by closing the task.
        label, accessible = json.loads(task.run("""import time,json
for attempt in range(35):
    names=js('''[...document.querySelectorAll('[role=button][aria-label],button[aria-label]')].map(e=>[e.innerText?.trim(),e.getAttribute('aria-label')]).find(([t,a])=>t && /^(apa yang baru\\?|what.s new\\?)/i.test(t) && a!==t)''')
    if names: break
    time.sleep(.4)
assert names, 'expected the signed-in composer'
print(json.dumps(names))"""))
        for target, source in ((label, 'dom'), (accessible, 'catalog'), (label, 'catalog')):
            result = task.run('import json; print(json.dumps(cdp("OriginalChrome.click",target=' + repr(target) + ')))')
            self.assertEqual(json.loads(result), {'dispatched': True, 'source': source})
            task.run("wait_for_element('[role=dialog] [contenteditable=true]',timeout=10); goto_url('https://www.threads.com/'); wait_for_load()")
