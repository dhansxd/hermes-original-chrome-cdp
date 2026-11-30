// Used in the owned Chrome document for recording and resolving the same UI control.
(function buttonControls(command, argument) {
  const interactive = 'button,a[href],summary,input:is([type=submit],[type=button],[type=reset]),' +
    '[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[role=switch],[role=option]';
  const normalize = text => (text || '').trim().replace(/\s+/g, ' ');
  function name(el) {
    const root = el.getRootNode();
    const references = (el.getAttribute('aria-labelledby') || '').split(/\s+/)
      .map(id => root.getElementById(id)?.textContent).filter(Boolean).join(' ');
    return normalize(references || el.getAttribute('aria-label') || el.innerText ||
      el.getAttribute('alt') || el.getAttribute('title') ||
      (el.matches('input[type=submit],input[type=reset],input[type=button]') ? el.value : ''));
  }
  function path(el) {
    const pieces = [];
    while (el) {
      let index = 1;
      for (let sib = el.previousElementSibling; sib; sib = sib.previousElementSibling) {
        if (sib.localName === el.localName) index++;
      }
      pieces.unshift(CSS.escape(el.localName) + ':nth-of-type(' + index + ')');
      el = el.parentElement;
    }
    return pieces.join('>');
  }
  function recipe(el) {
    const selectors = [path(el)];
    for (let root = el.getRootNode(); root.host; root = root.host.getRootNode()) {
      selectors.unshift(path(root.host));
    }
    return {selectors, role: el.getAttribute('role') || el.localName, scope: scope(el)?.localName || ''};
  }
  function lookup(selectors) {
    if (!Array.isArray(selectors) || !selectors.length) return;
    let root = document, el;
    for (const selector of selectors) {
      if (typeof selector !== 'string') return;
      try { el = root?.querySelector(selector); } catch { return; }
      root = el?.shadowRoot;
    }
    return el;
  }
  function actionable(el) {
    return el?.matches(interactive) && el.checkVisibility() && !el.matches(':disabled,[aria-disabled=true]');
  }
  function scope(el) {
    return el.closest('header,nav,footer,main,dialog,form');
  }
  function all(root) {
    const matches = [...root.querySelectorAll(interactive)];
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) matches.push(...all(el.shadowRoot));
    }
    return matches;
  }
  if (command === 'observe') {
    const marker = Symbol.for(argument + ':listening');
    if (globalThis[marker]) return;
    globalThis[marker] = true;
    addEventListener('click', event => {
      const el = event.composedPath().find(node => node instanceof Element && node.matches(interactive));
      if (!el || !/^https?:$/.test(location.protocol)) return;
      const label = name(el);
      if (label) globalThis[argument]?.(JSON.stringify({origin:location.origin, label, ...recipe(el),
        trusted:event.isTrusted, x:event.clientX, y:event.clientY}));
    }, true);
    return;
  }
  if (argument.origin !== location.origin) return {status:'page_changed'};
  const equals = el => actionable(el) && name(el).toLowerCase() === argument.target.toLowerCase();
  const hits = new Set();
  for (const entry of argument.entries) {
    const el = lookup(entry.selectors);
    if (equals(el) && (el.getAttribute('role') || el.localName) === entry.role &&
        (scope(el)?.localName || '') === entry.scope) {
      const peers = (scope(el) || el.getRootNode()).querySelectorAll(interactive);
      if ([...peers].some(other => other !== el && equals(other))) return {status:'ambiguous'};
      hits.add(el);
    }
  }
  let source = 'catalog';
  if (!hits.size) {
    source = 'dom';
    for (const el of all(document)) if (equals(el)) hits.add(el);
  }
  if (hits.size !== 1) return {status:hits.size ? 'ambiguous' : 'not_found'};
  const [el] = hits;
  el.scrollIntoView({block:'nearest', inline:'nearest', behavior:'instant'});
  const rect = el.getBoundingClientRect();
  const x = (Math.max(rect.left, 0) + Math.min(rect.right, innerWidth)) / 2;
  const y = (Math.max(rect.top, 0) + Math.min(rect.bottom, innerHeight)) / 2;
  const hit = el.getRootNode().elementFromPoint(x,y);
  if (!el.contains(hit)) return {status:'obscured'};
  for (let root = el.getRootNode(); root.host; root = root.host.getRootNode()) {
    if (!root.host.contains(root.host.getRootNode().elementFromPoint(x,y))) return {status:'obscured'};
  }
  return {status:'located', source, x, y};
})
