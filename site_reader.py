"""Explicit, read-only site lookup for native browser_exec on the experimental branch."""
import json

from site_packages import packages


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
