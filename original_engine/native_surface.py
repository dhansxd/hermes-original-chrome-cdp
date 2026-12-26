"""Read-only Mac interlock. No focus, accessibility prompts, dialog actions or page content."""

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
    if bounds.get('windowState') == 'minimized':
        raise ValueError
    frame = tuple(bounds[k] for k in ('left', 'top', 'width', 'height'))
    if type(info['windowId']) is not int or any(type(v) is not int for v in frame) or min(frame[2:]) <= 0:
        raise ValueError
    return info['windowId'], frame


def _owned_root(ax, pid, frame):
    # Compare only geometry and role. Never ask for document, title or field values.
    matches = [
        node
        for node in ax.roots(pid)
        if ax.text(node, 'AXSubrole') == 'AXStandardWindow' and ax.geometry(node) == frame
    ]
    if len(matches) != 1 or ax.control_pid(matches[0]) != pid:
        raise ValueError
    return matches[0]


def _focus(ax, root):
    # These attributes are flags, not references to the focused control.
    return tuple(ax.attr(root, name) for name in ('AXMain', 'AXFocused'))


def _same_focus(ax, before, after):
    return all(a == b or (a and b and ax.cf.CFEqual(a, b)) for a, b in zip(before, after))


def _blocked(ax, root, pid):
    # Chrome can also publish duplicate top-level references to menus and sheets.
    # Only a path down from the identified window is evidence of ownership.
    remaining = 160
    stack = [(root, 0)]
    while stack:
        node, depth = stack.pop()
        remaining -= 1
        if remaining < 0 or depth > 10:
            raise ValueError
        role = ax.text(node, 'AXRole')
        if role in ('AXWebArea', 'AXScrollArea', 'AXTabGroup'):
            continue
        if not role or ax.control_pid(node) != pid:
            raise ValueError
        if role in ('AXSheet', 'AXPopover', 'AXMenu', 'AXDialog'):
            return True
        if role not in ('AXWindow', 'AXGroup', 'AXToolbar', 'AXSplitGroup', 'AXUnknown'):
            continue
        if ax.text(node, 'AXSubrole') in ('AXApplicationDialog', 'AXSystemDialog', 'AXDialog'):
            return True
        children = ax.children(node)
        if not depth and not children:
            raise ValueError
        if len(stack) + len(children) > remaining:
            raise ValueError
        stack.extend((child, depth + 1) for child in children)
    return False


class NativeSurface:
    """One instance per writer, including engine replacements during private work."""

    def __init__(self, relay):
        self.relay = relay
        self.lock = threading.Lock()
        self.held = None
        self.status = None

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
            root = _owned_root(ax, pid, frame)
            focus = _focus(ax, root)
            present = _blocked(ax, root, pid)
            if (
                self.relay.identity != identity
                or not _same_process(identity)
                or not ax.cf.CFEqual(root, _owned_root(ax, pid, frame))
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
