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
