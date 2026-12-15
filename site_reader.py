"""Explicit, read-only site lookup for native browser_exec on the experimental branch."""
import json
import os
from pathlib import Path

from package_lifecycle import STATE_DIRECTORY


def _packages(directory, origin):
    for path in directory.glob('*/*/manifest.json'):
        try:
            package = json.loads(path.read_text(encoding='utf-8'))
            if (package['format'] != 1 or package['id'] != path.parents[1].name
                    or package['version'] != path.parent.name
                    or not isinstance(package['origins'], list) or origin not in package['origins']):
                continue
            catalog = package['catalog']
            fields = [catalog[key][field] for key in ('account', 'item')
                      for field in ('selector', 'attribute')]
            fields.append(catalog['control'])
            if all(isinstance(value, str) and value.strip() for value in fields):
                yield package['id'], package['version'], fields
        except (OSError, ValueError, KeyError, TypeError):
            continue


_LOOKUP = """(origin, account, target, [accountSelector, accountKey, items, itemKey, control]) => {
    if (location.origin !== origin) return 'origin_changed';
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
    sites = Path(os.environ['HERMES_HOME']) / 'plugin-data' / STATE_DIRECTORY / 'sites'
    matches = list(_packages(sites, origin))
    if len(matches) != 1:
        return {'status': 'conflict' if matches else 'no_package'}
    name, version, fields = matches[0]
    args = json.dumps([origin, account, target, fields])
    status = js(f'({_LOOKUP})(...{args})')
    if status != 'matched':
        return {'status': status}
    return {'status': status, 'package': name, 'version': version, 'account': account, 'target': target}
