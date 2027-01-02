"""Chrome application controls in the existing task writer, not a second page driver."""

import json
import subprocess
import sys
import tempfile
from contextlib import contextmanager, nullcontext, suppress

from .catalog import CHROME
from .distribution import _environment
from .effects import key
from .harness import EngineError
from .native_surface import _frame, _same_process
from .peekaboo_runtime import PeekabooRuntime
from .windows import _chrome_ax, visibility


def _bounds(row):
    return tuple(row['bounds'][key] for key in ('x', 'y', 'width', 'height'))


def _window(inventory, pid, frame):
    info = inventory['target_application_info']
    if info['pid'] != pid or info['bundle_id'] != 'com.google.Chrome':
        raise EngineError('chrome_process_changed')
    matches = [w['window_id'] for w in inventory['windows'] if _bounds(w) == frame]
    if len(matches) != 1 or type(matches[0]) is not int or matches[0] <= 0:
        raise EngineError('chrome_window_unconfirmed')
    return matches[0]


_PRESS = ('AXButton', 'AXMenuButton', 'AXPopUpButton', 'AXCheckBox', 'AXRadioButton', 'AXDisclosureTriangle')
_FILL = ('AXTextField', 'AXTextArea', 'AXComboBox')


def _app_controls(identity, frame):
    # Peekaboo's table is flat. Use Chrome's AX ancestry to exclude page and tab controls.
    with _chrome_ax(identity) as (ax, windows):
        roots = [w for w in windows if ax.geometry(w) == frame]
        if len(roots) != 1:
            raise EngineError('chrome_window_unconfirmed')
        controls = {}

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
            if title or role == 'AXScrollArea':
                with suppress(RuntimeError):  # A hidden element can lack bounds.
                    controls[role, ax.geometry(node)] = title
            return True

        visit(roots[0])
        return controls


def _targets(snapshot, controls):
    targets = {'press': [], 'fill': [], 'scroll': []}
    for row in snapshot['ui_elements']:
        role = row.get('ax_role')
        if not row.get('id') or not row.get('bounds') or row.get('is_enabled') is False:
            continue
        title = controls.get((role, _bounds(row)))
        if title is None or (title and title not in (row.get('title'), row.get('label'), row.get('description'))):
            continue
        if role in _PRESS and row.get('is_actionable'):
            targets['press'].append((title, row['id']))
        elif role in _FILL:
            targets['fill'].append((title, row['id']))
        elif role == 'AXScrollArea':
            targets['scroll'].append((title or role, row['id']))
    return targets


def _run(binary, root, *args, writer=False):
    env = _environment(root)
    env.update(
        PEEKABOO_CONFIG_DIR=root,
        PEEKABOO_CONFIG_DISABLE_MIGRATION='1',
        CFFIXED_USER_HOME=root,
    )
    command = [binary, *args, '--no-remote', '--json']
    try:
        result = subprocess.run(
            command,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=30,
            check=False,
        )
        reply = json.loads(result.stdout)
        if not result.returncode and reply.get('success') is True:
            return reply['data']
        if not writer or reply.get('mutation_dispatched') is False:
            raise EngineError('peekaboo_' + args[0] + '_failed')
    except (ValueError, KeyError, AttributeError, subprocess.TimeoutExpired):
        if not writer:
            raise EngineError('peekaboo_observation_failed') from None
    except OSError:
        raise EngineError('peekaboo_unavailable') from None
    raise EngineError('outcome_unknown')


@contextmanager
def _menu_focus(chrome, frame):
    # Peekaboo needs the task window in front for a window-specific menu command.
    with _chrome_ax(chrome) as (ax, windows):
        app = ax.ax.AXUIElementCreateApplication(chrome['pid'])
        ax.refs.append(app)
        yes = ax.c.c_void_p.in_dll(ax.cf, 'kCFBooleanTrue')
        no = ax.c.c_void_p.in_dll(ax.cf, 'kCFBooleanFalse')

        def focused_window():
            front = ax.attr(app, 'AXFrontmost')
            if front and ax.cf.CFEqual(front, yes):
                return ax.attr(app, 'AXFocusedWindow')

        previous = None
        with suppress(RuntimeError):
            focused = focused_window()
            targets = [w for w in windows if ax.geometry(w) == frame]
            if (focused and len(targets) == 1 and not ax.cf.CFEqual(focused, targets[0])
                    and any(ax.cf.CFEqual(focused, w) for w in windows)):
                previous = focused

        def restore():
            # Never override a focus change, or reopen a closed/minimized window.
            with suppress(RuntimeError):
                minimized = ax.attr(previous, 'AXMinimized')
                current = focused_window()
                if (minimized is not None and ax.cf.CFEqual(minimized, no)
                        and current and ax.cf.CFEqual(current, targets[0])):
                    ax.ax.AXUIElementPerformAction(previous, ax.string('AXRaise'))

        yield restore if previous else None


def _menu_paths(items, prefix=''):
    for item in items:
        if not item.get('title') or item.get('separator'):
            continue
        path = prefix + item['title']
        yield path
        yield from _menu_paths(item.get('items') or [], path + ' > ')


def operate(identity, engine, intent, active, catalog, record_step):
    relay, target = engine.relay, engine.target
    if sys.platform != 'darwin' or getattr(relay, 'desktop', None) is not None:
        raise EngineError('peekaboo_requires_macos')
    release = PeekabooRuntime(identity.workspace / 'peekaboo')
    release.ensure_installed()
    binary = release.executable()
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

    with tempfile.TemporaryDirectory(dir=engine.root) as root:
        frame = binding(reveal=intent.action != 'read_controls')
        owner = ('--pid', str(pid))
        inventory = _run(binary, root, 'window', 'list', *owner)
        window_id = _window(inventory, pid, frame)
        scope = (*owner, '--window-id', str(window_id))
        # Menu commands resolve their path directly; other controls need a fresh snapshot.
        if intent.action != 'menu':
            snapshot = _run(binary, root, 'see', *scope, '--tree', '--no-screenshot', '--fresh')
            if not snapshot.get('snapshot_reusable') or not snapshot.get('snapshot_id') or binding() != frame:
                raise EngineError('chrome_snapshot_changed')
            targets = _targets(snapshot, _app_controls(chrome, frame))
        if intent.action == 'read_controls' or (intent.action == 'menu' and not intent.label):
            # The window AX tree can omit the application's menu bar.
            menu = _run(binary, root, 'menu', 'list', *scope)
            if menu.get('bundle_id') != 'com.google.Chrome' or binding() != frame:
                raise EngineError('chrome_snapshot_changed')
            menus = menu['menu_structure']
        if intent.action == 'read_controls':
            return {
                'route': 'peekaboo',
                'status': 'verified',
                'target': target,
                'buttons': [label for label, _ in targets['press']],
                'fields': [label for label, _ in targets['fill']],
                'scroll_areas': [label for label, _ in targets['scroll']],
                'menus': [m['title'] for m in menus],
                'items': [
                    i['title'] for m in menus if m['title'] == intent.label
                    for i in m.get('items') or [] if i.get('title') and not i.get('separator')
                ],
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
            labels = _menu_paths(menus) if intent.action == 'menu' else (s for s, _ in targets[intent.action])
            found = [s for s in labels if locator(s) == prior['locator']]
            if len(found) != 1:
                raise EngineError('chrome_control_ambiguous' if found else 'chrome_control_missing')
            label = found[0]
        if intent.action == 'menu':
            command = ('menu', 'click', *scope, '--foreground', '--path', label)
        else:
            matches = [node for title, node in targets[intent.action] if title == label]
            if len(matches) != 1:
                raise EngineError('chrome_control_ambiguous' if matches else 'chrome_control_missing')
            element = (*scope, '--snapshot', snapshot['snapshot_id'], '--on', matches[0])
            if intent.action == 'fill':
                command = ('set-value', *element, '--value', intent.parameters['value'])
            elif intent.action == 'scroll':
                command = ('scroll', *element, '--direction', intent.parameters['direction'],
                           '--amount', str(intent.parameters.get('amount', 1)))
            else:
                command = ('click', *element)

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
        menu_focus = intent.action == 'menu' and len(inventory['windows']) > 1
        with _menu_focus(chrome, frame) if menu_focus else nullcontext() as restore:
            if binding() != frame or engine.surface.check(target):
                raise EngineError('chrome_snapshot_changed')
            if not intent.label and catalog.lookup(CHROME, variant) != prior:
                raise EngineError('chrome_control_missing')
            uncertain = False
            with engine.dispatch():
                try:
                    result = _run(binary, root, *command, writer=True)
                except EngineError as error:
                    if str(error) != 'outcome_unknown' or not intent.expect:
                        raise
                    # Reconcile only by reading the same tab, never by sending the command again.
                    result = {}
                    uncertain = True
            # Chrome may still be queuing the menu operation when Peekaboo returns.
            # Moving focus before an effect is observed can redirect it to another window.
            if restore and target == engine.target and active():
                if result.get('effect') == 'confirmed':
                    restore()
                else:
                    with suppress(EngineError):
                        after = visible_document()
                        if type(after) in (float, int) and after != before:
                            restore()
        # Dispatch is not proof of the requested effect. Never retry a click here.
        reply = {
            'route': 'peekaboo',
            'status': 'executed',
            'target': target,
            'dispatched': True,
            'verified': not intent.expect and result.get('effect') == 'confirmed',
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
