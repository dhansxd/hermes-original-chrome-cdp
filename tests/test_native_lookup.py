import sys
import unittest


@unittest.skipUnless(sys.platform == 'darwin', 'local Mac catalog')
class NativeLookupTests(unittest.TestCase):
    def rewrite(self, script):
        from native_lookup import rewrite
        return rewrite(script, 'https://www.iana.org', [
            {'name': 'domains', 'selectors': ['header > a:nth-of-type(2)']},
        ])

    def test_preserves_opaque_expressions_and_non_code(self):
        for code in (
            '''document.querySelector('a'); /* el.click() */''',
            '''const field=document.querySelector('input'); other.click(); read(field)''',
            '''jsText = "document.querySelector('a').click()"; el.click()''',
            '''const el = root.querySelector('a'); el.click()''',
            '''document.querySelector(':scope > div').click()''',
            '''[...document.querySelectorAll('a')].find(e => report(e)).click()''',
            '''[...document.querySelectorAll('a')].find(e => e.textContent === dynamic).click()''',
            '''[...document.querySelectorAll('*')].find(e => log(e) && e.textContent === 'Next').click()''',
            '''[...document.querySelectorAll('*')].find(e => e.textContent.replace(/x/, notify) === 'Next').click()''',
            '''const e=document.querySelector('a'); const t=other.closest('button') || e; t.click()''',
            '''const e=document.querySelector('a'); function elsewhere(e){ e.click() }''',
        ):
            with self.subTest(code=code):
                self.assertEqual(self.rewrite(code), code)

    def test_rewrites_only_the_lookup_in_a_native_click(self):
        for query in ("document.querySelector('a[href]')",
                      '''Array.from(document.querySelectorAll("a")).find((el) => el.innerText === "Domains")''',
                      '''[...document.querySelectorAll('a')].find(el => el.textContent.trim() === 'Domains')'''):
            script = f"/* tombol ✓ */ const a = {query}; if (a) {{ a.click(); afterClick(); }}"
            new = self.rewrite(script)
            self.assertIn('function savedLookup', new)
            self.assertIn(query, new)  # the exact fallback
            self.assertTrue(new.endswith('; if (a) { a.click(); afterClick(); }'))

    def test_filter_then_pop_reuses_the_last_label_for_the_original_click(self):
        query = '''[...document.querySelectorAll("span,a,button,[role=button]")].filter(e=>e.textContent.trim()==="Edit profil").pop()'''
        rest = ''';let b=e?.closest("a,button,[role=button]")||e;if(!b)return false;b.click();return true})()'''
        rewritten = self.rewrite('(() => {let e=' + query + rest)
        self.assertIn('function savedLookup', rewritten)
        self.assertIn(query, rewritten)
        self.assertTrue(rewritten.endswith(rest))

    def test_preserves_filter_calls_with_observable_effects(self):
        for query in (
            """const list=[...document.querySelectorAll('a')]; list.pop().click()""",
            """const list=[...document.querySelectorAll('a')].filter(e=>e.textContent==='Domains'); list.pop().click()""",
            """[...document.querySelectorAll('a')].filter((e,i)=>i===0).pop().click()""",
            """[...document.querySelectorAll('a')].filter(e=>/Domains/.test(e.textContent)).pop().click()""",
            """[...document.querySelectorAll('a')].filter(e=>log(e) && e.textContent==='Domains').pop().click()""",
            """[...document.querySelectorAll('a')].filter(e=>e.textContent==='Domains').pop(log()).click()""",
        ):
            with self.subTest(query=query):
                self.assertEqual(self.rewrite(query), query)

    def test_uses_stored_control_for_its_label_and_leaves_the_click_and_return_in_place(self):
        script = r"""const label = [...document.querySelectorAll('main *')].find(n =>
            !n.children.length && n.textContent.trim().replace(/\?$/, '') === 'Continue' && n.getClientRects().length);
            if (!label) return null; const button = label.closest('[role=button]') || label;
            button.click(); return label.textContent;"""
        rewritten = self.rewrite(script)
        self.assertIn('function savedLookup', rewritten)
        self.assertTrue(rewritten.endswith(script[script.index(';'):]))

    def test_resolves_the_element_used_to_calculate_a_pointer_position(self):
        script = r"""const e=[...document.querySelectorAll('main *')].find(e=>e.children.length===0 &&
            /^Continue\?$/.test(e.textContent.trim()) && e.getBoundingClientRect().width>0);
            if(!e)return null; const r=e.getBoundingClientRect(); return [r.x+r.width/2,r.y+r.height/2]"""
        self.assertIn('function savedLookup', self.rewrite(script))
        # A geometry check inside a page read does not make that read a point lookup.
        self.assertEqual(self.rewrite(script.split(';')[0]), script.split(';')[0])
