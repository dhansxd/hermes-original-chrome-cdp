// Used in the owned Chrome document for recording and resolving the same UI control.
(function buttonControls(command, argument) {
  const interactive = 'button,a[href],summary,input:is([type=submit],[type=button],[type=reset]),' +
    '[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[role=switch],[role=option]';
  const normalize = text => (text || '').trim().replace(/\s+/g, ' ');
  function ariaName(el) {
    const root = el.getRootNode();
    const references = (el.getAttribute('aria-labelledby') || '').split(/\s+/)
      .map(id => root.getElementById(id)?.textContent).filter(Boolean).join(' ');
    return normalize(references || el.getAttribute('aria-label'));
  }
  function visibleName(el) {
    return normalize(el.innerText ||
      el.getAttribute('alt') || el.getAttribute('title') ||
      (el.matches('input[type=submit],input[type=reset],input[type=button]') ? el.value : ''));
  }
  function iconName(el) {
    let label = '';
    for (const icon of el.querySelectorAll('svg')) {
      if (icon.closest(interactive) !== el || icon.closest('[hidden],[inert],[aria-hidden="true" i]') ||
          icon.matches('[role=none],[role=presentation]') || !icon.checkVisibility({visibilityProperty:true})) continue;
      const text = ariaName(icon) || normalize(icon.querySelector(':scope > title')?.textContent);
      if (!text) continue;
      if (label && label.toLowerCase() !== text.toLowerCase()) return '';
      label = text;
    }
    return label;
  }
  function hasName(el, wanted) {
    const aria = ariaName(el);
    if (aria.toLowerCase() === wanted) return true;
    const visible = visibleName(el);
    return visible.toLowerCase() === wanted || (!aria && !visible && iconName(el).toLowerCase() === wanted);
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
  function recipe(el, label) {
    let selector;
    if (!ariaName(el) && !visibleName(el)) {
      // A labelled icon can stay the same while a site's navigation or editor moves.
      const role = el.getAttribute('role');
      const owner = CSS.escape(el.localName) + (role ? '[role=' + CSS.escape(role) + ']' : '');
      const candidate = owner + ':has(svg[aria-label=' + CSS.escape(label) + '])';
      const matches = el.getRootNode().querySelectorAll(candidate);
      if (matches.length === 1 && matches[0] === el) selector = candidate;
    }
    const selectors = [selector || path(el)];
    for (let root = el.getRootNode(); root.host; root = root.host.getRootNode()) {
      selectors.unshift(path(root.host));
    }
    const peers = sameNameControls(el, label);
    return {selectors, role: el.getAttribute('role') || el.localName, scope: catalogScope(el, peers)};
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
  function clickPoint(el) {
    const rect = el.getBoundingClientRect();
    const left = Math.max(0, rect.left), right = Math.min(innerWidth, rect.right);
    const top = Math.max(0, rect.top), bottom = Math.min(innerHeight, rect.bottom);
    if (left >= right || top >= bottom) return;
    const x = (left + right) / 2, y = (top + bottom) / 2;
    const root = el.getRootNode();
    const hit = root.elementFromPoint(x, y);
    if (!el.contains(hit)) return;
    const owner = hit.closest(interactive);
    if (owner === el) return {x, y};
    // Another control occupies the middle. Try the exposed sides of the requested control.
    const child = owner.getClientRects().length ? owner.getBoundingClientRect() : hit.getBoundingClientRect();
    const sides = [[x, (child.bottom + bottom) / 2], [x, (top + child.top) / 2],
      [(left + child.left) / 2, y], [(child.right + right) / 2, y]];
    for (const [px, py] of sides) {
      if (px > left && px < right && py > top && py < bottom &&
          root.elementFromPoint(px, py)?.closest(interactive) === el) return {x:px, y:py};
    }
  }
  function scope(el) {
    return el.closest('header,nav,footer,main,dialog,form');
  }
  function sameNameControls(el, label) {
    const wanted = label.toLowerCase();
    return [...el.getRootNode().querySelectorAll(interactive)].filter(other =>
      other.checkVisibility() && hasName(other, wanted));
  }
  function groupTitle(el, neighbors) {
    for (let box = el.parentElement; box && !box.matches('html,body'); box = box.parentElement) {
      if (neighbors.some(other => other !== el && box.contains(other))) break;
      const label = ariaName(box);
      if (label) return label.toLowerCase();
      // Cards often use a leading paragraph as the heading of a group.
      const visibleTitle = selector => [...box.querySelectorAll(selector)].find(node =>
        node.checkVisibility() && !node.closest(interactive) && normalize(node.innerText));
      const title = visibleTitle('h1,h2,h3,h4,h5,h6,legend,[role=heading]') || visibleTitle('p');
      if (title) return normalize(title.innerText).toLowerCase();
      if (box === scope(el)) break;
    }
    return '';
  }
  function catalogScope(el, neighbors) {
    const landmark = scope(el)?.localName || '';
    const title = neighbors.length > 1 && groupTitle(el, neighbors);
    return title ? JSON.stringify([landmark, title]) : landmark;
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
      const saved = globalThis[Symbol.for(argument + ':catalog')];
      const aria = ariaName(el), visible = visibleName(el);
      const label = saved?.requestedElement === el ? saved.requestedName : aria || visible || iconName(el);
      if (saved) delete saved.requestedElement;
      if (!label) return;
      const names = [label, aria, visible].map(value => value.toLowerCase());
      const known = saved?.origin === location.origin && saved.entries.some(entry =>
        names.includes(entry.name) && entry.role === (el.getAttribute('role') || el.localName) &&
        lookup(entry.selectors) === el && (entry.scope === (scope(el)?.localName || '') ||
        entry.scope === catalogScope(el, sameNameControls(el, entry.name))));
      const control = known ? {known:true} : {origin:location.origin, label, ...recipe(el, label)};
      globalThis[argument]?.(JSON.stringify({...control, trusted:event.isTrusted, x:event.clientX, y:event.clientY}));
    }, true);
    return;
  }
  if (argument.origin !== location.origin) return {status:'page_changed'};
  const saved = {origin:argument.origin, entries:argument.entries};
  globalThis[Symbol.for(argument.binding + ':catalog')] = saved;
  const within = argument.within.toLowerCase();
  const equals = el => actionable(el) && hasName(el, argument.target.toLowerCase());
  const inGroup = (el, neighbors) => !within || groupTitle(el, neighbors) === within;
  const hits = new Set();
  for (const entry of argument.entries) {
    const el = lookup(entry.selectors);
    if (!equals(el) || (entry.name !== argument.nameKey && !hasName(el, entry.name)) ||
        (el.getAttribute('role') || el.localName) !== entry.role) continue;
    const peers = sameNameControls(el, argument.target);
    // Pre-context catalogs stored only the landmark. Check the live group before reusing them.
    if (entry.scope !== (scope(el)?.localName || '') && entry.scope !== catalogScope(el, peers)) continue;
    if (!inGroup(el, peers)) continue;
    if (peers.some(other => other !== el && actionable(other) && inGroup(other, peers))) {
      return {status:'ambiguous'};
    }
    hits.add(el);
  }
  let source = 'catalog';
  if (!hits.size) {
    source = 'dom';
    for (const el of all(document)) {
      if (equals(el) && (!within || inGroup(el, sameNameControls(el, argument.target)))) hits.add(el);
    }
  }
  if (hits.size !== 1) return {status:hits.size ? 'ambiguous' : 'not_found'};
  const [el] = hits;
  el.scrollIntoView({block:'nearest', inline:'nearest', behavior:'instant'});
  const point = clickPoint(el);
  if (!point) return {status:'obscured'};
  const {x, y} = point;
  for (let root = el.getRootNode(); root.host; root = root.host.getRootNode()) {
    if (!root.host.contains(root.host.getRootNode().elementFromPoint(x,y))) return {status:'obscured'};
  }
  saved.requestedElement = el;
  saved.requestedName = argument.target;
  return {status:'located', source, x, y};
})
