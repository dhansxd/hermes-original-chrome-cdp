"""Local controls learned from confirmed clicks in owned Chrome pages."""
from collections import deque
from contextlib import closing, contextmanager
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from functools import partial
from pathlib import Path
from textwrap import indent
from urllib.parse import urlsplit


LEARNED_ACTIONS = ('list_learned_controls', 'click')
STATES = ('aria-expanded', 'aria-pressed', 'aria-checked', 'aria-selected')

# Reuse an unambiguous control with a repeatable, verifiable outcome.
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
    return [referenced, element.getAttribute('aria-label'), formLabel, actionValue,
        element.innerText, element.getAttribute('alt'), element.getAttribute('title'),
        element.querySelector('svg title')?.textContent, element.textContent].map(cleanName).filter(Boolean);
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
const formDestination = button => {
    const form = button.form;
    if (!form || !['submit','image'].includes(button.type) ||
        !(form.hasAttribute('action') || button.hasAttribute('formaction'))) return null;
    const target = button.getAttribute('formtarget') || form.target || document.querySelector('base[target]')?.target || '_self';
    if (target.toLowerCase() !== '_self' || (button.getAttribute('formmethod') || form.method) === 'dialog') return null;
    try {
        const url = new URL(button.getAttribute('formaction') || form.action, document.baseURI);
        return url.origin === location.origin ? url.pathname : null;
    } catch { return null; }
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
    return results.length ? results : custom;
}
// Reuse only a unique, usable element that still has its recorded identity.
function catalogButton(entry, scoped = false) {
    // Package operations also verify the current composer, project or result.
    // Resolve a known ID directly before searching the page by accessible name.
    if (scoped && entry.element_id) {
        const nodes = document.querySelectorAll('#' + CSS.escape(entry.element_id));
        if (nodes.length === 1 && usable(nodes[0]) && names(nodes[0]).includes(entry.label)) return nodes[0];
    }
    const kind = ['navigation','link-entry'].includes(entry.state) ? linkSelector : selector;
    const candidates = entry.selector ? [...document.querySelectorAll(entry.selector)].filter(usable)
        : matchingControl(kind, entry.label);
    if (candidates.length !== 1 || candidates[0].id !== entry.element_id) return null;
    return names(candidates[0]).includes(entry.label) ? candidates[0] : null;
}
const knownLink = entry => {
    const candidates = matchingControl(linkSelector, entry.label);
    return candidates.length === 1 && candidates[0].id === entry.element_id ? candidates[0] : null;
};
const unobscured = element => {
    const rect = element.getBoundingClientRect();
    const x = rect.left + rect.width / 2, y = rect.top + rect.height / 2;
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
    return () => {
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
"""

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
    globalThis[BINDING + 'Late'] = id => {
        if (late?.id !== id) return false;
        const proof = late.inspect();
        if (proof) forget();
        return proof;
    };
    globalThis[BINDING + 'Effect'] = id => {
        if (pending?.id !== id) return null;
        const {inspect} = pending;
        pending = null;
        return inspect();
    };
    const locationKey = () => [location.origin, location.pathname];
    const send = result => globalThis[BINDING](JSON.stringify(result));
    const reportLocation = () => send({url:locationKey()});
    reportLocation();
    window.navigation?.addEventListener('currententrychange', reportLocation);
    window.addEventListener('click', event => {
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
        const button = path.find(node => node.matches(selector + ',' + linkSelector)) || path.find(customLeaf);
        if (!button || !usable(button)) return;
        const text = label(button);
        if (!text || text.length > 100 || button.id.length > 128) return;
        const destination = linkPath(button);
        const kind = destination ? linkSelector : selector;
        if (!button.matches(kind) && (button.matches(linkSelector) || !customLeaf(button))) return;
        const matches = matchingControl(kind, text);
        if (matches.length !== 1 || matches[0] !== button) return;
        const url = locationKey();
        const element = button.id;
        const id = documentId + '-' + (++sequence);
        const observation = event.isTrusted ? id : null;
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
        const feedback = observeFeedback(button);
        late = {id, inspect: () => inspect() || feedback()};
        if (!observation) send({url, label:text, element, watch:id});
        if (observation) {
            // Match the target during the click. The relay checks its effect after the release.
            const visibility = observeVisibility(button);
            pending = {id:observation, inspect:() => awaitEffect(() => inspect() || visibility())};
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
        })) || 'unconfirmed';
    }
    const before = button.getAttribute(entry.state);
    if (!['true', 'false'].includes(before) || before === entry.value) return 'state_changed';
    const visibility = observeVisibility(button);
    button.click();
    return (await awaitEffect(() => button.isConnected && button.getAttribute(entry.state) === entry.value
        ? 'verified' : visibility())) || 'unconfirmed';
})(ENTRY, ORIGIN, ROUTE)
"""

_LINK_HREF = r"""
((entry, origin, path) => {
    if (location.origin !== origin || location.pathname !== path) return null;
    const nodes = entry.selector ? [...document.querySelectorAll(entry.selector)].filter(usable)
        : matchingControl(linkSelector, entry.label);
    return nodes.length === 1 && nodes[0].id === entry.element_id ? sameTabHref(nodes[0]) : null;
})(ENTRY, ORIGIN, ROUTE)
"""

_FORM_BEFORE = r"""
((entry, origin, path) => {
    if (location.origin !== origin || location.pathname !== path) return null;
    const buttons = entry.selector ? [...document.querySelectorAll(entry.selector)].filter(usable)
        : matchingControl(selector, entry.label);
    if (buttons.length !== 1 || buttons[0].id !== entry.element_id) return null;
    const destination = formDestination(buttons[0]);
    return destination ? [destination, performance.timeOrigin] : null;
})(ENTRY, ORIGIN, ROUTE)
"""

_CHECK_OPEN_EFFECT = r"""
((target, origin, path) => location.origin === origin && location.pathname === path &&
    visibleMatching(target))(ENTRY, ORIGIN, ROUTE)
"""

_CLICK_TITLED_LINK = r"""
((request, origin, path) => {
    if (location.origin !== origin || location.pathname !== path) return {reason:'wrong_page'};
    const cards = [...document.querySelectorAll(request.card)].filter(card => {
        const title = card.querySelector(request.title);
        return title && visible(title) && title.textContent.trim().replace(/\s+/g, ' ') === request.target;
    });
    if (cards.length !== 1) return {reason:cards.length ? 'ambiguous' : 'unmatched'};
    const links = [...cards[0].querySelectorAll(request.selector)].filter(usable);
    if (links.length !== 1) return {reason:links.length ? 'ambiguous' : 'unmatched'};
    const link = links[0];
    const destination = linkPath(link);
    if (!destination?.startsWith(request.destination_prefix)) return {reason:'unmatched'};
    link.scrollIntoView({block:'nearest', inline:'nearest', behavior:'instant'});
    if (!unobscured(link)) return {reason:'obscured'};
    if (request.probe) return true;
    link.click();
    return {destination};
})(ENTRY, ORIGIN, ROUTE)
"""


_FIND_DOM_CONTROL = r"""
((request, origin, path) => {
    if (location.origin !== origin || location.pathname !== path) return {reason:'wrong_page'};
    const candidates = request.selector ? [...document.querySelectorAll(request.selector)].filter(usable)
        : matchingControl(selector + ',' + linkSelector, request.target);
    if (candidates.length !== 1) return {reason:'unmatched'};
    const button = candidates[0];
    if (!unobscured(button)) return {reason:'obscured'};
    const info = {label:label(button), element_id:button.id};
    const destination = linkPath(button);
    if (destination) return {...info, state:'navigation', value:destination};
    const href = sameTabHref(button);
    if (href) return {...info, state:'link-entry', value:href};
    const formPath = formDestination(button);
    if (formPath) return {...info, state:'form-navigation', value:formPath};
    if (!button.matches(selector + ',' + linkSelector) && typeof button.onclick !== 'function' &&
        getComputedStyle(button).cursor !== 'pointer') return {reason:'unmatched'};
    if (request.opens) {
        if (visibleMatching(request.opens)) return {reason:'state_changed'};
        return {...info, state:'selector-visible', value:request.opens};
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
    with Image.open(path) as image:
        image = image.convert('RGB')
        digest = sha256(json.dumps([before, image.size], sort_keys=True).encode())
        digest.update(image.tobytes())
    viewport = before[2]
    return {'fingerprint': digest.hexdigest(),
            'viewport': [viewport['clientWidth'], viewport['clientHeight']]}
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


def visual_check_code(frame):
    return VISUAL_FRAME + (
        'from tempfile import TemporaryDirectory\n'
        'def visual_matches():\n'
        '    with TemporaryDirectory() as scratch:\n'
        f'        return visual_frame(Path(scratch) / "check.png") == {frame!r}\n'
    )


def visual_dispatch_code(frame, point, *, wrap=None):
    x, y = (ratio * span for ratio, span in zip(point, frame['viewport']))
    click = f'click_at_xy({x!r}, {y!r})'
    if wrap:
        click = wrap(click)
    return visual_check_code(frame) + (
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
            yield db

    def sites(self):
        if not self.path.is_file():
            return {}
        with self.open() as db:
            return {row['origin']: row['state'] or 'enabled' for row in db.execute(
                "SELECT origin, state FROM sites LEFT JOIN site_preferences USING(origin) ORDER BY origin")}

    def labels(self, origin):
        if not self.path.is_file():
            return []
        with self.open() as db:
            return [row[0] for row in db.execute('''SELECT label FROM controls WHERE origin=? AND active=1
                UNION SELECT target FROM control_targets JOIN controls ON controls.id=control_targets.control_id
                WHERE controls.origin=? AND active=1 AND typeof(target)='text' ORDER BY 1''', (origin, origin))]

    def bind_package_target(self, origin, page, key, label):
        # This private alias becomes usable only once Chrome observes a verified
        # effect for the control. It must never appear as a user-facing button.
        control = hashlib.sha256(json.dumps([origin, page, label]).encode()).hexdigest()[:24]
        with self.open() as db:
            db.execute('''INSERT INTO control_targets SELECT ?,?,?,? WHERE NOT EXISTS
                (SELECT 1 FROM site_preferences WHERE origin=?)
                ON CONFLICT(origin,page,target) DO UPDATE SET control_id=excluded.control_id
                WHERE control_id!=excluded.control_id''', (origin, page, key, control, origin))

    def set_site_state(self, origin, action):
        with self.open() as db:
            if action == 'enable':
                db.execute('DELETE FROM site_preferences WHERE origin=?', (origin,))
                db.execute('INSERT OR IGNORE INTO sites VALUES (?, ?)', (origin, urlsplit(origin).hostname))
            else:
                state = 'disabled' if action == 'disable' else 'removed'
                db.execute('INSERT OR REPLACE INTO site_preferences VALUES (?, ?)', (origin, state))
                if action == 'remove':
                    db.execute('DELETE FROM control_targets WHERE origin=?', (origin,))
                    db.execute('DELETE FROM controls WHERE origin=?', (origin,))

    def record(self, observations, *, target=None):
        if not observations:
            return
        with self.open() as db:
            for origin, page, control in observations:
                if db.execute('SELECT 1 FROM site_preferences WHERE origin=?', (origin,)).fetchone():
                    continue
                db.execute('INSERT OR IGNORE INTO sites VALUES (?, ?)', (origin, urlsplit(origin).hostname))
                if control is None:
                    continue
                label, element, state, value = control
                key = hashlib.sha256(json.dumps([origin, page, label]).encode()).hexdigest()[:24]
                db.execute('''INSERT INTO controls VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET element_id=excluded.element_id,
                    state=excluded.state, value=excluded.value, revision=excluded.revision, active=1
                    WHERE excluded.active=1''',
                           (key, origin, page, label, element, state, value, secrets.token_hex(8), bool(state)))

                if target and target != label:
                    if state:
                        db.execute('INSERT OR REPLACE INTO control_targets VALUES (?, ?, ?, ?)',
                                   (origin, page, target, key))
                    else:
                        # A matched alias becomes discoverable only when this control gains proof.
                        db.execute('''INSERT OR IGNORE INTO control_targets
                            SELECT origin, page, ?, id FROM controls WHERE id=? AND element_id=?''',
                                   (target, key, element))
                if target and state:
                    return key

    def list(self, origin, page, label=None, *, limit=25):
        with self.open() as db:
            return [dict(row) for row in db.execute(
                '''SELECT id, label, element_id, state, value FROM controls WHERE origin=? AND page=? AND active=1
                AND NOT EXISTS (SELECT 1 FROM site_preferences WHERE origin=controls.origin)
                AND (? IS NULL OR label=? OR id IN (SELECT control_id FROM control_targets
                WHERE origin=controls.origin AND page=controls.page AND target=?)) ORDER BY label LIMIT ?''',
                (origin, page, label, label, label, limit))]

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
    if state == 'control-feedback':
        return value in ('replaced', 'group-closed')
    if state == 'panel-visible':
        return isinstance(value, str) and 0 < len(value) <= 128 and value.isprintable() and not any(
            letter.isspace() for letter in value)
    if state in ('ui-shown', 'ui-hidden'):
        return isinstance(value, str) and re.fullmatch(r'(id:[A-Za-z0-9_:.-]{1,128}|(?:role|tag):[a-z][a-z0-9-]{0,127})', value) is not None
    return state in STATES and value in ('true', 'false')


def package_key(package, step):
    return hashlib.sha256(json.dumps([package, step], ensure_ascii=False).encode()).digest()


def package_eval(js, catalog, package, step, expression):
    """Resolve a package's UI target in the same catalog as a native named click.

    The package retains its project, editor and duplicate-submission checks. The
    resolver never dispatches a click. Its callback supplies the trusted UI scope.
    """
    fallback = '(() => {const packagePick = find => find(); return ' + expression + '})()'
    if catalog is None:
        return js(fallback)
    url = js('[location.origin,location.pathname]')
    key = package_key(package, step)
    try:
        origin, page = page_key(url)
        hints = catalog.list(origin, page, key)
        known = [] if hints else catalog.list(origin, page, limit=-1)
    except (ValueError, OSError, sqlite3.Error):
        return js(fallback)
    hint = {field: hints[0][field] for field in ('label', 'element_id', 'state')} if len(hints) == 1 else None
    code = r"""
    let selected = null;
    const packagePick = (find, allowed) => {
        if (location.origin !== origin || location.pathname !== path) return [];
        const cached = hint && catalogButton(hint, true);
        if (cached && allowed(cached)) return [cached];
        // A public click can have learned this control before the package's
        // first invocation. Use the same entry, including its current identity.
        for (const entry of known) {
            let node;
            if (entry.element_id) {
                node = document.getElementById(entry.element_id);
            } else {
                const named = document.querySelectorAll('[aria-label=' + CSS.escape(entry.label) + ']');
                node = named.length === 1 ? named[0] : null;
            }
            if (node && allowed(node) && catalogButton(entry, true) === node) {
                selected = entry.label;
                return [node];
            }
        }
        const found = find();
        if (found.length === 1 && usable(found[0])) selected = label(found[0]);
        return found;
    };
    """
    identities = [{field: row[field] for field in ('label', 'element_id', 'state')} for row in known]
    prefix = 'const [origin,path,hint,known]=' + json.dumps([*url, hint, identities]) + ';'
    data = js('(async () => {' + BUTTONS + prefix + code +
              'const value=await (' + expression + '); return {value,selected};})()')
    selected = data.get('selected')
    if isinstance(selected, str) and 0 < len(selected) <= 100 and selected.isprintable():
        try:
            catalog.bind_package_target(origin, page, key, selected)
        except (OSError, sqlite3.Error):
            pass  # A failed catalog write must never repeat an action already dispatched.
    return data['value']


def install_package_picker(namespace, package, path):
    catalog = ClickCatalog(Path(path)) if path is not None else None
    namespace['catalog_js'] = partial(package_eval, namespace['js'], catalog, package)


def package_prelude(package, catalog):
    path = str(catalog.path) if catalog is not None else None
    return f"__import__('runpy').run_path({__file__!r})['install_package_picker'](globals(), {package!r}, {path!r})"


class PageLearning:
    """Correlate page events with native commands on the exact owned attachment."""
    def __init__(self, catalog):
        self.catalog = catalog
        self.binding = 'hermesObserve_' + secrets.token_hex(8)
        self.world = self.binding
        self.lock = threading.Lock()
        self.confirmation_ready = threading.Condition(self.lock)
        self.attached = {}
        self.evaluating = set()
        self.pressed = {}
        self.releasing = {}
        self.awaiting_confirmation = {}
        self.pending_routes = {}
        self.late_clicks = {}
        self.observations = deque(maxlen=128)

    def attach(self, wire, sid):
        with self.lock:
            self.attached[sid] = None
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

    def discard_navigation(self, sid):
        with self.lock:
            self.pending_routes.pop(sid, None)
            self.late_clicks.pop(sid, None)

    def _check_late_click(self, wire, sid):
        # Check on ordinary browser activity in the originating attachment. This
        # reads sensor state; it never dispatches another input or starts a job.
        with self.lock:
            saved = self.late_clicks.get(sid)
            if saved is None:
                return
            watch, context, origin, page, label, element = saved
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
                self.observations.append((origin, page, (label, element, proof['state'], proof['value'])))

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
        origin, page, label, element, observation, context = observed
        expression = 'globalThis[' + json.dumps(self.binding + 'Effect') + '](' + json.dumps(observation) + ')'
        try:
            result = wire.call('Runtime.evaluate', {'expression': expression, 'contextId': context,
                                                     'returnByValue': True, 'awaitPromise': True}, sid, timeout=2.6)
            value = result.get('result') if isinstance(result, dict) else None
            proof = value.get('value') if isinstance(value, dict) else None
        except (ConnectionError, OSError, RuntimeError, TimeoutError):
            return  # The original click has already been sent. Let native browsing continue.
        if isinstance(proof, dict) and valid_proof(proof.get('state'), proof.get('value')):
            with self.lock:
                self.observations.append((origin, page, (label, element, proof['state'], proof['value'])))

    def _watch_click(self, sid, params, origin, page, data, watch):
        context = params.get('executionContextId')
        label, element = data['label'], data['element']
        if (type(context) is int and context > 0 and isinstance(watch, str) and re.fullmatch(r'[0-9-]{1,40}', watch)
                and isinstance(label, str) and 0 < len(label) <= 100 and label.isprintable()
                and isinstance(element, str) and len(element) <= 128 and (not element or element.isprintable())):
            self.late_clicks[sid] = (watch, context, origin, page, label, element)

    def _record_location(self, sid, origin, page):
        self.observations.append((origin, page, None))
        route = self.pending_routes.get(sid)
        if route is None:
            return
        source, before, label, element, destination, deadline = route
        expired = time.monotonic() > deadline
        if expired or (origin, page) != (source, before):
            self.pending_routes.pop(sid, None)
            if not expired and (origin, page) == (source, destination):
                self.observations.append((origin, before, (label, element, 'navigation', destination)))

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
            if set(data) == {'url', 'label', 'element', 'watch'} and sid in self.evaluating:
                self._watch_click(sid, params, origin, page, data, data['watch'])
            elif set(data) == {'url'}:
                self._record_location(sid, origin, page)
            elif self._matches_click(sid, data):
                self.pending_routes.pop(sid, None)
                self.confirmation_ready.notify_all()
                label, element = data['label'], data['element']
                state, value = data['state'], data['value']
                if not (isinstance(label, str) and 0 < len(label) <= 100 and label.isprintable()
                        and isinstance(element, str) and len(element) <= 128 and (not element or element.isprintable())):
                    return True
                if state == 'navigation':
                    if isinstance(value, str) and 0 < len(value) <= 2048 and value.startswith('/'):
                        _, destination = page_key([origin, value])
                        if page != destination:
                            self.pending_routes[sid] = (origin, page, label, element, destination, time.monotonic() + 2)
                elif valid_proof(state, value) or state == value == '':
                    self.observations.append((origin, page, (label, element, state, value)))
                    context = params.get('executionContextId')
                    if 'observation' in data and type(context) is int and context > 0:
                        self.awaiting_confirmation[sid] = (origin, page, label, element, data['observation'], context)
                        self._watch_click(sid, params, origin, page, data, data['observation'])
        return True

    def flush(self):
        with self.lock:
            pending = list(self.observations)
            self.observations.clear()
        try:
            self.catalog.record(pending)
        except (OSError, sqlite3.Error, UnicodeError):
            pass  # Catalog I/O cannot interrupt native browsing.


def page_expression(template, value, url):
    arguments = ', '.join(json.dumps(item, ensure_ascii=True) for item in (value, *url))
    script = template.replace('(ENTRY, ORIGIN, ROUTE)', '(' + arguments + ')')
    return '(() => {' + BUTTONS + ' return ' + script.strip() + '})()'


def controls_on_page(catalog, url, page, label, run_expression):
    origin = url[0]
    entries = catalog.list(origin, page, label)
    matched_name = bool(entries)
    if label and not matched_name:
        entries = catalog.list(origin, page)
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
        result['suggestions'] = suggestions
    return result


def replay_control(entry, url, run_expression):
    """Send at most one click and verify the result on the same page attachment."""
    origin = url[0]
    data = {key: entry[key] for key in ('label', 'element_id', 'state', 'value')}
    if entry.get('selector'):
        data['selector'] = entry['selector']

    if data['state'] == 'navigation':
        destination = run_expression(page_expression(_FIND_LINK, data, url))
        if (not isinstance(destination, str) or not destination.startswith('/')
                or page_key([origin, destination])[1] != data['value']):
            return 'unmatched'
        data['value'] = destination
    if data['state'] == 'link-entry':
        href = run_expression(page_expression(_LINK_HREF, data, url))
        if not isinstance(href, str) or hashlib.sha256(href.encode()).hexdigest() != data['value']:
            return 'unmatched'
        entry_id = run_expression("entry['id']", navigation_entry=True)
        if type(entry_id) is not int:
            return 'unmatched'
        data['value'] = href
        try:
            status = run_expression(page_expression(_CLICK, data, url), click=True)
        except RuntimeError:
            # Chrome can commit the navigation before the renderer answers.
            status = 'link_dispatched'
        if status != 'link_dispatched':
            return status
        committed = (f"entry['id'] != {entry_id} and entry['transitionType'] == 'link' "
                     f"and entry['userTypedURL'] == {href!r}")
        return 'verified' if run_expression(committed, navigation_entry=True, until=True) is True else 'unconfirmed'
    if data['state'] == 'form-navigation':
        before = run_expression(page_expression(_FORM_BEFORE, data, url))
        if (not isinstance(before, list) or len(before) != 2 or not isinstance(before[0], str)
                or page_key([origin, before[0]])[1] != data['value'] or type(before[1]) not in (int, float)):
            return 'unmatched'
        destination, document_time = before
        data['value'] = destination
        try:
            status = run_expression(page_expression(_CLICK, data, url), click=True)
        except RuntimeError:
            # Submitting can destroy the execution context before Chrome returns the click result.
            status = 'form_dispatched'
        if status != 'form_dispatched':
            return status
        arrived = (f'location.origin === {json.dumps(origin)} && location.pathname === {json.dumps(destination)}'
                   f' && performance.timeOrigin !== {json.dumps(document_time)}')
        return 'verified' if run_expression(arrived, until=True) is True else 'unconfirmed'
    status = run_expression(page_expression(_CLICK, data, url), click=True)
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


def catalog_outcome(catalog, entry, status):
    if status == 'verified':
        return {'success': True, 'status': 'ok', 'control': entry['id'], 'dispatched': True}
    if status == 'unmatched' or status not in CLICK_NOT_SENT:
        catalog.stale(entry)
    return fallback(status, dispatched=status not in CLICK_NOT_SENT)


def attempt_dom_control(url, target, run_expression, *, mapping=None, opens=None, previous=None):
    request = {'target': target, **(mapping or {})}
    if opens:
        request['opens'] = opens
    expression = page_expression(_FIND_DOM_CONTROL, request, url)
    candidate = run_expression(expression)
    if mapping and isinstance(candidate, dict) and candidate.get('reason') == 'unmatched':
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
    if mapping:
        candidate['selector'] = mapping['selector']
    return candidate, replay_control(candidate, url, run_expression)


def click_titled_link(url, target, mapping, run_expression):
    request = {**mapping, 'target': ' '.join(target.split())}
    expression = page_expression(_CLICK_TITLED_LINK, request, url)
    result = run_expression(expression, click=True)
    if result.get('reason') == 'obscured':
        # Flow can render its cards while the loading layer still covers the link.
        probe = page_expression(_CLICK_TITLED_LINK, {**request, 'probe': True}, url)
        if run_expression(probe, until=True) is True:
            result = run_expression(expression, click=True)
    reason = result.get('reason')
    if reason in CLICK_NOT_SENT:
        return None
    if reason == 'ambiguous':
        return {**fallback('Multiple controls have this title.', dispatched=False), 'source': 'catalog'}
    expected = [url[0], result['destination']]
    reached = run_expression('[location.origin, location.pathname]', until=expected)
    if reached != expected:
        return {**fallback('unconfirmed', dispatched=True), 'source': 'catalog'}
    return {'success': True, 'status': 'ok', 'source': 'catalog', 'dispatched': True}


def click_by_target(catalog, url, page, target, run_expression, package_control, package_action):
    """Prefer a verified mapping, then inspect for the same target in the owned tab."""
    origin = url[0]
    controls = catalog.list(origin, page, target) if catalog is not None else []
    if package_action:
        hint = None
        if len(controls) == 1:
            hint = {key: controls[0][key] for key in ('label', 'element_id')}
        result = package_action(origin, target, hint, url[1])
        if result is not None:
            # Some buttons must verify the active editor, task or delivery after locating the target.
            # Only rediscover a command outside its handler if it explicitly reports a missing target.
            missing = (result.get('dispatched') is False and result.get('reason') in
                       {'unmatched', 'obscured'} and not result.get('_guarded_visual'))
            if not missing:
                return result
    if catalog is not None and not controls:
        controls = controls_on_page(catalog, url, page, target, run_expression)['controls']
    entry = catalog.get(controls[0]['id'], origin, page) if len(controls) == 1 else None
    if entry is not None:
        previous = (entry['state'], entry['value'])
        status = replay_control(entry, url, run_expression)
        if status not in ('unmatched', 'obscured'):
            result = {**catalog_outcome(catalog, entry, status), 'source': 'catalog'}
            if status == 'verified' and previous != (entry['state'], entry['value']):
                proof = (entry['label'], entry['element_id'], entry['state'], entry['value'])
                catalog.record([(origin, page, proof)])
                result['repaired'] = True
            return result
        if status == 'unmatched':
            catalog.stale(entry)

    # Use the original label for lookups after the display name of a cached link was resolved.
    requested_target = target
    target = entry['label'] if entry else target
    mapped = package_control(origin, requested_target, url[1]) if package_control else None
    if mapped and 'card' in mapped:
        outcome = click_titled_link(url, target, mapped, run_expression)
        if outcome is not None:
            return outcome
        mapped = None
    opens = entry['value'] if entry and entry['state'] == 'selector-visible' else None
    source = 'catalog'
    candidate, status = None, 'unmatched'
    if mapped and (not entry or requested_target != target):
        candidate, status = attempt_dom_control(url, target, run_expression, mapping=mapped)
        opens = mapped.get('opens')
    if status in ('unmatched', 'obscured'):
        source = 'dom'
        # A reconstructed DOM node can only demonstrate these effects after dispatch.
        observed_effects = ('ui-shown', 'ui-hidden', 'control-feedback')
        previous = entry if entry and entry['state'] not in observed_effects else None
        candidate, status = attempt_dom_control(url, target, run_expression, opens=opens, previous=previous)
    if status != 'verified':
        if (catalog is not None and candidate and status == 'unconfirmed'
                and candidate['label'] != requested_target and 0 < len(candidate['label']) <= 100
                and candidate['label'].isprintable()):
            catalog.record([(origin, page, (candidate['label'], candidate['element_id'], '', ''))],
                           target=requested_target)
        return {**fallback(status, dispatched=status not in CLICK_NOT_SENT), 'source': source}
    result = {'success': True, 'status': 'ok', 'source': source, 'dispatched': True}
    label = candidate['label']
    if catalog is None or not label or len(label) > 100 or not label.isprintable():
        return result
    proof = (candidate['label'], candidate['element_id'], candidate['state'], candidate['value'])
    control_id = catalog.record([(origin, page, proof)], target=requested_target)
    if control_id is not None:
        result.update(control=control_id, repaired=entry is not None)
    return result


def cached_action(catalog, command, run_expression, *, package_control=None, package_action=None):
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
        return click_by_target(catalog, url, page, target, run_expression, package_control, package_action)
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
