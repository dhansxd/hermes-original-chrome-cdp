"""Exercise the public Hermes dispatcher against real sites in an isolated Hermes home."""
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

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
    count=js("Array.from(document.querySelectorAll('button')).filter(e=>e.checkVisibility() && e.innerText.trim()==='Create new').length")
    if count >= 2: break
    time.sleep(.5)
assert count >= 2, 'expected repeated Create new buttons'""")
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
        with sqlite3.connect(catalog.path) as db:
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
