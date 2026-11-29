"""Dismiss informational overlays in the owned Chrome tab."""
import json
from textwrap import indent


MARKER = 'ORIGINAL_CHROME_POPUP='

NOTICE = r"""(function (target, expected, nodeOnly) {
    const page = [location.origin, location.pathname, performance.timeOrigin];
    const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    if (expected && !same(page, expected.page)) return null;
    const visible = e => e.getClientRects().length &&
        e.checkVisibility({visibilityProperty: true, opacityProperty: true});
    const clean = text => (text || '').trim().replace(/\s+/g, ' ').toLowerCase();
    const label = e => clean(e.getAttribute('aria-label') || e.innerText);
    const all = (root, selector) => [...root.querySelectorAll(selector)].filter(visible);
    const controls = 'button, [role="button"]';
    const headings = 'h1, h2, h3, h4, [role="heading"]';
    const matching = (root, labels) => all(root, controls).filter(e => labels.includes(label(e)));

    function inspect() {
        // A working editor, login form, or confirmation needs the user's intended
        // interaction. Only resolve a distinct informational notice here.
        const notices = all(document, 'dialog[open],[role=dialog],[aria-modal=true],[popover]:popover-open,aside,[role=alert],section');
        const dismiss = ['dismiss', 'close popup', 'close notification', 'got it', 'mengerti', 'tutup notifikasi'];
        for (const button of matching(document, dismiss)) {
            if (button.parentElement && !notices.includes(button.parentElement)) notices.push(button.parentElement);
        }
        for (const notice of notices) {
            if (notice.querySelector('form,input,select,textarea,[contenteditable=true]')) continue;
            const heading = clean(notice.querySelector(headings)?.textContent);
            const info = /what.s new|yang baru|changelog|introducing|welcome|selamat datang/.test(heading);
            const labels = info ? [...dismiss, 'close', 'tutup', 'get started', 'mulai'] : dismiss;
            const buttons = matching(notice, labels);
            if (!buttons.length) continue;
            if (target && all(notice, 'button,a[href],[role=button]').some(e =>
                label(e) === target)) continue;
            const kind = [notice.tagName, notice.id, heading, label(buttons[0])].join('|');
            return [kind, buttons];
        }
        return null;
    }

    const overlay = inspect();
    if (!overlay) return null;
    const [kind, matches] = overlay;
    const buttons = [...new Set(matches)];
    const button = buttons.length === 1 ? buttons[0] : null;
    if (nodeOnly) {
        if (expected && expected.kind !== kind) return null;
        return button;
    }
    const name = button && (button.getAttribute('aria-label') || button.innerText || '').trim();
    return {page, kind, label: name};
})"""


def guarded_code(code, *, target='', after=False):
    probe = f'{NOTICE}({json.dumps(target)}, null, false)'
    check = f"_notice = js({probe!r})"
    if after:
        # A background Chrome tab may coalesce the site's first post-navigation timer.
        check += f"\nfor _notice_poll in range(6):\n    if _notice: break\n    wait(.2)\n    _notice = js({probe!r})"
    guard = check + f"\nif _notice:\n    print({MARKER!r} + __import__('json').dumps(_notice))"
    if after:
        return f'{code}\n{guard}'
    return f'{guard}\nelse:\n{indent(code, "    ")}'


def popup_result(native_result):
    if not isinstance(native_result, dict) or not native_result.get('success'):
        return None
    for line in (native_result.get('output') or '').splitlines():
        if line.startswith(MARKER):
            return json.loads(line[len(MARKER):])
    return None


def scoped_expression(expression, notice):
    # Limit the ordinary resolver to the exact dismiss control observed in this document.
    # The next evaluation rechecks the node before sending input.
    marker = 'const usable = element => visible(element)'
    if marker not in expression:
        return expression
    lookup = f"const popupNode = ({NOTICE})('', {json.dumps(notice)}, true);"
    return expression.replace(marker, lookup + 'const usable = element => element === popupNode && visible(element)')
