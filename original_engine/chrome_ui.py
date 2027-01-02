"""Chrome application controls in the existing task writer, not a second page driver."""

import sys
import time
from contextlib import suppress

from .catalog import CHROME
from .effects import key
from .harness import EngineError
from .native_surface import _frame, _same_process
from .windows import _chrome_ax, visibility


_PRESS = ('AXButton', 'AXMenuButton', 'AXPopUpButton', 'AXCheckBox', 'AXRadioButton', 'AXDisclosureTriangle')
_FILL = ('AXTextField', 'AXTextArea', 'AXComboBox')


def _flag(ax, node, name, default=False):
    value = ax.attr(node, name)
    if value is None:
        return default
    return ax.cf.CFEqual(value, ax.c.c_void_p.in_dll(ax.cf, 'kCFBooleanTrue'))


def _app_controls(ax, window):
    # Use live elements only for this call. Never traverse the page or read field values.
    targets = {'press': [], 'fill': [], 'scroll': []}

    def visit(node):
        role = ax.text(node, 'AXRole')
        if role in ('AXWebArea', 'AXTabGroup', 'AXSheet', 'AXPopover', 'AXDialog'):
            return False
        subrole = ax.text(node, 'AXSubrole')
        if subrole in ('AXApplicationAlertDialog', 'AXApplicationDialog', 'AXSystemDialog', 'AXDialog'):
            return False
        if subrole in ('AXSecureTextField', 'AXCloseButton', 'AXMinimizeButton',
                       'AXZoomButton', 'AXFullScreenButton'):
            return True  # Native, but not a target.
        if role in ('AXWindow', 'AXGroup', 'AXSplitGroup', 'AXToolbar', 'AXUnknown', 'AXScrollArea', 'AXList'):
            # Visit every sibling. An area wrapping the website is not an app scroller.
            native = True
            for child in ax.children(node):
                if not visit(child):
                    native = False
            if role != 'AXScrollArea' or not native:
                return native
        elif role not in _PRESS and role not in _FILL:
            return True
        title = ax.text(node, 'AXTitle') or ax.text(node, 'AXDescription')
        if (title or role == 'AXScrollArea') and _flag(ax, node, 'AXEnabled', True):
            with suppress(RuntimeError):
                ax.geometry(node)  # Skip hidden controls without bounds.
                action = 'press' if role in _PRESS else 'fill' if role in _FILL else 'scroll'
                targets[action].append((title or role, node))
        return True

    visit(window)
    return targets


def _menu_items(ax, node):
    for child in ax.children(node):
        role = ax.text(child, 'AXRole')
        if role == 'AXMenu':
            yield from _menu_items(ax, child)
        elif role in ('AXMenuBarItem', 'AXMenuItem'):
            title = ax.text(child, 'AXTitle')
            if title:
                yield title, child


def _menu_paths(ax, items, prefix=''):
    for title, node in items:
        path = prefix + title
        yield path, node
        yield from _menu_paths(ax, _menu_items(ax, node), path + ' > ')


def _one(items):
    if len(items) != 1:
        raise EngineError('chrome_control_ambiguous' if items else 'chrome_control_missing')
    return items[0]


def _write(ax, node, attribute, value):
    write = ax.ax.AXUIElementSetAttributeValue
    write.argtypes = [ax.c.c_void_p] * 3
    write.restype = ax.c.c_int
    return write(node, ax.string(attribute), value)


def _focused(ax, app):
    if _flag(ax, app, 'AXFrontmost'):
        return ax.attr(app, 'AXFocusedWindow')


def _menu_focus(ax, app, window, windows):
    # The menu bar is application-wide; a toolbar button is window-local.
    previous = _focused(ax, app)
    if previous and ax.cf.CFEqual(previous, window):
        return
    if not previous:
        _write(ax, app, 'AXFrontmost', ax.c.c_void_p.in_dll(ax.cf, 'kCFBooleanTrue'))
    ax.ax.AXUIElementPerformAction(window, ax.string('AXRaise'))
    until = time.monotonic() + 1
    while True:
        current = _focused(ax, app)
        if current and ax.cf.CFEqual(current, window):
            break
        if time.monotonic() >= until:
            raise EngineError('chrome_window_unconfirmed')
        time.sleep(.025)

    def restore():
        with suppress(RuntimeError):
            current = _focused(ax, app)
            if (current and ax.cf.CFEqual(current, window)
                    and not _flag(ax, previous, 'AXMinimized', True)):
                ax.ax.AXUIElementPerformAction(previous, ax.string('AXRaise'))

    if previous and any(ax.cf.CFEqual(previous, w) for w in windows):
        return restore


def _act(ax, node, intent):
    def check(status, *, started=False):
        # A rejected AX attribute/action did not execute. A lost reply or
        # a partially completed scroll is different and must not be retried.
        if not started and status in (-25205, -25206):
            raise EngineError('chrome_control_unsupported')
        if status:
            raise EngineError('outcome_unknown')

    if intent.action == 'fill':
        value = ax.string(intent.parameters['value'])
        check(_write(ax, node, 'AXValue', value))
        with suppress(RuntimeError):
            actual = ax.attr(node, 'AXValue')
            return bool(actual and ax.cf.CFEqual(actual, value))
        return False
    action, count = 'AXPress', 1
    if intent.action == 'scroll':
        direction = intent.parameters['direction']
        count = intent.parameters.get('amount', 1)
        bar = ax.attr(node, 'AXHorizontalScrollBar' if direction in ('left', 'right') else 'AXVerticalScrollBar')
        if bar:
            node = bar
            action = 'AXIncrement' if direction in ('right', 'down') else 'AXDecrement'
        else:
            action = 'AXScroll' + direction.title() + 'ByPage'
    attribute = 'AXValue' if intent.action == 'scroll' else 'AXExpanded'
    before = ax.attr(node, attribute)
    name = ax.string(action)
    for index in range(count):
        check(ax.ax.AXUIElementPerformAction(node, name), started=index > 0)
    if before is not None:
        with suppress(RuntimeError):
            after = ax.attr(node, attribute)
            return after is not None and not ax.cf.CFEqual(before, after)
    return False


def operate(identity, engine, intent, active, catalog, record_step):
    relay, target = engine.relay, engine.target
    if sys.platform != 'darwin' or getattr(relay, 'desktop', None) is not None:
        raise EngineError('chrome_ui_requires_macos')
    chrome = dict(relay.identity)
    pid = chrome['pid']

    def binding(*, reveal=False):
        if not active() or target != engine.target or relay.private_phase or relay.private_residue:
            raise EngineError('chrome_target_changed')
        if relay.identity != chrome or not _same_process(chrome):
            raise EngineError('chrome_process_changed')
        if reveal:
            # Restore only a minimized task window, before taking the action snapshot.
            visibility(relay, target, 'normal')
        window, bounds = _frame(relay, target)
        if window != relay.main_window:
            raise EngineError('chrome_window_unconfirmed')
        return bounds

    frame = binding(reveal=intent.action != 'read_controls')
    with _chrome_ax(chrome) as (ax, windows):
        matches = [w for w in windows if ax.geometry(w) == frame]
        if len(matches) != 1:
            raise EngineError('chrome_window_unconfirmed')
        window = matches[0]
        if intent.action != 'menu':
            targets = _app_controls(ax, window)
            if binding() != frame:
                raise EngineError('chrome_snapshot_changed')
        if intent.action in ('read_controls', 'menu'):
            app = ax.ax.AXUIElementCreateApplication(pid)
            ax.refs.append(app)
            bar = ax.attr(app, 'AXMenuBar')
            owner = ax.c.c_int()
            if not bar or ax.ax.AXUIElementGetPid(bar, ax.c.byref(owner)) or owner.value != pid:
                raise EngineError('chrome_snapshot_changed')
            menus = list(_menu_items(ax, bar))
        if intent.action == 'read_controls':
            if binding() != frame:
                raise EngineError('chrome_snapshot_changed')
            return {
                'route': 'chrome_ax',
                'status': 'verified',
                'target': target,
                'buttons': [label for label, _ in targets['press']],
                'fields': [label for label, _ in targets['fill']],
                'scroll_areas': [label for label, _ in targets['scroll']],
                'menus': [title for title, _ in menus],
                'items': [item for title, menu in menus if title == intent.label
                          for item, _ in _menu_items(ax, menu)],
            }
        # Resolve a shortcut against this window now. Keep no AX IDs, menu text or coordinates.
        def locator(label):
            parts = [s.strip() for s in label.split('>')] if intent.action == 'menu' else [label]
            return intent.action + ':' + key(*parts)

        action = intent.action + ('.' + intent.name if intent.name else '')
        variant = key(action, '' if intent.name else locator(intent.label))
        paused, generation = catalog.policy(CHROME)
        prior = catalog.lookup(CHROME, variant)
        label = intent.label
        if not label:
            if not prior:
                raise EngineError('chrome_control_missing')
            items = _menu_paths(ax, menus) if intent.action == 'menu' else targets[intent.action]
            label, node = _one([(s, n) for s, n in items if locator(s) == prior['locator']])
        elif intent.action == 'menu':
            items = menus
            for part in label.split('>'):
                node = _one([n for title, n in items if title == part.strip()])
                items = _menu_items(ax, node)
        else:
            node = _one([n for title, n in targets[intent.action] if title == label])

        # Chrome UI acts on the displayed tab, not necessarily the CLI's selected tab.
        def visible_document():
            check = 'document.visibilityState === "visible" ? performance.timeOrigin : null'
            return engine.upstream(None, {'helper': 'js', 'args': [check]}).get('output')

        before = visible_document()
        if type(before) not in (float, int):
            raise EngineError('chrome_tab_not_visible')
        if intent.expect:
            page = engine.ui({'mode': 'page'}).get('page')
            if not page or float(page['document']) != before:
                raise EngineError('chrome_snapshot_changed')
        if binding() != frame or engine.surface.check(target) or ax.geometry(window) != frame:
            raise EngineError('chrome_snapshot_changed')
        if not intent.label and catalog.lookup(CHROME, variant) != prior:
            raise EngineError('chrome_control_missing')
        if not _flag(ax, node, 'AXEnabled', True):
            raise EngineError('chrome_control_missing')
        restore = None
        if intent.action == 'menu':
            restore = _menu_focus(ax, app, window, windows)
            focused = _focused(ax, app)
            if not focused or not ax.cf.CFEqual(focused, window) or visible_document() != before:
                raise EngineError('chrome_snapshot_changed')
        uncertain = False
        with engine.dispatch():
            try:
                confirmed = _act(ax, node, intent)
            except EngineError as error:
                if str(error) != 'outcome_unknown' or not intent.expect:
                    raise
                # Reconcile only by reading the same tab, never by sending the command again.
                confirmed = False
                uncertain = True
        # Do not redirect a queued menu action to the previously focused window.
        if target == engine.target and active():
            if not confirmed and intent.action in ('press', 'menu'):
                with suppress(EngineError):
                    after = visible_document()
                    confirmed = type(after) in (float, int) and after != before
            if restore and confirmed:
                restore()
        # Dispatch is not proof of the requested effect. Never retry a click here.
        reply = {
            'route': 'chrome_ax',
            'status': 'executed',
            'target': target,
            'dispatched': True,
            'verified': not intent.expect and confirmed,
        }
        if prior and prior['locator'] == locator(label):
            reply['control'] = action
        if intent.expect and active() and target == engine.target:
            # A heading on the original document cannot prove that navigation happened.
            with suppress(EngineError):
                proof = engine.ui(dict(mode='proof', page=page, destination=page['origin'] + page['path'],
                                       expect=intent.expect))
                reply['verified'] = proof['status'] == 'verified'
        if uncertain and not reply['verified']:
            raise EngineError('outcome_unknown')
        if reply['verified'] and not paused and active() and target == engine.target:
            state = catalog.record(CHROME, variant, action, locator(label), before, generation)
            if state:
                reply['learning'] = state
                if intent.name:
                    record_step(CHROME, action, variant, generation)
        return reply
