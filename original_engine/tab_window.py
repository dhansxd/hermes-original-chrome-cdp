"""Move one displaced task tab using Chrome's native macOS tab menu."""

import time

from .harness import EngineError
from .native_surface import _frame, _same_process


def _one(items):
    items = list(items)
    if len(items) != 1:
        raise EngineError('tab_destination_unconfirmed')
    return items[0]


def _tabs(ax, root):
    # Only the Chrome tab strip, never a tab control inside a web page.
    nodes = [root]
    while nodes:
        node = nodes.pop()
        if ax.text(node, 'AXRole') in ('AXWebArea', 'AXScrollArea', 'AXMenu'):
            continue
        if ax.text(node, 'AXSubrole') == 'AXTabButton':
            yield node
        else:
            nodes.extend(ax.children(node))


def _destination(label, count):
    if count == 1:
        return {label}
    n = count - 1
    return {f'{label} dan {n} Tab Lainnya', f'{label} and {n} other tab' + ('s' if n > 1 else '')}


def return_tab(relay, target, source, anchor, active):
    if '.' in __package__:
        from ..consent import AX
        from ..startup import _chrome_windows
    else:
        from consent import AX
        from startup import _chrome_windows

    ax = AX()
    pid = relay.identity['pid']
    menu = None

    def binding():
        relay.check_device()
        if (not active() or not _same_process(relay.identity) or relay.private_phase
                or relay.private_residue or relay.dialog_sessions):
            raise EngineError('tab_ownership_changed')
        current, frame = _frame(relay, target)
        home, original = _frame(relay, anchor)
        if current != source or home != relay.main_window or frame == original:
            raise EngineError('tab_ownership_changed')
        page = _one(p for p in relay._inventory() if p['targetId'] == target
                    and p.get('browserContextId') == relay.context and p.get('title'))
        windows = [w for w in _chrome_windows(ax, pid) if ax.text(w, 'AXSubrole') == 'AXStandardWindow']
        peer = _one(w for w in windows if ax.geometry(w) == frame)
        owner = _one(w for w in windows if ax.geometry(w) == original)
        tab = _one(t for t in _tabs(ax, peer) if ax.text(t, 'AXTitle') == page['title'])
        tabs = list(_tabs(ax, owner))
        title = ax.text(owner, 'AXTitle')
        labels = {ax.text(t, 'AXTitle') for t in tabs}
        label = _one(t for t in labels if t and title.startswith(t + ' - Google Chrome'))
        return peer, tab, _destination(label, len(tabs))

    try:
        peer, tab, names = binding()
        app = ax.ax.AXUIElementCreateApplication(pid)
        ax.refs.append(app)

        def menus():
            return [m for root in (app, peer, tab) for m in ax.children(root)
                    if ax.text(m, 'AXRole') == 'AXMenu']

        if menus():
            raise EngineError('tab_menu_busy')
        ax.ax.AXUIElementPerformAction(tab, ax.string('AXShowMenu'))
        until = time.monotonic() + 1
        while not (opened := menus()) and time.monotonic() < until:
            time.sleep(.04)
        menu = _one(opened)
        move = _one(item for item in ax.children(menu) if ax.text(item, 'AXTitle') in
                    ('Pindahkan Tab ke Jendela Lain', 'Move Tab to Another Window'))
        submenu = _one(m for m in ax.children(move) if ax.text(m, 'AXRole') == 'AXMenu')
        destination = _one(item for item in ax.children(submenu) if ax.text(item, 'AXTitle') in names)
        current, selected, check = binding()
        if (not ax.cf.CFEqual(peer, current) or not ax.cf.CFEqual(tab, selected) or check != names
                or not ax.cf.CFEqual(menu, _one(menus()))):
            raise EngineError('tab_ownership_changed')
        ax.ax.AXUIElementPerformAction(destination, ax.string('AXPress'))
        menu = None
        until = time.monotonic() + 2
        while _frame(relay, target)[0] != relay.main_window:
            if time.monotonic() >= until:
                raise EngineError('tab_return_unconfirmed')
            time.sleep(.05)
    finally:
        if menu:
            ax.ax.AXUIElementPerformAction(menu, ax.string('AXCancel'))
        ax.clear()
