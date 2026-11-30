// Run only inside the agent's evaluation; keep the page's DOM methods untouched.
function savedLookup(doc, origin, selector, paths, predicate, original) {
  function cached() {
    if (doc !== globalThis.document || doc.location.origin !== origin) return null;
    // A site's own implementation may return different nodes or have side effects.
    const native = fn => Function.prototype.toString.call(fn).endsWith('{ [native code] }');
    const methods = Document.prototype;
    const {matches, querySelectorAll} = Element.prototype;
    if (doc.querySelector !== methods.querySelector || !native(methods.querySelector)) return null;
    if (!native(matches) || !native(querySelectorAll)) return null;
    if (predicate && (doc.querySelectorAll !== methods.querySelectorAll || !native(methods.querySelectorAll) ||
        Array !== globalThis.Array || !native(Array.from) || !native(Array.prototype.find) ||
        !native(NodeList.prototype[Symbol.iterator]))) return null;
    const accepts = node => matches.call(node, selector) && (!predicate || predicate(node));
    for (const path of paths) {
      const saved = doc.querySelector(path);
      if (!saved || !accepts(saved)) continue;
      // querySelector and Array.find both choose the first match. Walk the
      // preceding branches only; a new earlier match invalidates the shortcut.
      for (let node = saved; node; node = node.parentElement) {
        if (node !== saved && accepts(node)) return null;
        for (let prev = node.previousElementSibling; prev; prev = prev.previousElementSibling) {
          if (accepts(prev)) return null;
          for (const child of querySelectorAll.call(prev, selector)) {
            if (!predicate || predicate(child)) return null;
          }
        }
      }
      return saved;
    }
    return null;
  }
  try { const el = cached(); if (el) return el; } catch { /* stale selector */ }
  return original();
}
