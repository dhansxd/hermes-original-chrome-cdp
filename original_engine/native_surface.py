"""Mac interlock and dismissal of Chrome's restore offer on a new recovery window."""

import sys
import threading
import time


def _reader():
    if '.' in __package__:
        from ..native_auth import NativeAX
    else:
        from native_auth import NativeAX
    return NativeAX()


def _same_process(identity):
    import psutil

    return psutil.Process(identity['pid']).create_time() == identity['started']


def _frame(relay, target):
    if relay.closed or relay.disconnected or target not in relay.owned_pages:
        raise ValueError
    info = relay.wire.call('Browser.getWindowForTarget', {'targetId': target}, timeout=1)
    bounds = info['bounds']
    # Chrome reports the restored rectangle while minimized. Require the
    # same unique AX match and stable observations as for a visible window.
    frame = tuple(bounds[k] for k in ('left', 'top', 'width', 'height'))
    if type(info['windowId']) is not int or any(type(v) is not int for v in frame) or min(frame[2:]) <= 0:
        raise ValueError
    return info['windowId'], frame


def _owned_root(ax, pid, frame):
    # Compare only geometry and role. Never ask for document, title or field values.
    windows, bubbles = [], []
    for node in ax.roots(pid):
        subrole = ax.text(node, 'AXSubrole')
        if subrole == 'AXStandardWindow':
            windows.append((node, ax.geometry(node)))
        elif subrole == 'AXUnknown' and ax.text(node, 'AXRole') == 'AXWindow':
            bubbles.append(node)
    matches = [node for node, bounds in windows if bounds == frame]
    if len(matches) != 1 or ax.control_pid(matches[0]) != pid:
        raise ValueError
    return matches[0], _alert_pending(ax, pid, frame, windows, bubbles)


def _alert_pending(ax, pid, frame, windows, bubbles):
    # Chrome exposes the site permission bubble as a sibling, not a descendant.
    # This is evidence to pause only, never authority to act on the bubble.
    left, top, width, height = frame
    for node in bubbles:
        x, y, w, h = ax.geometry(node)
        if x >= left + width or y >= top + height or x + w <= left or y + h <= top:
            continue
        hosts = [
            (a, b, dx, dy)
            for _, (a, b, dx, dy) in windows
            if a <= x and b <= y and x + w <= a + dx and y + h <= b + dy
        ]
        if hosts and frame not in hosts:
            continue
        if ax.control_pid(node) != pid:
            raise ValueError
        children = ax.children(node)
        if len(children) > 160:
            raise ValueError
        for child in children:
            if (
                ax.text(child, 'AXRole') == 'AXGroup'
                and ax.text(child, 'AXSubrole') == 'AXApplicationAlertDialog'
            ):
                if frame not in hosts or ax.control_pid(child) != pid:
                    raise ValueError
                if len(hosts) > 1:
                    # Cascaded Chrome windows can all contain the bubble. Require
                    # the very same AX object under the unique task window, never
                    # inspect the other windows' contents or infer from focus.
                    root, = [n for n, bounds in windows if bounds == frame]
                    if not _blocked(ax, root, pid, match_alert=child):
                        raise ValueError
                return True
    return False


def _focus(ax, root):
    # These attributes are flags, not references to the focused control.
    return tuple(ax.attr(root, name) for name in ('AXMain', 'AXFocused'))


def _restore_close(ax, root, pid):
    # A Chrome-owned alert under this window, never an infobar, a page
    # control, a system sheet or the similarly named window close button.
    alerts = [child for group in ax.children(root) if ax.text(group, 'AXRole') == 'AXGroup'
              for child in ax.children(group) if ax.text(child, 'AXSubrole') == 'AXApplicationAlertDialog']
    if len(alerts) != 1 or ax.text(alerts[0], 'AXTitle') != 'Pulihkan halaman?':
        return None
    if not _blocked(ax, root, pid, match_alert=alerts[0]):
        return None
    buttons, message = [], False
    for node in ax.nodes(alerts[0]):
        role = ax.text(node, 'AXRole')
        if ax.control_pid(node) != pid or role not in (
                'AXGroup', 'AXHeading', 'AXStaticText', 'AXButton', 'AXCheckBox', 'AXLink'):
            return None
        if role == 'AXButton':
            buttons.append((ax.text(node, 'AXTitle'), node))
        elif role == 'AXStaticText' and ax.text(node, 'AXValue') == 'Chrome tidak dinonaktifkan dengan benar.':
            message = True
    if message and [label for label, _ in buttons] == ['Tutup', 'Pulihkan']:
        return buttons[0][1]


def _same_focus(ax, before, after):
    return all(a == b or (a and b and ax.cf.CFEqual(a, b)) for a, b in zip(before, after))


def _automation_infobar(ax, node, pid):
    # Chrome exposes its own persistent CDP status strip as an alert. Match the
    # entire notice; never press Close or change the remote debugging setting.
    if ax.text(node, 'AXTitle') != 'Infobar':
        return False
    groups = ax.children(node)
    # Chrome's compact popup uses three groups for the same notice.
    if len(groups) not in (3, 5):
        return False
    labels = []
    for group in groups:
        if (
            ax.control_pid(group) != pid
            or ax.text(group, 'AXRole') != 'AXGroup'
            or ax.text(group, 'AXSubrole')
        ):
            return False
        children = ax.children(group)
        if len(labels) + len(children) > 3:
            return False
        for child in children:
            role = ax.text(child, 'AXRole')
            if role not in ('AXStaticText', 'AXButton') or ax.control_pid(child) != pid:
                return False
            labels.append((role, ax.text(child, 'AXValue' if role == 'AXStaticText' else 'AXTitle')))
    return labels == [
        ('AXStaticText', 'Chrome sedang dikontrol oleh software uji otomatis'),
        ('AXButton', 'Nonaktifkan di setelan'),
        ('AXButton', 'Tutup'),
    ]


def _blocked(ax, root, pid, *, match_alert=None):
    # Only inspect menus and sheets reached through the identified window.
    remaining = 160
    chips = []
    stack = [(root, 0, None)]
    while stack:
        node, depth, parent = stack.pop()
        remaining -= 1
        if remaining < 0 or depth > 10:
            raise ValueError
        role = ax.text(node, 'AXRole')
        if role in ('AXWebArea', 'AXScrollArea', 'AXTabGroup'):
            continue
        if not role or ax.control_pid(node) != pid:
            raise ValueError
        if role in ('AXSheet', 'AXPopover', 'AXMenu', 'AXDialog'):
            return match_alert is None
        if role not in ('AXWindow', 'AXGroup', 'AXToolbar', 'AXSplitGroup', 'AXUnknown'):
            continue
        subrole = ax.text(node, 'AXSubrole')
        if subrole in ('AXApplicationAlertDialog', 'AXApplicationDialog', 'AXSystemDialog', 'AXDialog'):
            if (
                match_alert is None and role == parent == 'AXGroup'
                and subrole == 'AXApplicationAlertDialog' and _automation_infobar(ax, node, pid)
            ):
                continue
            return match_alert is None or (
                subrole == 'AXApplicationAlertDialog' and ax.cf.CFEqual(node, match_alert)
            )
        children = ax.children(node)
        if not depth and not children:
            raise ValueError
        if len(stack) + len(children) > remaining:
            raise ValueError
        if parent == 'AXToolbar' and role == 'AXGroup' and subrole == 'AXApplicationGroup':
            # Permission chips can start expanding before Chrome publishes the
            # dialog. Inspect only direct roles, never the address field value.
            controls = [(child, ax.text(child, 'AXRole')) for child in children]
            if any(kind == 'AXTextField' for _, kind in controls):
                for child, kind in controls:
                    if kind == 'AXButton':
                        if ax.control_pid(child) != pid:
                            raise ValueError
                        chips.append((child, ax.geometry(child)))
        stack.extend((child, depth + 1, role) for child in children)
    if chips:
        # A moving or unreadable control is inconclusive, not a positive hold.
        # No delay on an ordinary toolbar, and no inferred permission decision.
        time.sleep(0.05)
        if any(ax.geometry(node) != bounds for node, bounds in chips):
            raise ValueError
    return False


class NativeSurface:
    """One instance per writer, including engine replacements during private work."""

    def __init__(self, relay):
        self.relay = relay
        self.lock = threading.Lock()
        self.held = None
        self.status = None

    def dismiss_restore_offer(self, target):
        """Never restore unrelated tabs into the replacement window."""
        relay = self.relay
        if self.check(target) != 'native_dialog_pending':
            return
        with self.lock:
            ax = _reader()
            try:
                ax.deadline = time.monotonic() + 1
                pid = relay.identity['pid']
                window, frame = _frame(relay, target)
                if (self.held != (pid, relay.identity['started'], target, window)
                        or window != relay.main_window or target != relay.initial_target
                        or relay.manual_window or relay.owned_pages != {target}):
                    return
                root, _ = _owned_root(ax, pid, frame)
                button = _restore_close(ax, root, pid)
                if not button:
                    return
                relay.check_device()
                info = relay.wire.call('Target.getTargetInfo', {'targetId': target})['targetInfo']
                if (info.get('url') != 'about:blank' or info.get('browserContextId') != relay.context
                        or _frame(relay, target) != (window, frame) or not _same_process(relay.identity)):
                    return
                current, _ = _owned_root(ax, pid, frame)
                again = _restore_close(ax, current, pid)
                if not again or not ax.cf.CFEqual(button, again):
                    return
                ax.press_button(again, pid)
            except Exception:
                # Never retry an uncertain press. Navigation has its own
                # mandatory surface check before it can reach Chrome.
                return
            finally:
                ax.clear()
        until = time.monotonic() + 1
        while self.check(target) and time.monotonic() < until:
            time.sleep(.05)

    def check(self, target):
        relay = self.relay
        identity = getattr(relay, 'identity', None)
        if (
            sys.platform != 'darwin'
            or getattr(relay, 'desktop', None) is not None
            or not isinstance(identity, dict)
        ):
            # No observation on remote Windows or a session without a local Mac identity.
            return self.status
        if not self.lock.acquire(blocking=False):
            return 'native_surface_unverified'
        try:
            try:
                self.status = self._observe(target, dict(identity))
            except Exception:
                self.status = 'native_surface_unverified'
            if self.status == 'native_surface_unverified' and getattr(relay, 'main_window', None) is not None:
                try:
                    info = relay.wire.call('Browser.getWindowForTarget', {'targetId': target}, timeout=1)
                    if info['windowId'] == relay.main_window and info['bounds']['windowState'] == 'minimized':
                        from .windows import visibility
                        visibility(relay, target, 'normal')
                        self.status = self._observe(target, dict(identity))
                except Exception:
                    self.status = 'native_surface_unverified'
            return self.status
        finally:
            self.lock.release()

    def _observe(self, target, identity):
        pid = identity['pid']
        if type(pid) is not int or pid <= 0 or not _same_process(identity):
            raise ValueError
        window, frame = _frame(self.relay, target)
        binding = (pid, identity['started'], target, window)
        if self.held and binding != self.held:
            raise ValueError
        ax = _reader()
        try:
            if not ax.trusted():
                raise ValueError
            ax.deadline = time.monotonic() + 0.65
            root, alert = _owned_root(ax, pid, frame)
            focus = _focus(ax, root)
            present = alert or _blocked(ax, root, pid)
            if self.relay.identity != identity or not _same_process(identity):
                raise ValueError
            current, still_alert = _owned_root(ax, pid, frame)
            if (
                not ax.cf.CFEqual(root, current)
                or alert != still_alert
                or not _same_focus(ax, focus, _focus(ax, root))
                or _frame(self.relay, target) != (window, frame)
            ):
                raise ValueError
            if present:
                self.held = binding
                return 'native_dialog_pending'
            self.held = None
            return None
        finally:
            ax.clear()
