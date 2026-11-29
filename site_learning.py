"""Local controls learned from confirmed clicks in owned Chrome pages."""
from collections import deque
from contextlib import closing, contextmanager, suppress
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from textwrap import indent
from urllib.parse import urlsplit

if __package__:
    from .site_popups import NOTICE
    from .catalog_files import button_text, matches_target, origin_name, validate_catalog
else:
    from site_popups import NOTICE
    from catalog_files import button_text, matches_target, origin_name, validate_catalog


LEARNED_ACTIONS = ('list_learned_controls', 'click')
STATES = ('aria-expanded', 'aria-pressed', 'aria-checked', 'aria-selected')

# A named item may be opened through its body or icon.
ITEM_SELECTOR = '[role=group][aria-label],article[aria-label],[role=listitem][aria-label]'

BUTTONS = r"""
// Match interactive HTML and ARIA controls by the name exposed to the user.
const selector = 'button,summary,label[for],input:is([type=submit],[type=button],[type=reset],'
    + '[type=checkbox],[type=radio],[type=image]),[role=button],[role=link],[role=tab],'
    + '[role=menuitem],[role=menuitemcheckbox],[role=menuitemradio],[role=option],[role=switch],'
    + '[role=checkbox],[role=radio],[role=treeitem],[role=combobox],[tabindex],[onclick],'
    + '[aria-expanded],[aria-pressed],[aria-checked],[aria-selected],[aria-haspopup]';
const linkSelector = 'a[href]';
const cleanName = text => (text || '').trim().replace(/\s+/g, ' ');
const names = element => {
    const refs = (element.getAttribute('aria-labelledby') || '').trim().split(/\s+/).filter(Boolean);
    const root = element.getRootNode();
    const referenced = refs.map(id => root.getElementById(id)?.textContent || '').join(' ');
    const formLabel = [...(element.labels || [])].map(node => node.innerText || node.textContent).join(' ');
    const actionValue = element.matches('input:is([type=button],[type=reset],[type=submit])') ? element.value : '';
    let accessibleText = '';
    if (element.querySelector('[aria-hidden=true]')) {
        const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
        const words = [];
        for (let word; (word = walker.nextNode());) {
            if (!word.parentElement?.closest('[aria-hidden=true]')) words.push(word.textContent);
        }
        accessibleText = words.join(' ');
    }
    return [referenced, element.getAttribute('aria-label'), formLabel, actionValue,
        element.innerText, element.getAttribute('alt'), element.getAttribute('title'),
        element.querySelector('svg title')?.textContent, element.textContent, accessibleText].map(cleanName).filter(Boolean);
};
const label = element => names(element)[0] || '';
const visible = element => {
    if (!element.isConnected || !element.getClientRects().length ||
        element.closest('[inert],[hidden],[aria-hidden="true"]')) return false;
    const style = getComputedStyle(element);
    return style.visibility === 'visible' && style.display !== 'none';
};
const usable = element => visible(element) && !element.matches(':disabled,[aria-disabled="true"]');
const sameTabHref = link => {
    if (!link.matches(linkSelector) || link.hasAttribute('download')) return null;
    const target = link.target || document.querySelector('base[target]')?.target || '_self';
    if (target.toLowerCase() !== '_self' || !['http:', 'https:'].includes(link.protocol) ||
        !link.hostname || link.username || link.password) return null;
    return link.href;
};
const linkPath = element => {
    if (!sameTabHref(element)) return null;
    return element.origin === location.origin && element.pathname !== location.pathname &&
        !element.search && !element.hash && element.pathname.length <= 2048 ? element.pathname : null;
};
const formSubmission = button => {
    const link = button.matches(linkSelector);
    const form = link ? button.closest('form') : button.form;
    if (!form || (!link && !['submit','image'].includes(button.type))) return null;
    const target = button.getAttribute('formtarget') || form.getAttribute('target') || document.querySelector('base[target]')?.target || '_self';
    const method = (button.getAttribute('formmethod') || form.getAttribute('method') || 'get').toLowerCase();
    if (target.toLowerCase() !== '_self' || method === 'dialog') return null;
    try {
        const raw = button.getAttribute('formaction') ?? form.getAttribute('action');
        const action = new URL(raw || document.URL, document.baseURI);
        if (action.origin !== location.origin) return null;
        action.hash = '';
        return {action:action.href, method:method === 'post' ? 'post' : 'get', path:action.pathname};
    } catch { return null; }
};
const formDestination = button => {
    if (!button.form || !(button.form.hasAttribute('action') || button.hasAttribute('formaction'))) return null;
    return formSubmission(button)?.path || null;
};
const panelId = element => {
    const id = element.getAttribute('aria-controls') || element.getAttribute('popovertarget') || '';
    return id.length <= 128 && id && !/\s/.test(id) ? id : null;
};
const panelVisible = id => {
    const panels = document.querySelectorAll('#' + CSS.escape(id));
    return panels.length === 1 && usable(panels[0]);
};
const customLeaf = node => !node.childElementCount &&
    (typeof node.onclick === 'function' || getComputedStyle(node).cursor === 'pointer');

function matchingControl(kind, text, available = usable) {
    const wanted = cleanName(text).toLowerCase();
    if (!wanted) return [];
    const matchesName = element => names(element).some(name => name.toLowerCase() === wanted);
    const search = (root, results, custom) => {
        for (const node of root.querySelectorAll(kind)) {
            if (available(node) && matchesName(node)) results.push(node);
        }
        for (const node of root.querySelectorAll('*')) {
            if (node.shadowRoot) search(node.shadowRoot, results, custom);
            // A custom control may attach its listener via JS without a role or tabindex.
            // Only inspect styling for leaf text that already matches the requested name.
            if (kind !== linkSelector && !node.matches(kind) && node.childElementCount === 0 &&
                cleanName(node.textContent).toLowerCase() === wanted && available(node) &&
                customLeaf(node)) custom.push(node);
        }
    };
    const results = [], custom = [];
    search(document, results, custom);
    // A custom-element wrapper and its native button can expose the same name.
    // Keep separate buttons distinct, including siblings inside the same wrapper.
    const native = 'button,input,a[href],select,textarea';
    const matches = results.length ? results.filter(node => {
        if (node.localName.includes('-') && results.some(inner => inner !== node &&
            node.contains(inner) && inner.matches(native))) return false;
        // A selection indicator inside a named link is part of its owner's click.
        return node.matches(native + ',[role],[tabindex],[onclick]') ||
            !results.some(owner => owner !== node && owner.matches(native) && owner.contains(node));
    }) : custom;
    if (matches.length > 1) {
        const foreground = matches.filter(node => node.closest('[role=menu],dialog[open],[aria-modal=true]'));
        if (foreground.length) return foreground;
    }
    return matches;
}
// An item can open a detail view from its body while its child buttons perform other actions.
const itemSelector = ITEM_SELECTOR;
const itemMarkers = item => [...item.querySelectorAll('[role=img],img,svg title')]
    .filter(icon => {
        const action = icon.closest(selector + ',' + linkSelector);
        return icon.closest(itemSelector) === item && icon.getClientRects().length &&
            (!action || action === item || !item.contains(action));
    })
    .map(icon => cleanName(icon.getAttribute('alt') || icon.textContent))
    .filter(text => text && text.length <= 100);
const matchingItems = name => [...document.querySelectorAll(itemSelector)].filter(item =>
    usable(item) && (cleanName(item.getAttribute('aria-label')) === name || itemMarkers(item).includes(name)));
const itemOpened = (item, origin, path) => location.origin === origin &&
    location.pathname !== path && !visible(item) && {state:'item-opened', value:'route'};
// Reuse only a unique, usable element that still has its recorded identity.
function catalogButton(entry) {
    if (entry.state === 'item-opened') {
        const items = matchingItems(entry.label);
        return items.length === 1 ? items[0] : null;
    }
    if (entry.cardHint) {
        const found = findHint({target: entry.cardTitle, hints: [entry.cardHint]});
        return found.length === 1 ? found[0][0] : null;
    }
    const kind = entry.state === 'clicked' ? selector + ',' + linkSelector
        : ['navigation','link-entry'].includes(entry.state) ? linkSelector : selector;
    const candidates = entry.selector ? [...document.querySelectorAll(entry.selector)].filter(node =>
        usable(node) && (entry.label ? names(node).includes(entry.label) : !label(node)))
        : matchingControl(kind, entry.label);
    if (candidates.length !== 1 || candidates[0].id !== entry.element_id) return null;
    return entry.selector || names(candidates[0]).includes(entry.label) ? candidates[0] : null;
}
const knownLink = entry => {
    if (entry.selector || entry.cardHint) return catalogButton(entry);
    const candidates = matchingControl(linkSelector, entry.label);
    return candidates.length === 1 && candidates[0].id === entry.element_id ? candidates[0] : null;
};
// A repeated control is identified by the requested item's text in its surrounding row.
const folded = value => cleanName(value).toLowerCase();
const hasItem = (text, item) => {
    const escaped = item.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return new RegExp('(?:^|[^\\p{L}\\p{N}\\p{M}])' + escaped + '(?:$|[^\\p{L}\\p{N}\\p{M}])', 'u').test(text);
};
function rowText(button, selector, depth) {
    let scope = button;
    for (let n = 0; scope && n < depth; n++) scope = scope.parentElement;
    if (!scope || scope === document.body || scope === document.documentElement ||
        scope.querySelectorAll(selector).length !== 1) return '';
    return folded(scope.innerText);
}
function scopedButtons(hint, target) {
    const [prefix, suffix] = hint.target.split('{item}').map(text => text.toLowerCase());
    const name = folded(target);
    if (!name.startsWith(prefix) || !name.endsWith(suffix)) return [];
    const item = name.slice(prefix.length, suffix ? -suffix.length : undefined).trim();
    if (!item) return [];
    return [...document.querySelectorAll(hint.selector)].filter(button =>
        usable(button) && hasItem(rowText(button, hint.selector, hint.scope_depth), item));
}

function visualLocator(button) {
    const tag = button.localName;
    const selectors = [];
    const attr = name => '[' + name + '=' + CSS.escape(button.getAttribute(name)) + ']';
    for (const name of ['data-testid','data-test','data-qa']) {
        if (button.getAttribute(name)) selectors.push(tag + attr(name));
    }
    if (button.id) selectors.push('#' + CSS.escape(button.id));
    const popup = button.closest('[aria-haspopup]');
    if (popup) {
        const path = [];
        for (let node = button; node !== popup; node = node.parentElement) path.unshift(node.localName);
        path.unshift(popup.localName + '[aria-haspopup=' + CSS.escape(popup.getAttribute('aria-haspopup')) + ']');
        selectors.push(path.join(' > '));
    }
    selectors.push(button.hasAttribute('role') ? tag + attr('role') : tag);
    // Snapshot the clicked row during the event. The menu can change the DOM before Chrome returns.
    const options = [];
    let unique;
    for (const selector of new Set(selectors)) {
        const matches = [...document.querySelectorAll(selector)].filter(usable);
        if (!matches.includes(button)) continue;
        if (matches.length === 1) {
            if (!unique && (selector.startsWith('#') || selector.startsWith(tag + '[data-'))) unique = selector;
            continue;
        }
        let previousText;
        let scope = button.parentElement;
        for (let depth = 1; scope && scope !== document.body; depth++, scope = scope.parentElement) {
            if (scope.querySelectorAll(selector).length !== 1) break;
            const text = folded(scope.innerText);
            if (text && text !== previousText) {
                const others = matches.filter(other => other !== button).map(other => rowText(other, selector, depth));
                options.push({selector, depth, text, others});
            }
            previousText = text;
        }
    }
    return target => {
        const words = cleanName(target).split(' ');
        for (let size = words.length - 1; size > 0; size--) {
            for (let i = 0; i + size <= words.length; i++) {
                const item = folded(words.slice(i, i + size).join(' '));
                const template = [...words.slice(0,i), '{item}', ...words.slice(i+size)].join(' ');
                for (const {selector, depth, text, others} of options) {
                    if (hasItem(text, item) && !others.some(other => hasItem(other, item))) {
                        return {target:template, selector, scope_depth:depth};
                    }
                }
            }
        }
        return unique ? {target, selector:unique} : null;
    };
}
function findHint(request) {
    const found = new Map();
    for (const hint of request.hints) {
        const kind = hint.link ? linkSelector : selector + ',' + linkSelector;
        let candidates;
        try {
            if (hint.scope_depth) {
                for (const button of scopedButtons(hint, request.target)) found.set(button, hint);
                continue;
            }
            if (hint.card) {
                const cards = [...document.querySelectorAll(hint.card)].filter(card => {
                    const title = card.querySelector(hint.title);
                    return title && visible(title) && cleanName(title.textContent) === request.target;
                });
                if (cards.length === 1) {
                    const links = [...cards[0].querySelectorAll(hint.selector)].filter(node => usable(node) && linkPath(node));
                    if (links.length === 1) found.set(links[0], hint);
                }
                continue;
            }
            if (hint.selector === itemSelector && hint.label) {
                for (const item of matchingItems(hint.label)) found.set(item, hint);
                continue;
            }
            candidates = hint.selector
                ? [...document.querySelectorAll(hint.selector)].filter(node => usable(node) &&
                    (!hint.label || names(node).includes(hint.label)))
                : matchingControl(kind, hint.label);
        } catch (error) {
            if (error.name !== 'SyntaxError') throw error;
            continue;
        }
        for (const node of candidates) {
            if (!found.has(node)) found.set(node, hint);
        }
    }
    return [...found];
}
const unobscured = element => {
    let rect = element.getBoundingClientRect();
    let x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
    let clipped = x < 0 || x >= innerWidth || y < 0 || y >= innerHeight;
    for (let parent = element.parentElement; !clipped && parent; parent = parent.parentElement) {
        const bounds = parent.getBoundingClientRect(), style = getComputedStyle(parent);
        clipped = (style.overflowX !== 'visible' && (x < bounds.left || x >= bounds.right)) ||
                  (style.overflowY !== 'visible' && (y < bounds.top || y >= bounds.bottom));
    }
    if (clipped) {
        element.scrollIntoView({block:'center', inline:'nearest', behavior:'instant'});
        rect = element.getBoundingClientRect();
        x = rect.left + rect.width / 2;
        y = rect.top + rect.height / 2;
    }
    let top = document.elementFromPoint(x, y);
    while (top && !element.contains(top) && top.shadowRoot) {
        const next = top.shadowRoot.elementFromPoint(x, y);
        if (next === top) break;
        top = next;
    }
    return element.contains(top);
};
const visibleMatching = selector => [...document.querySelectorAll(selector)].some(visible);

const surfaceRoles = ['dialog', 'alertdialog', 'menu', 'listbox', 'tree', 'grid', 'tablist', 'toolbar'];
const surfaces = 'dialog,[popover],[id],' + surfaceRoles.map(role => `[role=${role}]`).join(',');
const surfaceSelector = key => {
    const split = key.indexOf(':');
    const kind = key.slice(0, split), value = CSS.escape(key.slice(split + 1));
    return {id: '#' + value, role: '[role=' + value + ']', tag: value}[kind];
};
const surfaceElement = key => {
    const query = surfaceSelector(key);
    const elements = query ? document.querySelectorAll(query) : [];
    return elements.length === 1 ? elements[0] : null;
};
const surfaceKey = element => {
    const role = element.getAttribute('role');
    const keys = [];
    if (/^[\w:.-]{1,128}$/.test(element.id)) keys.push('id:' + element.id);
    if (surfaceRoles.includes(role)) keys.push('role:' + role);
    if (element.localName === 'dialog' || /^[a-z][a-z\d]*-[a-z\d-]+$/.test(element.localName)) {
        keys.push('tag:' + element.localName);
    }
    return keys.find(key => surfaceElement(key) === element);
};
const surfaceVisible = element => visible(element) &&
    element.checkVisibility({visibilityProperty:true, opacityProperty:true});
// A site can keep its portal container mounted after its controls have closed.
const surfaceOpen = e => surfaceVisible(e) && (e.matches('dialog,[popover]') ||
    surfaceRoles.includes(e.getAttribute('role')) ||
    [...e.querySelectorAll(selector + ',' + linkSelector + ',input,textarea,select')].some(visible));
const visibleSurfaces = () => new Map([...document.querySelectorAll(surfaces)]
    .filter(surfaceOpen)
    .map(e => [surfaceKey(e), e]).filter(([key]) => key));

function observeVisibility(button) {
    const origin = location.origin, path = location.pathname;
    const before = visibleSurfaces();
    const alreadyVisible = new Set(before.values());
    let containing;
    for (let node = button.parentElement; node && node !== document.body; node = node.parentElement) {
        const key = surfaceKey(node);
        if (key && before.get(key) === node) { containing = key; break; }
    }
    return () => {
        if (location.origin !== origin || location.pathname !== path) return null;
        if (containing && !surfaceOpen(before.get(containing))) {
            const current = surfaceElement(containing);
            if (!current || !surfaceOpen(current)) return {state:'ui-hidden', value:containing};
        }
        if (!button.isConnected) return null;
        const added = [...visibleSurfaces()].filter(([key, e]) =>
            !before.has(key) && !alreadyVisible.has(e) && !e.contains(button));
        const roots = added.filter(([, node]) => !added.some(([, other]) => other !== node && other.contains(node)));
        return roots.length === 1 ? {state:'ui-shown', value:roots[0][0]} : null;
    };
}

// Record a change in the UI, never the message or the business outcome it describes.
function observeFeedback(button) {
    const notices = '[role=status],[role=alert],output,[aria-live=polite],[aria-live=assertive]';
    const messages = () => new Set([...document.querySelectorAll(notices)]
        .filter(surfaceVisible).map(node => cleanName(node.innerText)).filter(text => text && text.length <= 1024));
    const before = messages();
    const name = label(button);
    const origin = location.origin, path = location.pathname;
    // A multi-step dialog can keep the same Next button throughout the form.
    const dialog = button.closest('dialog,[role=dialog],[aria-modal=true]');
    const dialogHeading = () => {
        const headings = [...dialog.querySelectorAll('h1,h2,[role=heading]')].filter(surfaceVisible);
        return headings.length === 1 ? cleanName(headings[0].textContent) : '';
    };
    const peers = () => [...dialog.querySelectorAll(selector)].filter(surfaceVisible)
        .map(label).filter(value => value && value !== name);
    const heading = dialog && dialogHeading();
    const previousPeers = heading && new Set(peers());
    // Some editors have no accessible status region. Observe the smallest
    // visible group with another control so a removed button alone is insufficient.
    let group;
    for (let node = button.parentElement; node && !node.matches('html,body,main,[role=main]'); node = node.parentElement) {
        if ([...node.querySelectorAll(selector)].some(peer =>
            !peer.contains(button) && !button.contains(peer) && surfaceVisible(peer))) {
            group = node;
            break;
        }
    }
    // A composer can stay mounted after submit. Both the reset field and disabled
    // submit control must be observed in the original group, without intervening input.
    let editor, composer;
    const fields = '[contenteditable=true],textarea';
    for (let node = button.parentElement; node && !node.matches('main,body,html,[role=main]'); node = node.parentElement) {
        const candidates = [...node.querySelectorAll(fields)].filter(visible);
        if (candidates.length) {
            if (candidates.length === 1) { composer = node; editor = candidates[0]; }
            break;
        }
    }
    const hasDraft = field => Boolean(field && (field.value ?? field.textContent ?? '').trim());
    const submitted = hasDraft(editor);
    const only = nodes => nodes.length === 1 ? nodes[0] : null;
    return () => {
        if (submitted && composer.isConnected && location.origin === origin && location.pathname === path) {
            const field = composer.contains(editor) ? editor : only([...composer.querySelectorAll(fields)].filter(visible));
            const trigger = composer.contains(button) ? button : only([...composer.querySelectorAll(selector)]
                .filter(node => surfaceVisible(node) && label(node) === name));
            if (field && surfaceVisible(field) && !hasDraft(field) && !field.matches('[aria-invalid=true]') &&
                trigger && surfaceVisible(trigger) && trigger.matches(':disabled,[aria-disabled=true]')) {
                return {state:'control-feedback', value:'composer-reset'};
            }
        }
        if (heading && dialog.isConnected && location.origin === origin && location.pathname === path) {
            const current = dialogHeading();
            if (current && current !== heading && peers().some(peer => !previousPeers.has(peer))
                    && ![...dialog.querySelectorAll('[aria-invalid=true]')].some(surfaceVisible)) {
                return {state:'control-feedback', value:'dialog-step'};
            }
        }
        if (surfaceVisible(button)) return null;
        if ([...document.querySelectorAll('[aria-invalid=true]')].some(surfaceVisible)) return null;
        const added = [...messages()].filter(text => !before.has(text));
        // A framework may replace a button node while leaving the same control on screen.
        const groupClosed = group && location.origin === origin && location.pathname === path && !surfaceVisible(group);
        if ((!groupClosed && added.length !== 1) || matchingControl(selector, name, visible).length) return null;
        return {state:'control-feedback', value:added.length === 1 ? 'replaced' : 'group-closed'};
    };
}

async function awaitEffect(check) {
    const deadline = performance.now() + 1400;
    let proof = check();
    while (!proof && performance.now() < deadline) {
        await new Promise(resolve => setTimeout(resolve, 65));
        proof = check();
    }
    return proof;
}
""".replace("ITEM_SELECTOR", json.dumps(ITEM_SELECTOR))

_OBSERVER = r"""
(() => {
    if (window !== window.top || globalThis.hermesLearningStarted ||
        typeof globalThis[BINDING] !== 'function') return;
    globalThis.hermesLearningStarted = true;
    const states = STATES;
    const documentId = crypto.getRandomValues(new Uint32Array(2)).join('-');
    let sequence = 0;
    let pending = null;
    let late = null;
    const forget = () => { late = null; };
    for (const name of ['pointerdown','keydown','input','pagehide']) {
        window.addEventListener(name, forget, {capture:true, passive:true});
    }
    // Keep one edited field in this document only. A subsequent visit can
    // prove its save when the linked detail view displays the changed value.
    let edit = null;
    window.addEventListener('pagehide', () => { edit = null; });
    const submitControls = 'button,[role=button],input[type=submit]';
    const valueOf = e => e.localName === 'textarea' ? e.value : e.innerText;
    const normalized = text => text.trim().replace(/\s+/g, ' ');
    window.addEventListener('beforeinput', event => {
        const field = event.target;
        if (!event.isTrusted || !(field instanceof HTMLElement)) return;
        const form = field.closest('form,[role=form]');
        if (!(field.matches('textarea') || field.isContentEditable) || !form ||
            field.closest('[autocomplete*=password i],[autocomplete=one-time-code i]') ||
            form.querySelector('input[type=password]')) {
            edit = null;
            return;
        }
        if (edit?.field !== field) {
            const disabled = [...form.querySelectorAll(submitControls)]
                .filter(action => action.matches(':disabled,[aria-disabled=true]')).map(label);
            edit = {field, before:valueOf(field), disabled};
        }
    }, {capture:true, passive:true});
    const linksTo = (root, url) => [...root.querySelectorAll('a[href]')]
        .some(link => link.href === url && visible(link));
    function changedField(button, edited) {
        if (!edited) return null;
        const form = edited.field.closest('form,[role=form]');
        if (!form || !(button.form === form || form.contains(button)) ||
            !button.matches(submitControls) || button.type === 'reset') return null;
        if (!formSubmission(button)) {
            const actions = [...form.querySelectorAll(submitControls)].filter(usable);
            const enabledByEdit = actions.filter(action => edited.disabled.includes(label(action)));
            const candidates = enabledByEdit.length ? enabledByEdit : actions;
            if (candidates.length !== 1 || candidates[0] !== button) return null;
        }
        const text = normalized(valueOf(edited.field));
        if (!text || text === normalized(edited.before)) return null;
        const source = location.href;
        return destination => {
            if (source === destination || new URL(destination).origin !== location.origin ||
                !linksTo(document, destination)) return null;
            return {source, destination, text, documentId};
        };
    }
    globalThis[BINDING + 'Departure'] = (id, url) =>
        late?.id === id && late.changed ? late.changed(url) : null;
    let interacted = false;
    for (const name of ['pointerdown', 'keydown', 'beforeinput', 'click']) {
        window.addEventListener(name, () => { interacted = true; }, {capture:true, passive:true});
    }
    let dirty = true, verified = false, observer;
    globalThis[BINDING + 'Readback'] = proof => {
        if (interacted || location.href !== proof.destination || documentId === proof.documentId) return false;
        if (verified) return true;
        const root = document.querySelector('main,[role=main]') || document.body;
        if (!root) return null;
        if (!observer) {
            observer = new MutationObserver(() => { dirty = true; });
            observer.observe(document, {subtree:true, childList:true, attributes:true, characterData:true});
        }
        if (!dirty) return null;
        dirty = false;
        if (!linksTo(root, proof.source)) return null;
        const seen = new Set();
        const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
        while (walker.nextNode()) {
            if (!walker.currentNode.textContent.trim()) continue;
            for (let el = walker.currentNode.parentElement; el && el !== root && !seen.has(el); el = el.parentElement) {
                seen.add(el);
                if (el.closest('form,input,textarea,[contenteditable],nav,script,style,template')) break;
                if (!visible(el)) continue;
                const text = normalized(el.innerText || '');
                if (text.length > proof.text.length) break;
                if (text === proof.text) {
                    observer.disconnect();
                    verified = location.href === proof.destination && !interacted;
                    return verified;
                }
            }
        }
        return null;
    };
    globalThis[BINDING + 'Late'] = id => {
        if (late?.id !== id) return false;
        const proof = late.inspect();
        if (proof) forget();
        return proof;
    };
    globalThis[BINDING + 'Effect'] = (id, target) => {
        if (pending?.id !== id) return null;
        const {inspect} = pending;
        pending = null;
        return inspect(target);
    };
    const locationKey = () => [location.origin, location.pathname];
    const send = result => globalThis[BINDING](JSON.stringify(result));
    const reportLocation = () => send({url:locationKey()});
    reportLocation();
    window.navigation?.addEventListener('currententrychange', reportLocation);
    window.addEventListener('click', event => {
        const edited = edit;
        edit = null;
        forget();
        // A pointer click is learned only when the relay matches it to native CDP input.
        if (event.isTrusted && (event.button !== 0 || event.detail !== 1)) return;
        const pointer = {};
        if (event.isTrusted) {
            pointer.points = [[event.clientX, event.clientY]];
            const viewport = window.visualViewport;
            if (viewport && (viewport.offsetLeft || viewport.offsetTop)) {
                pointer.points.push([event.clientX - viewport.offsetLeft,
                                     event.clientY - viewport.offsetTop]);
            }
        }
        const path = event.composedPath().filter(node => node instanceof Element);
        const item = path.find(node => node.matches(itemSelector));
        const control = path.find(node => node.matches(selector + ',' + linkSelector));
        const bodyClick = item && (!control || !item.contains(control));
        const button = bodyClick ? item : control || path.find(customLeaf);
        if (!button || !usable(button)) return;
        const text = bodyClick ? cleanName(item.getAttribute('aria-label')) : label(button);
        if (text.length > 100 || button.id.length > 128) return;
        const destination = linkPath(button);
        const kind = destination ? linkSelector : selector;
        if (!bodyClick && !button.matches(kind) && (button.matches(linkSelector) || !customLeaf(button))) return;
        const matches = bodyClick ? matchingItems(text) : matchingControl(kind, text);
        const url = locationKey();
        const element = button.id;
        const id = documentId + '-' + (++sequence);
        const observation = event.isTrusted ? id : null;
        if (!text || matches.length !== 1 || matches[0] !== button) {
            if (!observation) return;
            const locator = visualLocator(button);
            pending = {id, inspect:target => target ? {hint:locator(target)} : null};
            send({url, label:'', element:'', state:'', value:'', observation, ...pointer});
            return;
        }
        if (destination) {
            if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            const receipt = observation ? {observation, ...pointer} : {};
            send({url, label:text, element, state:'navigation', value:destination, ...receipt});
            return;
        }
        const before = states.map(name => button.getAttribute(name));
        const panel = panelId(button);
        const panelWasHidden = panel && !panelVisible(panel);
        const inspect = () => {
            if (!button.isConnected || url[0] !== location.origin || url[1] !== location.pathname) return null;
            for (const [index, name] of states.entries()) {
                const after = button.getAttribute(name);
                if (['true', 'false'].includes(before[index]) &&
                    ['true', 'false'].includes(after) && before[index] !== after) {
                    return {state:name, value:after};
                }
            }
            if (panelWasHidden && panelId(button) === panel && panelVisible(panel)) {
                return {state:'panel-visible', value:panel};
            }
            return null;
        };
        const feedback = bodyClick ? () => itemOpened(item, url[0], url[1]) : observeFeedback(button);
        const visibility = bodyClick ? null : observeVisibility(button);
        const effect = bodyClick ? feedback : () => inspect() || feedback() || visibility();
        late = {id, inspect:effect, changed:changedField(button, edited)};
        if (!observation) send({url, label:text, element, watch:id});
        if (observation) {
            // Match the target during the click. The relay checks its effect after the release.
            if (bodyClick) pointer.itemMarkers = [...new Set(itemMarkers(item))]
                .filter(marker => matchingItems(marker).length === 1).slice(0, 12);
            pending = {id:observation, inspect:() => awaitEffect(() => late?.id === id && effect())};
            send({url, label:text, element, state:'', value:'', observation, ...pointer});
        } else {
            queueMicrotask(() => {
                const proof = inspect() || {state:'', value:''};
                if (button.isConnected && url[0] === location.origin && url[1] === location.pathname) {
                    send({url, label:text, element, ...proof});
                }
            });
        }
    }, {capture:true, passive:true});
})()
"""

_FIND_LINK = r"""
((entry, origin, path) => {
    if (location.origin !== origin || location.pathname !== path) return null;
    const element = knownLink(entry);
    return element && linkPath(element);
})(ENTRY, ORIGIN, ROUTE)
"""

_DESCRIBE_LINKS = r"""
((entries, origin, path) => {
    if (location.origin !== origin || location.pathname !== path) return {};
    const clean = text => text.trim().replace(/\s+/g, ' ');
    return Object.fromEntries(entries.flatMap(entry => {
        const element = knownLink(entry);
        const destination = element && linkPath(element);
        if (!destination) return [];
        const references = (element.getAttribute('aria-labelledby') || '').trim().split(/\s+/);
        const referenced = clean(references.map(id => document.getElementById(id)?.textContent || '').join(' '));
        const own = clean(element.getAttribute('aria-label') || '');
        const lines = (element.innerText || '').split('\n').map(clean).filter(Boolean);
        const visible = [...new Set(lines)].join(' ');
        const iconNames = [...new Set([...element.querySelectorAll('svg title')]
            .filter(title => !title.closest('[aria-hidden="true"]'))
            .map(title => clean(title.textContent)).filter(Boolean))];
        const iconLabel = iconNames.length === 1 ? iconNames[0] : '';
        return [[entry.id, {label: (referenced || own || visible || iconLabel || entry.label).slice(0, 100), destination}]];
    }));
})(ENTRY, ORIGIN, ROUTE)
"""

_CLICK = r"""
(async (entry, origin, path) => {
    if (location.origin !== origin || location.pathname !== path) return 'wrong_page';
    const button = catalogButton(entry);
    if (!button) return 'unmatched';
    if (!unobscured(button)) return 'obscured';
    if (entry.state === 'clicked') {
        button.click();
        return 'clicked';
    }
    if (entry.state === 'item-opened') {
        const r = button.getBoundingClientRect();
        const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        if (hit?.closest(itemSelector) !== button || button.contains(hit.closest(selector + ',' + linkSelector)))
            return 'obscured';
        hit.click();
        return (await awaitEffect(() => itemOpened(button, origin, path))) || 'unconfirmed';
    }
    if (entry.state === 'navigation') {
        if (linkPath(button) !== entry.value) return 'unmatched';
        button.click();
        return 'navigation_dispatched';
    }
    if (entry.state === 'link-entry') {
        if (sameTabHref(button) !== entry.value) return 'unmatched';
        button.click();
        return 'link_dispatched';
    }
    if (entry.state === 'form-navigation') {
        if (formDestination(button) !== entry.value) return 'unmatched';
        button.click();
        return 'form_dispatched';
    }
    if (entry.state === 'panel-visible') {
        if (panelId(button) !== entry.value) return 'unmatched';
        if (panelVisible(entry.value)) return 'state_changed';
        const visibility = observeVisibility(button);
        button.click();
        return (await awaitEffect(() => button.isConnected && panelVisible(entry.value)
            ? 'verified' : visibility())) || 'unconfirmed';
    }
    if (entry.state === 'selector-visible') {
        if (visibleMatching(entry.value)) return 'state_changed';
        button.click();
        return visibleMatching(entry.value) ? 'verified' : 'panel_open_dispatched';
    }
    if (entry.state === 'popup-dismissed') {
        if (noticeButton() !== button) return 'unmatched';
        button.click();
        return (await awaitEffect(() => !visible(button) && 'verified')) || 'unconfirmed';
    }
    if (entry.state === 'control-feedback') {
        const feedback = observeFeedback(button);
        button.click();
        return (await awaitEffect(feedback)) || 'unconfirmed';
    }
    if (entry.state === 'ui-shown' || entry.state === 'ui-hidden' || entry.state === 'unverified') {
        const surface = entry.state === 'unverified' ? null : surfaceElement(entry.value);
        if (entry.state === 'ui-shown' && surface && surfaceOpen(surface)) return 'state_changed';
        if (entry.state === 'ui-hidden' && (!surface || !surfaceOpen(surface) || !surface.contains(button))) return 'unmatched';
        const visibility = observeVisibility(button);
        const feedback = observeFeedback(button);
        button.click();
        return (await awaitEffect(() => {
            const notice = feedback();
            if (notice) return notice;
            if (location.origin !== origin || location.pathname !== path) return null;
            const current = entry.state === 'unverified' ? null : surfaceElement(entry.value);
            if (entry.state === 'ui-shown' && current && surfaceOpen(current)) return 'verified';
            if (entry.state === 'ui-hidden' && !surfaceOpen(surface) && (!current || !surfaceOpen(current))) {
                return 'verified';
            }
            return visibility();
        })) || (entry.state === 'unverified' ? 'clicked' : 'unconfirmed');
    }
    const before = button.getAttribute(entry.state);
    const toggle = ['aria-expanded', 'aria-pressed', 'aria-checked'].includes(entry.state);
    if (!['true', 'false'].includes(before) || (!toggle && before === entry.value)) return 'state_changed';
    const expected = toggle ? String(before === 'false') : entry.value;
    const visibility = observeVisibility(button);
    button.click();
    return (await awaitEffect(() => button.isConnected && button.getAttribute(entry.state) === expected
        ? 'verified' : visibility())) || 'unconfirmed';
})(ENTRY, ORIGIN, ROUTE)
"""

_NAVIGATION_BEFORE = r"""
((entry, origin, path) => {
    if (location.origin !== origin || location.pathname !== path) return null;
    const button = catalogButton(entry);
    return button ? {href:sameTabHref(button), form:formSubmission(button)} : null;
})(ENTRY, ORIGIN, ROUTE)
"""

_CHECK_OPEN_EFFECT = r"""
((target, origin, path) => location.origin === origin && location.pathname === path &&
    visibleMatching(target))(ENTRY, ORIGIN, ROUTE)
"""

_FIND_DOM_CONTROL = r"""
((request, origin, path) => {
    if (location.origin !== origin || location.pathname !== path) return {reason:'wrong_page'};
    const hinted = request.hints ? findHint(request) : [];
    const candidates = request.hints ? hinted.map(([node]) => node)
        : request.identities
        ? [...new Set(request.identities.map(entry => catalogButton(entry)).filter(Boolean))]
        : request.selector ? [...document.querySelectorAll(request.selector)].filter(usable)
        : matchingControl(selector + ',' + linkSelector, request.target);
    if (candidates.length !== 1) return {reason:'unmatched'};
    const button = candidates[0];
    if (request.selector && !button.matches(request.selector)) return {reason:'unmatched'};
    if (!unobscured(button)) return {reason:'obscured'};
    const hint = hinted[0]?.[1];
    const info = {label:label(button), element_id:button.id};
    if (button.matches(itemSelector) && (hint?.selector === itemSelector || request.identities)) {
        const label = hint?.label || request.identities.find(entry =>
            entry.state === 'item-opened' && catalogButton(entry) === button)?.label;
        if (label) return {label, element_id:'', state:'item-opened', value:'route'};
    }
    if (hint?.scope_depth) return {...info, cardHint:hint, cardTitle:request.target, state:'clicked', value:''};
    if (hint?.card) {
        info.cardHint = hint;
        info.cardTitle = request.target;
    } else if (hint?.selector) info.selector = hint.selector;
    if (noticeButton() === button) return {...info, state:'popup-dismissed', value:'hidden'};
    const destination = linkPath(button);
    if (destination) return {...info, state:'navigation', value:destination};
    const href = sameTabHref(button);
    if (href) return {...info, state:'link-entry', value:href};
    const formPath = formDestination(button);
    if (formPath) return {...info, state:'form-navigation', value:formPath};
    if (!button.matches(selector + ',' + linkSelector) && typeof button.onclick !== 'function' &&
        getComputedStyle(button).cursor !== 'pointer') return {reason:'unmatched'};
    const learnedEffect = request.identities?.find(entry => entry.opens && catalogButton(entry) === button);
    const effect = hint?.opens || request.opens || learnedEffect?.opens;
    if (effect) {
        try {
            if (visibleMatching(effect)) return {reason:'state_changed'};
        } catch (error) {
            if (error.name !== 'SyntaxError') throw error;
            return {reason:'unmatched'};
        }
        return {...info, state:'selector-visible', value:effect};
    }
    for (const state of CLICK_STATES) {
        const before = button.getAttribute(state);
        if (before === 'true' || before === 'false') {
            return {...info, state, value:before === 'true' ? 'false' : 'true'};
        }
    }
    const panel = panelId(button);
    if (panel && !panelVisible(panel)) return {...info, state:'panel-visible', value:panel};
    return {...info, state:'unverified', value:''};
})(ENTRY, ORIGIN, ROUTE)
""".replace("CLICK_STATES", json.dumps(STATES))


VISUAL_FRAME = r"""
from hashlib import sha256
import json
from pathlib import Path
from PIL import Image
from math import ceil, floor


def visual_state():
    return [
        current_tab()['targetId'],
        js('[location.href, performance.timeOrigin, devicePixelRatio]'),
        cdp('Page.getLayoutMetrics')['cssVisualViewport'],
    ]


def visual_frame(path):
    before = visual_state()
    capture_screenshot(str(path), max_dim=1200)
    if before != visual_state():
        return None
    viewport = before[2]
    with Image.open(path) as image:
        image = image.convert('RGB')
        metadata = json.dumps([before, image.size], sort_keys=True).encode()
        digest = sha256(metadata)
        digest.update(image.tobytes())
        frame = {'fingerprint': digest.hexdigest(), 'tab': before[0],
                 'viewport': [viewport['clientWidth'], viewport['clientHeight']]}
        # Keep checking all static pixels, even when a video elsewhere is playing.
        if viewport['scale'] == 1 and not viewport['offsetX'] and not viewport['offsetY']:
            videos = js('''Array.from(document.querySelectorAll('video')).filter(v=>!v.paused && !v.ended
                && v.readyState>=2).map(v=>{const r=v.getBoundingClientRect();
                return [v.currentSrc,r.left,r.top,r.right,r.bottom]}).filter(([,l,t,r,b])=>
                r>Math.max(0,l) && b>Math.max(0,t) && l<innerWidth && t<innerHeight)''') or []
            if videos:
                w,h = frame['viewport']
                boxes = []
                for _,l,t,r,b in videos:
                    box = [max(0,l)/w, max(0,t)/h, min(w,r)/w, min(h,b)/h]
                    if box[2] <= box[0] or box[3] <= box[1]:
                        continue
                    boxes.append(box)
                    image.paste((0,0,0), (floor(box[0]*image.width),floor(box[1]*image.height),
                                          ceil(box[2]*image.width),ceil(box[3]*image.height)))
                if boxes:
                    static = sha256(metadata + json.dumps(videos).encode())
                    static.update(image.tobytes())
                    frame.update(static=static.hexdigest(), video_boxes=boxes)
    return frame
"""


def visual_capture_code(identifier):
    return VISUAL_FRAME + (
        'import os\n'
        f"path = Path(os.environ['BH_AGENT_WORKSPACE']) / {'visual-click-' + identifier + '.png'!r}\n"
        'frame = visual_frame(path)\n'
        'print("VISUAL_CLICK=" + json.dumps({"frame": frame, "path": str(path)}))\n'
        'if frame is not None:\n'
        '    print(path)\n'
    )


def visual_check_code(frame, point):
    return VISUAL_FRAME + (
        'from tempfile import TemporaryDirectory\n'
        'def visual_matches():\n'
        '    with TemporaryDirectory() as scratch:\n'
        '        current = visual_frame(Path(scratch) / "check.png")\n'
        f'        previous = {frame!r}\n'
        '        if not current: return False\n'
        '        if current["fingerprint"] == previous["fingerprint"]: return True\n'
        f'        x, y = {point!r}\n'
        '        return bool(previous.get("static") and previous["static"] == current.get("static")\n'
        '                    and all(not (l <= x <= r and t <= y <= b) for l,t,r,b in previous["video_boxes"]))\n'
    )


def visual_dispatch_code(frame, point, *, wrap=None):
    x, y = (ratio * span for ratio, span in zip(point, frame['viewport']))
    click = f'click_at_xy({x!r}, {y!r})'
    if wrap:
        click = wrap(click)
    return visual_check_code(frame, point) + (
        'if not visual_matches():\n'
        '    print("VISUAL_CLICK=stale_screenshot")\n'
        'else:\n'
        f'{indent(click.rstrip(), "    ")}\n'
        '    print("VISUAL_CLICK=dispatched")\n'
    )


def page_key(url):
    if not isinstance(url, list) or len(url) != 2 or not all(isinstance(part, str) for part in url):
        raise ValueError('A current HTTP(S) page is required.')
    origin, path = url
    parsed = urlsplit(origin)
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username is not None
            or parsed.path or parsed.query or parsed.fragment or not path.startswith('/')
            or len(origin) > 512 or len(path) > 4096):
        raise ValueError('A current HTTP(S) page is required.')
    return origin, hashlib.sha256(path.encode()).hexdigest()


class ClickCatalog:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def open(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.path.exists():
            os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        with closing(sqlite3.connect(self.path, timeout=.25)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute('CREATE TABLE IF NOT EXISTS sites (origin TEXT PRIMARY KEY, name TEXT NOT NULL)')
            db.execute('''CREATE TABLE IF NOT EXISTS controls (
                id TEXT PRIMARY KEY, origin TEXT, page TEXT, label TEXT, element_id TEXT,
                state TEXT, value TEXT, revision TEXT, active INTEGER
            )''')
            db.execute('''CREATE TABLE IF NOT EXISTS control_targets (
                origin TEXT, page TEXT, target TEXT, control_id TEXT, PRIMARY KEY(origin, page, target)
            )''')
            db.execute('CREATE TABLE IF NOT EXISTS site_preferences (origin TEXT PRIMARY KEY, state TEXT)')
            db.execute('''CREATE TABLE IF NOT EXISTS button_hints (
                origin TEXT NOT NULL, target TEXT NOT NULL, spec TEXT NOT NULL,
                PRIMARY KEY(origin, target, spec)
            )''')
            yield db

    def sites(self):
        if not self.path.is_file():
            return {}
        with self.open() as db:
            return {row['origin']: row['state'] or 'enabled' for row in db.execute(
                """SELECT origin, state FROM sites LEFT JOIN site_preferences USING(origin)
                   UNION SELECT origin, state FROM site_preferences ORDER BY origin""")}

    def labels(self, origin):
        if not self.path.is_file():
            return []
        with self.open() as db:
            labels = {row[0] for row in db.execute('''SELECT label FROM controls WHERE origin=? AND active=1
                UNION SELECT target FROM control_targets JOIN controls ON controls.id=control_targets.control_id
                WHERE controls.origin=? AND active=1 AND typeof(target)='text' ''', (origin, origin))}
            labels.update(json.loads(row[0])['target'] for row in db.execute(
                'SELECT spec FROM button_hints WHERE origin=?', (origin,)))
            return sorted(labels)

    def button_hints(self, origin, target):
        if not self.path.is_file():
            return []
        with self.open() as db:
            target = target.casefold()
            rows = db.execute(
                '''SELECT spec FROM button_hints WHERE origin=?
                AND (target=? OR json_type(spec, '$.card')='text' OR json_type(spec, '$.scope_depth')='integer')
                AND NOT EXISTS (SELECT 1 FROM site_preferences WHERE origin=?) ORDER BY spec''',
                (origin, target, origin))
            return [spec for (raw,) in rows if matches_target(spec := json.loads(raw), target)]

    def import_buttons(self, data):
        sites = validate_catalog(data)
        inserted = 0
        with self.open() as db:
            db.execute('BEGIN IMMEDIATE')
            for origin, buttons in sites.items():
                db.execute('INSERT OR IGNORE INTO sites VALUES (?, ?)', (origin, origin_name(origin)))
                local = {row[0].casefold() for row in db.execute(
                    '''SELECT label FROM controls WHERE origin=? AND active=1
                    UNION SELECT target FROM control_targets AS t JOIN controls AS c ON c.id=t.control_id
                    WHERE c.origin=? AND c.active=1 AND typeof(target)='text'
                    UNION SELECT target FROM button_hints WHERE origin=?''', (origin, origin, origin))}
                for spec in buttons:
                    target = spec['target'].casefold()
                    if target not in local:
                        row = db.execute('INSERT OR IGNORE INTO button_hints VALUES (?, ?, ?)',
                                         (origin, target, json.dumps(spec, sort_keys=True, ensure_ascii=False)))
                        inserted += row.rowcount
        return inserted

    def export_buttons(self, origins=()):
        for origin in origins:
            origin_name(origin)
        exported = {'version': 1, 'sites': {}}
        if not self.path.is_file():
            return exported
        with self.open() as db:
            db.execute('BEGIN')
            for (origin,) in db.execute(
                    "SELECT origin FROM sites WHERE NOT EXISTS (SELECT 1 FROM site_preferences "
                    "WHERE origin=sites.origin AND state='removed') ORDER BY origin"):
                if origins and origin not in origins:
                    continue
                try:
                    origin_name(origin)
                except ValueError:
                    continue
                buttons = {}
                for row in db.execute('''SELECT label, label AS target, state FROM controls
                    WHERE origin=? AND active=1
                    UNION SELECT c.label, t.target, c.state FROM control_targets AS t JOIN controls AS c
                    ON c.id=t.control_id WHERE c.origin=? AND c.active=1 AND typeof(t.target)='text' ''',
                                      (origin, origin)):
                    if button_text(row['target']) and button_text(row['label']):
                        spec = {'target': row['target'], 'label': row['label']}
                        if row['state'] in ('navigation', 'link-entry'):
                            spec['link'] = True
                        if row['state'] == 'item-opened':
                            spec['selector'] = ITEM_SELECTOR
                        buttons[json.dumps(spec, sort_keys=True)] = spec
                local_targets = {spec['target'].casefold() for spec in buttons.values()}
                for target, spec in db.execute('SELECT target, spec FROM button_hints WHERE origin=?', (origin,)):
                    if target not in local_targets:
                        spec = json.loads(spec)
                        buttons[json.dumps(spec, sort_keys=True)] = spec
                exported['sites'][origin] = sorted(buttons.values(), key=lambda spec: (
                    spec['target'], json.dumps(spec, sort_keys=True)))
        return exported

    def set_site_state(self, origin, action):
        with self.open() as db:
            if action == 'enable':
                db.execute('DELETE FROM site_preferences WHERE origin=?', (origin,))
                db.execute('INSERT OR IGNORE INTO sites VALUES (?, ?)', (origin, urlsplit(origin).hostname))
            else:
                state = 'disabled' if action == 'disable' else 'removed'
                db.execute('INSERT OR IGNORE INTO sites VALUES (?, ?)', (origin, origin_name(origin)))
                db.execute('INSERT OR REPLACE INTO site_preferences VALUES (?, ?)', (origin, state))
                if action == 'remove':
                    db.execute('DELETE FROM control_targets WHERE origin=?', (origin,))
                    db.execute('DELETE FROM controls WHERE origin=?', (origin,))
                    db.execute('DELETE FROM button_hints WHERE origin=?', (origin,))

    def record(self, observations, *, target=None):
        if not observations:
            return
        with self.open() as db:
            db.execute('BEGIN IMMEDIATE')
            saved = None
            for observation in observations:
                origin, page, control = observation[:3]
                requested = observation[3] if len(observation) == 4 else target
                if db.execute('SELECT 1 FROM site_preferences WHERE origin=?', (origin,)).fetchone():
                    continue
                db.execute('INSERT OR IGNORE INTO sites VALUES (?, ?)', (origin, urlsplit(origin).hostname))
                if control is None:
                    continue
                if isinstance(control, dict):
                    try:
                        validate_catalog({'version': 1, 'sites': {origin: [control]}})
                    except ValueError:
                        continue
                    db.execute('INSERT OR IGNORE INTO button_hints VALUES (?, ?, ?)',
                               (origin, control['target'].casefold(), json.dumps(control, sort_keys=True, ensure_ascii=False)))
                    continue
                label, element, state, value = control
                key = hashlib.sha256(json.dumps([origin, page, label]).encode()).hexdigest()[:24]
                db.execute('''INSERT INTO controls VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET element_id=excluded.element_id,
                    state=excluded.state, value=excluded.value, revision=excluded.revision, active=1
                    WHERE excluded.active=1 AND (excluded.state <> 'clicked' OR controls.active=0
                    OR controls.element_id<>excluded.element_id OR controls.state='clicked')''',
                           (key, origin, page, label, element, state, value, secrets.token_hex(8), bool(state)))

                if requested and requested != label:
                    if state:
                        db.execute('INSERT OR REPLACE INTO control_targets VALUES (?, ?, ?, ?)',
                                   (origin, page, requested, key))
                    else:
                        # A matched alias becomes discoverable only when this control gains proof.
                        db.execute('''INSERT OR IGNORE INTO control_targets
                            SELECT origin, page, ?, id FROM controls WHERE id=? AND element_id=?''',
                                   (requested, key, element))
                if requested and state:
                    saved = key
            return saved

    def list(self, origin, page, label=None, *, limit=25, state=None):
        with self.open() as db:
            return [dict(row) for row in db.execute(
                '''SELECT id, label, element_id, state, value FROM controls WHERE origin=? AND page=? AND active=1
                AND NOT EXISTS (SELECT 1 FROM site_preferences WHERE origin=controls.origin)
                AND (? IS NULL OR state=?)
                AND (? IS NULL OR label=? OR id IN (SELECT control_id FROM control_targets
                WHERE origin=controls.origin AND page=controls.page AND target=?)) ORDER BY label LIMIT ?''',
                (origin, page, state, state, label, label, label, limit))]

    def site_buttons(self, origin, page, target=None):
        """Find saved buttons on other pages of this site."""
        with self.open() as db:
            return [dict(row) for row in db.execute(
                """SELECT DISTINCT label, element_id, state,
                   CASE WHEN state='selector-visible' THEN value END AS opens FROM controls AS c
                   WHERE origin=? AND page<>? AND active=1
                   AND NOT EXISTS (SELECT 1 FROM site_preferences WHERE origin=c.origin)
                   AND (? IS NULL OR label=? OR EXISTS (
                       SELECT 1 FROM control_targets WHERE origin=c.origin AND page=c.page
                       AND control_id=c.id AND target=?))
                   ORDER BY label, element_id, state""", (origin, page, target, target, target))]

    def get(self, control_id, origin, page):
        with self.open() as db:
            row = db.execute('''SELECT * FROM controls WHERE id=? AND origin=? AND page=? AND active=1
                AND NOT EXISTS (SELECT 1 FROM site_preferences WHERE origin=controls.origin)''',
                             (control_id, origin, page)).fetchone()
            return dict(row) if row is not None else None

    def stale(self, entry):
        with self.open() as db:
            db.execute('UPDATE controls SET active=0 WHERE id=? AND revision=?',
                       (entry['id'], entry['revision']))


def valid_point(point):
    return (isinstance(point, (list, tuple)) and len(point) == 2
            and all(type(value) in (int, float) and -1_000_000 < value < 1_000_000 for value in point))


def valid_proof(state, value):
    if state == 'item-opened':
        return value == 'route'
    if state == 'popup-dismissed':
        return value == 'hidden'
    if state == 'control-feedback':
        return value in ('replaced', 'group-closed', 'dialog-step', 'composer-reset', 'saved-field')
    if state == 'panel-visible':
        return isinstance(value, str) and 0 < len(value) <= 128 and value.isprintable() and not any(
            letter.isspace() for letter in value)
    if state in ('ui-shown', 'ui-hidden'):
        return isinstance(value, str) and re.fullmatch(r'(id:[A-Za-z0-9_:.-]{1,128}|(?:role|tag):[a-z][a-z0-9-]{0,127})', value) is not None
    return state in STATES and value in ('true', 'false')


class PageLearning:
    """Correlate page events with native commands on the exact owned attachment."""
    def __init__(self, catalog):
        self.catalog = catalog
        self.binding = 'hermesObserve_' + secrets.token_hex(8)
        self.world = self.binding
        self.lock = threading.Lock()
        self.confirmation_ready = threading.Condition(self.lock)
        self.attached = {}
        self.tab_ids = {}
        self.named_pointers = {}
        self.evaluating = set()
        self.pressed = {}
        self.releasing = {}
        self.awaiting_confirmation = {}
        self.pending_routes = {}
        self.late_clicks = {}
        self.readbacks = {}  # Transient per attachment. Never pass field values or URLs to the catalog.
        self.observations = deque(maxlen=128)

    @contextmanager
    def named_pointer(self, frame, point, target):
        # Match the one forthcoming native release by Chrome tab and viewport point.
        # Other windows, manual input and clicks in another tab cannot acquire this name.
        key = (frame['tab'], *(round(ratio * span) for ratio, span in zip(point, frame['viewport'])))
        receipt = {'target': target, 'verified': False}
        with self.lock:
            if key in self.named_pointers:
                raise RuntimeError('A click is already pending at this point in this tab.')
            self.named_pointers[key] = receipt
        try:
            yield receipt
        finally:
            with self.lock:
                if self.named_pointers.get(key) is receipt:
                    self.named_pointers.pop(key)

    def _save_proof(self, origin, page, control, receipt):
        observation = (origin, page, control)
        if receipt is not None:
            observation += (receipt['target'],)
            receipt['verified'] = True
        self.observations.append(observation)

    def attach(self, wire, sid, tab=None):
        with self.lock:
            self.attached[sid] = None
            self.tab_ids[sid] = tab
        try:
            wire.call('Runtime.addBinding', {'name': self.binding, 'executionContextName': self.world}, sid, timeout=.5)
            source = _OBSERVER.replace('BINDING', json.dumps(self.binding)).replace('STATES', json.dumps(STATES))
            result = wire.call('Page.addScriptToEvaluateOnNewDocument',
                               {'source': '(() => {' + BUTTONS + source + '})()',
                                'worldName': self.world, 'runImmediately': True},
                               sid, timeout=.5)
            if not isinstance(result, dict) or not isinstance(result.get('identifier'), str):
                raise RuntimeError('The observation script was not registered.')
            with self.lock:
                self.attached[sid] = result['identifier']
        except (ConnectionError, OSError, RuntimeError, TimeoutError, KeyError):
            self.detach(wire, sid)

    def detach(self, wire, sid):
        with self.lock:
            if sid not in self.attached:
                return
            script = self.attached.pop(sid)
            self.tab_ids.pop(sid, None)
            self.readbacks.pop(sid, None)
            self.late_clicks.pop(sid, None)
            self.evaluating.discard(sid)
            self.pressed.pop(sid, None)
            self.releasing.pop(sid, None)
            self.awaiting_confirmation.pop(sid, None)
            self.pending_routes.pop(sid, None)
            self.confirmation_ready.notify_all()
        try:
            if script is not None:
                wire.call('Page.removeScriptToEvaluateOnNewDocument', {'identifier': script}, sid, timeout=.5)
            wire.call('Runtime.removeBinding', {'name': self.binding}, sid, timeout=.5)
        except (ConnectionError, OSError, RuntimeError, TimeoutError):
            pass  # The target may already be closed.

    def evaluate(self, wire, method, params, sid):
        with self.lock:
            if sid in self.attached:
                self.evaluating.add(sid)
        try:
            return wire.call(method, params, sid, timeout=None)
        finally:
            with self.lock:
                self.evaluating.discard(sid)
            self._check_late_click(wire, sid)
            self._check_readback(wire, sid)

    def before_navigation(self, wire, sid, destination):
        with self.lock:
            self.pending_routes.pop(sid, None)
            self.readbacks.pop(sid, None)
            saved = self.late_clicks.pop(sid, None)
        if saved and destination:
            watch, context, origin, page, label, element, receipt = saved
            proof = self._read_sensor(wire, sid, context, 'Departure', watch, destination)
            if isinstance(proof, dict) and proof.get('destination') == destination:
                with self.lock:
                    if sid in self.attached:
                        self.readbacks[sid] = (origin, page, label, element, receipt, proof, None)

    def _read_sensor(self, wire, sid, context, sensor, *args):
        function = json.dumps(self.binding + sensor)
        expression = f'globalThis[{function}](...{json.dumps(args)})'
        try:
            result = wire.call('Runtime.evaluate', {'contextId': context, 'expression': expression,
                               'returnByValue': True, 'awaitPromise': True}, sid, timeout=.5)
            return result['result'].get('value') if 'exceptionDetails' not in result else None
        except (KeyError, TypeError, OSError, TimeoutError, RuntimeError):
            return None

    def _check_readback(self, wire, sid):
        with self.lock:
            pending = self.readbacks.get(sid)
        if pending is None or pending[-1] is None:
            return
        origin, page, label, element, receipt, proof, context = pending
        matched = self._read_sensor(wire, sid, context, 'Readback', proof)
        with self.lock:
            if matched is None or self.readbacks.get(sid) != pending:
                return
            self.readbacks.pop(sid)
            if matched is True:
                self._save_proof(origin, page, (label, element, 'control-feedback', 'saved-field'), receipt)

    def _check_late_click(self, wire, sid):
        # Check on ordinary browser activity in the originating attachment. This
        # reads sensor state; it never dispatches another input or starts a job.
        with self.lock:
            saved = self.late_clicks.get(sid)
            if saved is None:
                return
            watch, context, origin, page, label, element, receipt = saved
        expression = 'globalThis[' + json.dumps(self.binding + 'Late') + '](' + json.dumps(watch) + ')'
        try:
            result = wire.call('Runtime.evaluate', {'contextId': context, 'expression': expression,
                               'returnByValue': True}, sid, timeout=.5)
            remote = result.get('result') if isinstance(result, dict) else None
            proof = remote.get('value', False) if isinstance(remote, dict) else False
        except (OSError, RuntimeError, TimeoutError):
            proof = False
        with self.lock:
            if proof is None or self.late_clicks.get(sid) != saved:
                return
            self.late_clicks.pop(sid)
            if isinstance(proof, dict) and valid_proof(proof.get('state'), proof.get('value')):
                self._save_proof(origin, page, (label, element, proof['state'], proof['value']), receipt)

    def pointer(self, wire, method, params, sid):
        phase = params.get('type')
        point = (params.get('x'), params.get('y'))
        single = params.get('button') == 'left' and params.get('clickCount') == 1 and valid_point(point)
        with self.lock:
            pressed = self.pressed.pop(sid, None)
            tracking = single and sid in self.attached
            matched_release = tracking and phase == 'mouseReleased' and pressed == point
            if matched_release:
                self.releasing[sid] = point
        try:
            result = wire.call(method, params, sid, timeout=None)
            if tracking and phase == 'mousePressed':
                with self.lock:
                    if sid in self.attached:
                        self.pressed[sid] = point
            elif matched_release:
                self._confirm(wire, sid)
            return result
        finally:
            with self.lock:
                self.releasing.pop(sid, None)
                self.awaiting_confirmation.pop(sid, None)

    def _matches_click(self, sid, data):
        fields = {'url', 'label', 'element', 'state', 'value'}
        if set(data) == fields:
            return sid in self.evaluating
        if (set(data) != fields | {'points', 'observation'}
                or not (data['state'] == 'navigation' or data['state'] == data['value'] == '')
                or not isinstance(data['observation'], str)
                or not re.fullmatch(r'[0-9-]{1,40}', data['observation'])):
            return False
        point = self.releasing.get(sid)
        reported = data['points']
        if (point is None or not isinstance(reported, list) or not 1 <= len(reported) <= 2
                or not any(valid_point(item) and all(abs(a - b) <= 1 for a, b in zip(point, item))
                           for item in reported)):
            return False
        self.releasing.pop(sid, None)
        return True

    def _confirm(self, wire, sid):
        with self.confirmation_ready:
            # Chrome can acknowledge the release before delivering its binding event.
            self.confirmation_ready.wait_for(
                lambda: sid not in self.releasing, timeout=.15,
            )
            observed = self.awaiting_confirmation.pop(sid, None)
        if observed is None:
            return
        origin, page, label, element, observation, context, receipt = observed
        args = [observation, receipt['target']] if receipt is not None and not label else [observation]
        expression = 'globalThis[' + json.dumps(self.binding + 'Effect') + '](' + ','.join(map(json.dumps, args)) + ')'
        try:
            result = wire.call('Runtime.evaluate', {'expression': expression, 'contextId': context,
                                                     'returnByValue': True, 'awaitPromise': True}, sid, timeout=2.6)
            value = result.get('result') if isinstance(result, dict) else None
            proof = value.get('value') if isinstance(value, dict) else None
        except (ConnectionError, OSError, RuntimeError, TimeoutError):
            return  # The original click has already been sent. Let native browsing continue.
        if not label and receipt is not None:
            hint = proof.get('hint') if isinstance(proof, dict) else None
            if isinstance(hint, dict):
                with self.lock:
                    self.observations.append((origin, page, hint))
            return
        if isinstance(proof, dict) and valid_proof(proof.get('state'), proof.get('value')):
            with self.lock:
                self._save_proof(origin, page, (label, element, proof['state'], proof['value']), receipt)

    def _watch_click(self, sid, params, origin, page, data, watch, receipt=None):
        context = params.get('executionContextId')
        label, element = data['label'], data['element']
        if (type(context) is int and context > 0 and isinstance(watch, str) and re.fullmatch(r'[0-9-]{1,40}', watch)
                and isinstance(label, str) and 0 < len(label) <= 100 and label.isprintable()
                and isinstance(element, str) and len(element) <= 128 and (not element or element.isprintable())):
            self.late_clicks[sid] = (watch, context, origin, page, label, element, receipt)

    def _record_location(self, sid, origin, page):
        self.observations.append((origin, page, None))
        route = self.pending_routes.get(sid)
        if route is None:
            return
        source, before, label, element, destination, deadline, receipt = route
        expired = time.monotonic() > deadline
        if expired or (origin, page) != (source, before):
            self.pending_routes.pop(sid, None)
            if not expired and (origin, page) == (source, destination):
                self._save_proof(origin, before, (label, element, 'navigation', destination), receipt)

    def event(self, sid, params):
        if params.get('name') != self.binding:
            return False
        with self.lock:
            if sid not in self.attached:
                return True
            payload = params.get('payload')
            if not isinstance(payload, str) or len(payload) > 5800:
                return True
            try:
                data = json.loads(payload)
                if not isinstance(data, dict):
                    return True
                origin, page = page_key(data.get('url'))
            except (ValueError, UnicodeError):
                return True
            point = self.releasing.get(sid)
            item_markers = data.pop('itemMarkers', None)
            if set(data) == {'url', 'label', 'element', 'watch'} and sid in self.evaluating:
                self._watch_click(sid, params, origin, page, data, data['watch'])
            elif set(data) == {'url'}:
                pending = self.readbacks.get(sid)
                if pending is not None:
                    if origin == pending[0]:
                        self.readbacks[sid] = (*pending[:-1], params.get('executionContextId'))
                    else:
                        self.readbacks.pop(sid)
                self._record_location(sid, origin, page)
            elif self._matches_click(sid, data):
                receipt = None
                if point is not None and 'observation' in data:
                    key = (self.tab_ids.get(sid), round(point[0]), round(point[1]))
                    receipt = self.named_pointers.pop(key, None)
                self.pending_routes.pop(sid, None)
                self.confirmation_ready.notify_all()
                label, element = data['label'], data['element']
                state, value = data['state'], data['value']
                if label == '' and receipt is not None and type(params.get('executionContextId')) is int:
                    self.awaiting_confirmation[sid] = (origin, page, '', '', data['observation'],
                                                       params['executionContextId'], receipt)
                    return True
                if not (isinstance(label, str) and 0 < len(label) <= 100 and label.isprintable()
                        and isinstance(element, str) and len(element) <= 128 and (not element or element.isprintable())):
                    return True
                if (receipt is not None and isinstance(item_markers, list)
                        and receipt['target'] in item_markers):
                    label, element = receipt['target'], ''
                    data.update(label=label, element=element)
                if receipt is not None:
                    receipt['button'] = (origin, page, label, element)
                    self.observations.append((origin, page, (label, element, 'clicked', ''), receipt['target']))
                if state == 'navigation':
                    if isinstance(value, str) and 0 < len(value) <= 2048 and value.startswith('/'):
                        _, destination = page_key([origin, value])
                        if page != destination:
                            self.pending_routes[sid] = (origin, page, label, element, destination, time.monotonic() + 2, receipt)
                elif valid_proof(state, value) or state == value == '':
                    self.observations.append((origin, page, (label, element, state, value)))
                    context = params.get('executionContextId')
                    if 'observation' in data and type(context) is int and context > 0:
                        self.awaiting_confirmation[sid] = (origin, page, label, element, data['observation'], context, receipt)
                        self._watch_click(sid, params, origin, page, data, data['observation'], receipt)
        return True

    def flush(self):
        with self.lock:
            pending = list(self.observations)
            self.observations.clear()
        try:
            self.catalog.record(pending)
        except sqlite3.OperationalError as error:
            if getattr(error, 'sqlite_errorcode', sqlite3.SQLITE_BUSY) & 0xff in (
                    sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                with self.lock:
                    self.observations.extendleft(reversed(pending))
        except (OSError, sqlite3.Error, UnicodeError):
            pass  # Catalog I/O cannot interrupt native browsing.


def page_expression(template, value, url):
    arguments = ', '.join(json.dumps(item, ensure_ascii=True) for item in (value, *url))
    script = template.replace('(ENTRY, ORIGIN, ROUTE)', '(' + arguments + ')')
    if 'noticeButton()' in script:
        script = "(function(){ const noticeButton = () => (" + NOTICE + ")('', null, true); return " + script.strip() + "})()"

    return '(() => {' + BUTTONS + ' return ' + script.strip() + '})()'


def controls_on_page(catalog, url, page, label, run_expression):
    origin = url[0]
    entries = catalog.list(origin, page, label)
    matched_name = bool(entries)
    if label and not matched_name:
        # A link's visible title can differ from its recorded accessible name.
        entries = catalog.list(origin, page, state='navigation', limit=-1)
    links = [{key: entry[key] for key in ('id', 'label', 'element_id')}
             for entry in entries if entry['state'] == 'navigation']
    details = run_expression(page_expression(_DESCRIBE_LINKS, links, url)) if links else {}
    details = details if isinstance(details, dict) else {}
    controls = []
    suggestions = []
    for entry in entries:
        item = {key: entry[key] for key in ('id', 'label')}
        if entry['state'] == 'navigation':
            link = details.get(entry['id'])
            if not isinstance(link, dict):
                continue
            destination = link.get('destination')
            try:
                _, route_hash = page_key([origin, destination])
            except (ValueError, UnicodeError):
                continue
            if route_hash != entry['value']:
                continue
            display = link.get('label')
            if isinstance(display, str) and 0 < len(display) <= 100 and display.isprintable():
                item['label'] = display
            item['destination'] = destination if len(destination) <= 180 else destination[:179] + '…'
            suggestions.append(item)
        if matched_name or label is None or label in (entry['label'], item['label']):
            controls.append(item)
    result = {'success': True, 'status': 'ok', 'site': origin, 'site_name': urlsplit(origin).hostname,
              'controls': controls}
    if label and not controls and suggestions:
        result['suggestions'] = suggestions[:25]
    return result


def activate_file_picker(entry, url, run_expression):
    point = r"""
    ((entry, origin, path) => {
        if (location.origin !== origin || location.pathname !== path) return 'wrong_page';
        const node = catalogButton(entry);
        if (!node) return 'unmatched';
        node.scrollIntoView({block:'nearest', inline:'nearest', behavior:'instant'});
        if (!unobscured(node)) return 'obscured';
        const file = 'input[type=file]:not(:disabled)';
        if (node.matches(file)) return node;
        if (node.matches('label') && node.control?.matches(file)) return node.control;
        const inside = node.querySelectorAll(file);
        if (inside.length === 1) return inside[0];
        // Some widgets put a hidden input directly beside their only button.
        let parent = node.parentElement;
        while (parent?.matches('div:not([role]),span:not([role])') && parent.children.length === 1) {
            parent = parent.parentElement;
        }
        if (parent && parent.children.length === 2 && !parent.matches('body,html')) {
            const inputs = parent.querySelectorAll(':scope > ' + file);
            const buttons = [...parent.querySelectorAll(selector + ',' + linkSelector)]
                .filter(e => e !== node && !node.contains(e) && !e.contains(node) && !e.matches(file));
            if (inputs.length === 1 && !buttons.length) return inputs[0];
        }
        const rect = node.getBoundingClientRect();
        return [rect.x + rect.width / 2, rect.y + rect.height / 2];
    })(ENTRY, ORIGIN, ROUTE)
    """
    status = run_expression(page_expression(point, entry, url), click=True)
    if status == 'verified':
        entry.update(state='file-picker', value='')
    return status


def replay_control(entry, url, run_expression):
    """Send at most one click and verify the result on the same page attachment."""
    origin = url[0]
    data = {key: entry[key] for key in ('label', 'element_id', 'state', 'value')}
    if entry.get('selector'):
        data['selector'] = entry['selector']

    if entry.get('cardHint'):
        data.update(cardHint=entry['cardHint'], cardTitle=entry['cardTitle'])

    if data['state'] == 'file-picker':
        data['state'] = 'unverified'
    if data['state'] == 'navigation':
        destination = run_expression(page_expression(_FIND_LINK, data, url))
        if (not isinstance(destination, str) or not destination.startswith('/')
                or page_key([origin, destination])[1] != data['value']):
            return 'unmatched'
        data['value'] = destination
    if data['state'] in ('link-entry', 'form-navigation'):
        before = run_expression(page_expression(_NAVIGATION_BEFORE, data, url))
        if not isinstance(before, dict):
            return 'unmatched'
        href, form = before['href'], before['form']
        checks = []
        if data['state'] == 'link-entry':
            if not href or hashlib.sha256(href.encode()).hexdigest() != data['value']:
                return 'unmatched'
            data['value'] = href
            dispatched = 'link_dispatched'
            checks.append(f"(entry['transitionType'] == 'link' and entry['userTypedURL'] == {href!r})")
        else:
            if not form or page_key([origin, form['path']])[1] != data['value']:
                return 'unmatched'
            data['value'] = form['path']
            dispatched = 'form_dispatched'
        if form:
            # Chrome keeps the original form action in history across server redirects.
            # GET replaces its query with the form fields. POST preserves the action query.
            original = "entry['userTypedURL'].partition('#')[0]"
            action = form['action']
            if form['method'] == 'get':
                original += ".partition('?')[0]"
                action = action.partition('?')[0]
            checks.append(f"(entry['transitionType'] == 'form_submit' and {original} == {action!r})")
        entry_id = run_expression("entry['id']", navigation_entry=True)
        if type(entry_id) is not int:
            return 'unmatched'
        try:
            status = run_expression(page_expression(_CLICK, data, url), click=True, download_url=href)
        except RuntimeError:
            # Chrome can commit the navigation before the renderer answers.
            status = dispatched
        if status == 'download_started':
            entry['download_started'] = True
            return 'verified'
        if status != dispatched:
            return status
        committed = f"entry['id'] != {entry_id} and (" + ' or '.join(checks) + ')'
        return 'verified' if run_expression(committed, navigation_entry=True, until=True) is True else 'unconfirmed'
    options = {'download_url': origin + data['value']} if data['state'] == 'navigation' else {}
    status = run_expression(page_expression(_CLICK, data, url), click=True, **options)
    if status == 'download_started':
        entry['download_started'] = True
        return 'verified'
    if isinstance(status, dict) and valid_proof(status.get('state'), status.get('value')):
        entry.update(state=status['state'], value=status['value'])
        return 'verified'
    if status == 'navigation_dispatched':
        expected = [origin, data['value']]
        reached = run_expression('[location.origin, location.pathname]', until=expected)
        status = 'verified' if reached == expected else 'unconfirmed'
    if status == 'panel_open_dispatched':
        opened = run_expression(page_expression(_CHECK_OPEN_EFFECT, data['value'], url), until=True)
        status = 'verified' if opened is True else 'unconfirmed'
    return status if isinstance(status, str) else 'unconfirmed'


CLICK_NOT_SENT = ('unmatched', 'wrong_page', 'obscured', 'state_changed')


def catalog_outcome(entry, status):
    if status in ('verified', 'clicked'):
        return {'success': True, 'status': 'ok' if status == 'verified' else 'clicked', 'control': entry['id'], 'dispatched': True}
    return fallback(status, dispatched=status not in CLICK_NOT_SENT)


def attempt_dom_control(url, target, run_expression, *, opens=None, previous=None,
                        identities=None, hints=None, activate=replay_control):
    request = {'target': target}
    if identities:
        request['identities'] = identities
    if hints:
        request['hints'] = hints
    if opens:
        request['opens'] = opens
    expression = page_expression(_FIND_DOM_CONTROL, request, url)
    candidate = run_expression(expression)
    if any('selector' in hint for hint in hints or ()) and isinstance(candidate, dict) and (
            candidate.get('reason') == 'obscured' or (candidate.get('reason') == 'unmatched' and
            any('card' not in hint for hint in hints))):
        # A site can render its shell before a mapped control mounts.
        if run_expression(f'Boolean(({expression})?.state)', until=True) is True:
            candidate = run_expression(expression)
    if not isinstance(candidate, dict):
        return None, 'unmatched'
    if candidate.get('reason'):
        return None, candidate['reason']
    if candidate['state'] in ('navigation', 'form-navigation'):
        _, candidate['value'] = page_key([url[0], candidate['value']])
    elif candidate['state'] == 'link-entry':
        candidate['value'] = hashlib.sha256(candidate['value'].encode()).hexdigest()
    if previous and (candidate['state'], candidate['value']) != (previous['state'], previous['value']):
        # Check the verified effect before retrying under a changed DOM.
        return None, 'state_changed'
    return candidate, activate(candidate, url, run_expression)


def click_by_target(catalog, url, page, target, run_expression, button_hints, activate):
    """Try the saved button first in the current task window."""
    origin = url[0]
    try:
        controls = catalog.list(origin, page, target) if catalog is not None else []
    except (OSError, sqlite3.Error):
        catalog, controls = None, []
    try:
        if catalog is not None and not controls:
            controls = controls_on_page(catalog, url, page, target, run_expression)['controls']
        entry = catalog.get(controls[0]['id'], origin, page) if len(controls) == 1 else None
    except (OSError, sqlite3.Error):
        catalog, entry = None, None
    if entry is not None:
        previous = (entry['state'], entry['value'])
        status = activate(entry, url, run_expression)
        if status not in ('unmatched', 'obscured'):
            result = {**catalog_outcome(entry, status), 'source': 'catalog'}
            if entry.get('download_started'):
                result['download_started'] = True
            if status == 'verified' and previous != (entry['state'], entry['value']):
                proof = (entry['label'], entry['element_id'], entry['state'], entry['value'])
                with suppress(OSError, sqlite3.Error):
                    catalog.record([(origin, page, proof)])
                    result['repaired'] = True
            return result
        if status == 'unmatched':
            with suppress(OSError, sqlite3.Error):
                catalog.stale(entry)

    # Use the original label for lookups after the display name of a cached link was resolved.
    requested_target = target
    target = entry['label'] if entry else target
    shared, hints = [], []
    if catalog is not None:
        with suppress(OSError, sqlite3.Error):
            shared = catalog.site_buttons(origin, page, requested_target)
            hints = catalog.button_hints(origin, requested_target)
    if button_hints:
        hints += button_hints(origin, requested_target)
    opens = entry['value'] if entry and entry['state'] == 'selector-visible' else None
    source = 'catalog'
    candidate, status = None, 'unmatched'
    if shared:
        candidate, status = attempt_dom_control(url, target, run_expression,
                                                identities=shared, activate=activate)
        labels = {row['label'] for row in shared}
        if not entry and len(labels) == 1:
            target = next(iter(labels))
    if status in ('unmatched', 'obscured') and hints:
        candidate, status = attempt_dom_control(url, target, run_expression, hints=hints, activate=activate)
    if status in ('unmatched', 'obscured'):
        source = 'dom'
        # A reconstructed DOM node can only demonstrate these effects after dispatch.
        observed_effects = ('ui-shown', 'ui-hidden', 'control-feedback', 'file-picker', 'popup-dismissed')
        previous = entry if entry and entry['state'] not in observed_effects else None
        candidate, status = attempt_dom_control(url, target, run_expression, opens=opens, previous=previous, activate=activate)
    if status == 'clicked':
        candidate.update(state='clicked', value='')
    elif status != 'verified':
        if (catalog is not None and candidate and status == 'unconfirmed'
                and not candidate.get('cardHint') and 0 < len(candidate['label']) <= 100
                and candidate['label'].isprintable()):
            with suppress(OSError, sqlite3.Error):
                catalog.record([(origin, page, (candidate['label'], candidate['element_id'], 'clicked', ''))],
                               target=requested_target)
        return {**fallback(status, dispatched=status not in CLICK_NOT_SENT), 'source': source}
    result = {'success': True, 'status': 'clicked' if status == 'clicked' else 'ok', 'source': source, 'dispatched': True}
    if candidate.get('download_started'):
        result['download_started'] = True
    # A card title names a document. Keep its reusable template in the catalog
    # and resolve its current title and destination afresh on every visit.
    if candidate.get('cardHint'):
        return result
    label = candidate['label']
    if catalog is None or not label or len(label) > 100 or not label.isprintable():
        return result
    proof = (candidate['label'], candidate['element_id'], candidate['state'], candidate['value'])
    with suppress(OSError, sqlite3.Error):
        control_id = catalog.record([(origin, page, proof)], target=requested_target)
        if control_id is not None:
            result.update(control=control_id, repaired=entry is not None or (source == 'dom' and bool(hints)))
    return result


def cached_action(catalog, command, run_expression, *, button_hints=None, activate=replay_control):
    params = command.get('params', {})
    action = command['action']
    if not isinstance(params, dict):
        raise ValueError('Browser action params must be an object.')
    if action == 'click':
        target = params.get('target')
        if (set(params) != {'target'} or not isinstance(target, str)
                or not 0 < len(target.strip()) <= 100 or not target.strip().isprintable()):
            raise ValueError('Pass one short visible target label to click.')
        url = run_expression('[location.origin, location.pathname]')
        _, page = page_key(url)
        target = target.strip()
        return click_by_target(catalog, url, page, target, run_expression, button_hints, activate)
    if (action != 'list_learned_controls' or set(params) - {'label'} or
            ('label' in params and (not isinstance(params['label'], str) or not 0 < len(params['label']) <= 100))):
        raise ValueError('Pass an optional exact label to list_learned_controls.')
    url = run_expression('[location.origin, location.pathname]')
    origin, page = page_key(url)
    if catalog is None:
        return {'success': True, 'status': 'ok', 'site': origin, 'controls': []}
    return controls_on_page(catalog, url, page, params.get('label'), run_expression)


def fallback(reason, *, dispatched):
    return {'success': False, 'status': 'needs_inspection', 'reason': reason,
            'dispatched': dispatched, 'next': ('Check the current page before repeating the click.'
                                              if dispatched else 'Inspect the current page and use a named click for the requested control.')}
