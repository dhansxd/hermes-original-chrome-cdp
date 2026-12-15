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


def read_site(js, account, target):
    """Match one current account, item and visible control, without returning page content."""
    if not all(isinstance(value, str) and value.strip() for value in (account, target)):
        raise ValueError('Both account and target IDs are required')
    origin = js('location.origin')
    if not isinstance(origin, str) or not origin.startswith(('https://', 'http://')):
        return {'status': 'no_package'}
    matches = list(packages(origin))
    pathname = None
    if any(paths for _, _, _, paths in matches):
        pathname = js('location.pathname')
        matches = [entry for entry in matches if not entry[3] or pathname in entry[3]]
    if len(matches) != 1:
        return {'status': 'conflict' if matches else 'no_package'}
    name, version, fields, _ = matches[0]
    args = json.dumps([origin, account, target, fields, pathname])
    status = js(f'({_LOOKUP})(...{args})')
    if status != 'matched':
        return {'status': status}
    return {'status': status, 'package': name, 'version': version, 'account': account, 'target': target}
