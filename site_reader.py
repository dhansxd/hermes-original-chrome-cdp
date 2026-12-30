"""Explicit, read-only site lookup for native browser_exec on the experimental branch."""
import json

if __package__:
    from .site_packages import packages, site_manifests
else:
    from site_packages import packages, site_manifests


_LOOKUP = """(origin, account, target, [accountSelector, accountKey, items, itemKey, control], pathname) => {
    if (location.origin !== origin) return 'origin_changed';
    if (pathname !== null && location.pathname !== pathname) return 'route_changed';
    const visible = (root, selector) => Array.from(root.querySelectorAll(selector))
        .filter(el => el.getClientRects().length && getComputedStyle(el).visibility === 'visible');
    try {
        const accounts = visible(document, accountSelector);
        if (accounts.length !== 1 || accounts[0].getAttribute(accountKey) !== account)
            return 'account_mismatch';
        const rows = visible(document, items).filter(row => row.getAttribute(itemKey) === target);
        if (!rows.length) return 'missing_target';
        if (rows.length !== 1) return 'ambiguous_target';
        const controls = visible(rows[0], control);
        if (!controls.length) return 'no_control';
        return controls.length === 1 ? 'matched' : 'ambiguous_control';
    } catch (error) {
        if (error.name === 'SyntaxError') return 'invalid_selector';
        throw error;
    }
}"""


def resolve_site(js, *, check_path=False):
    """Resolve one catalog against the current tab and task snapshot."""
    origin = js('location.origin')
    if not isinstance(origin, str) or not origin.startswith(('https://', 'http://')):
        return 'no_package'
    matches = list(packages(origin))
    pathname = None
    if check_path or any(entry[3] for entry in matches):
        pathname = js('location.pathname')
        matches = [entry for entry in matches if not entry[3] or pathname in entry[3]]
    if len(matches) != 1:
        return 'conflict' if matches else 'no_package'
    name, version, fields, _, observation = matches[0]
    return origin, pathname, name, version, fields, observation


def read_site(js, account, target):
    """Match one current account, item and visible control, without returning page content."""
    if not all(isinstance(value, str) and value.strip() for value in (account, target)):
        raise ValueError('Both account and target IDs are required')
    site = resolve_site(js)
    if isinstance(site, str):
        return {'status': site}
    origin, pathname, name, version, fields, _ = site
    args = json.dumps([origin, account, target, fields, pathname])
    status = js(f'({_LOOKUP})(...{args})')
    if status != 'matched':
        return {'status': status}
    return {'status': status, 'package': name, 'version': version, 'account': account, 'target': target}


def _controls(page):
    origin, path, _ = page
    if not origin.startswith(('https://', 'http://')):
        return
    for manifest in site_manifests(origin):
        if manifest['format'] == 2 and ('paths' not in manifest or path in manifest['paths']):
            for name, control in manifest.get('controls', {}).items():
                yield manifest['id'], manifest['version'], name, control


_PAGE = '[location.origin, location.pathname, performance.timeOrigin]'


def list_controls(js):
    """List names for this route without scanning the DOM or importing site code."""
    return [dict(package=package, name=name, requires=[s for s in ('account', 'target') if s in control])
            for package, _, name, control in _controls(js(_PAGE))]


_RESOLVE = """([origin, path, documentStart], spec, account, target, reveal) => {
    if (location.origin !== origin) return {status: 'origin_changed'};
    if (location.pathname !== path) return {status: 'route_changed'};
    if (performance.timeOrigin !== documentStart) return {status: 'document_changed'};
    const visible = (root, selector) => Array.from(root.querySelectorAll(selector)).filter(el =>
        el.checkVisibility({opacityProperty:true, visibilityProperty:true, contentVisibilityAuto:true}) &&
        !el.closest('[hidden], [aria-hidden="true"]'));
    if (spec.account) {
        const accounts = visible(document, spec.account.selector);
        if (accounts.length !== 1 || accounts[0].getAttribute(spec.account.attribute) !== account)
            return {status: 'account_mismatch'};
    }
    let root = document;
    if (spec.target) {
        const rows = visible(document, spec.target.selector).filter(el =>
            el.getAttribute(spec.target.attribute) === target);
        if (!rows.length) return {status: 'missing_target'};
        if (rows.length > 1) return {status: 'ambiguous_target'};
        root = rows[0];
    }
    const matches = new Set();
    for (const selector of spec.selectors) {
        for (const node of visible(root, selector)) {
            if (!spec.target || node.parentElement.closest(spec.target.selector) === root)
                matches.add(node);
        }
    }
    if (!matches.size) return {status: 'no_control'};
    if (matches.size > 1) return {status: 'ambiguous_control'};
    const [el] = matches;
    if (el.closest(':disabled, [aria-disabled="true"], [inert]')) return {status: 'disabled'};
    const r = el.getBoundingClientRect();
    const x = (Math.max(0, r.left) + Math.min(innerWidth, r.right)) / 2;
    const y = (Math.max(0, r.top) + Math.min(innerHeight, r.bottom)) / 2;
    if (x <= 0 || x >= innerWidth || y <= 0 || y >= innerHeight) return {status: 'offscreen'};
    if (!el.contains(document.elementFromPoint(x, y))) {
        // A neighbouring column can cover a link clipped by its own scroll container.
        // Reveal only a fully clipped link, never click through an overlay.
        if (reveal && el.matches('a[href]') && !document.querySelector(':modal,[aria-modal=true]')) {
            for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
                if (p.scrollWidth <= p.clientWidth || !['auto','scroll','hidden'].includes(getComputedStyle(p).overflowX)) continue;
                const left = p.getBoundingClientRect().left + p.clientLeft;
                if (r.left >= left + p.clientWidth || r.right <= left) {
                    el.scrollIntoView({behavior:'instant', block:'nearest', inline:'nearest', container:'nearest'});
                    return {status:'revealed'};
                }
            }
        }
        return {status: 'obscured'};
    }
    const result = {status: 'matched', point: [x, y]};
    // A native helper such as fill_input uses document.querySelector, not the row scope.
    for (const selector of spec.selectors) {
        const nodes = document.querySelectorAll(selector);
        if (nodes.length === 1 && nodes[0] === el) {
            result.selector = selector;
            break;
        }
    }
    return result;
}"""


def resolve_control(js, package, name, *, account=None, target=None, after_reveal=None):
    """Resolve immediately before a native action. Never cache the returned point or selector."""
    page = js(_PAGE)
    candidates = [entry for entry in _controls(page) if package is None or entry[0] == package]
    if not candidates:
        return {'status': 'no_package'}
    matches = [entry for entry in candidates if entry[2] == name]
    if len(matches) != 1:
        return {'status': 'conflict' if matches else 'no_control'}
    package, version, _, control = matches[0]
    for key, value in (('account', account), ('target', target)):
        if key in control:
            if not isinstance(value, str) or not value.strip():
                return {'status': key + '_required'}
        elif value is not None:
            return {'status': 'unexpected_' + key}
    args = json.dumps([page, control, account, target, after_reveal is not None])
    result = js(f'({_RESOLVE})(...{args})')
    if result['status'] == 'revealed':
        if not after_reveal or not after_reveal():
            return {'status': 'obscured'}
        # Recheck the same document, account, selector and hit point after scrolling.
        args = json.dumps([page, control, account, target])
        result = js(f'({_RESOLVE})(...{args})')
    if result['status'] != 'matched':
        return {'status': result['status']}
    # A concurrent disable or removal during the browser round trip revokes the reference.
    if matches[0] not in _controls(page):
        return {'status': 'no_package'}
    return dict(result, package=package, name=name, version=version)
