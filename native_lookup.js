// Run only inside the agent's evaluation; keep the page's DOM methods untouched.
function savedLookup(doc, origin, selector, paths, regexHint, predicate, original, lastMatch) {
  function cached() {
    if (doc !== globalThis.document || doc.location.origin !== origin) return null;
    // A site's own implementation may return different nodes or have side effects.
    const native = fn => Function.prototype.toString.call(fn).endsWith('{ [native code] }');
    const methods = Document.prototype;
    const {matches, querySelectorAll} = Element.prototype;
    if (doc.querySelector !== methods.querySelector || !native(methods.querySelector)) return null;
    if (!native(matches) || !native(querySelectorAll)) return null;
    if (predicate && (doc.querySelectorAll !== methods.querySelectorAll || !native(methods.querySelectorAll) ||
        Array !== globalThis.Array || !native(Array.from) ||
        !native(NodeList.prototype[Symbol.iterator]) || !native(String.prototype.trim))) return null;
    if (predicate && !lastMatch && (!native(Array.prototype.find) ||
        !native(Element.prototype.getClientRects) || !native(Element.prototype.getBoundingClientRect) ||
        !native(String.prototype.replace) ||
        !native(RegExp.prototype[Symbol.replace]) || !native(RegExp.prototype.exec) ||
        !native(RegExp.prototype.test))) return null;
    // Limit the native selector to the branches before the catalog target.
    // The branch containing the target is followed directly, never queried in full.
    function* through(target) {
      const chain = [];
      for (let node = target; node; node = node.parentElement) chain.push(node);
      for (const node of chain.reverse()) {
        for (let sibling = node.parentElement?.firstElementChild; sibling && sibling !== node;
             sibling = sibling.nextElementSibling) {
          if (matches.call(sibling, selector)) yield sibling;
          yield* querySelectorAll.call(sibling, selector);
        }
        if (matches.call(node, selector)) yield node;
      }
    }
    if (regexHint !== null) {
      // RegExp exposes the last successful match to page code. Run the author's
      // predicate once per inspected node, in document order, even on a cache miss.
      const anchors = new Set();
      for (const path of paths) {
        const control = doc.querySelector(path);
        if (!control) continue;
        const hint = regexHint || (control.innerText || control.textContent || '').trim().toLowerCase();
        if (!hint) continue;
        const consider = node => {
          if ((node.textContent || '').toLowerCase().includes(hint)) anchors.add(node);
        };
        if (matches.call(control, selector)) consider(control);
        for (const node of querySelectorAll.call(control, selector)) consider(node);
      }
      if (!anchors.size) return null;
      const last = [...anchors].reduce((a, b) =>
        a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? b : a);
      return () => {
        let inspected = 0;
        for (const node of through(last)) {
          inspected++;
          if (predicate(node)) return node;
        }
        // Finish the original search after the checked prefix on a stale hint.
        const rest = methods.querySelectorAll.call(doc, selector);
        for (let i = inspected; i < rest.length; i++) {
          if (predicate(rest[i])) return rest[i];
        }
        return undefined;
      };
    }
    const accepts = node => matches.call(node, selector) && (!predicate || predicate(node));
    if (lastMatch) {
      if (!native(Array.prototype.filter) || !native(Array.prototype.pop) ||
          !native(Object.getOwnPropertyDescriptor(Node.prototype, 'textContent').get)) return null;
      let saved = null;
      for (const path of paths) {
        const control = doc.querySelector(path);
        if (!control) continue;
        // A label inside the recorded control can be the last match, even when
        // the control's own text also matches.
        const children = querySelectorAll.call(control, selector);
        let candidate = null;
        for (let i = children.length - 1; i >= 0; i--) {
          if (predicate(children[i])) { candidate = children[i]; break; }
        }
        if (!candidate && accepts(control)) candidate = control;
        if (candidate && (!saved || (saved.compareDocumentPosition(candidate) & Node.DOCUMENT_POSITION_FOLLOWING))) {
          saved = candidate;
        }
      }
      if (!saved) return null;
      // A later matching element takes precedence over every catalog entry.
      const remaining = doc.createTreeWalker(doc, NodeFilter.SHOW_ELEMENT);
      remaining.currentNode = saved;
      for (let node = remaining.nextNode(); node; node = remaining.nextNode()) {
        if (accepts(node)) return null;
      }
      return saved;
    }
    for (const path of paths) {
      const control = doc.querySelector(path);
      if (!control) continue;
      // A click on a nested label records its interactive ancestor. Return the
      // original matching label so closest(), click() and any later reads see it.
      let saved = control;
      if (!accepts(saved)) {
        const children = querySelectorAll.call(control, selector);
        saved = predicate ? Array.prototype.find.call(children, predicate) : children[0];
        if (!saved) continue;
      }
      // querySelector and Array.find both choose the first match. Walk the
      // preceding branches only; a new earlier match invalidates the shortcut.
      for (const node of through(saved)) {
        if (node === saved) break;
        if (!predicate || predicate(node)) return null;
      }
      return saved;
    }
    return null;
  }
  let hit;
  try { hit = cached(); } catch { /* stale selector */ }
  return typeof hit === 'function' ? hit() : hit || original();
}
