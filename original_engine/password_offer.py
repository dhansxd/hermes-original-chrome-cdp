"""An explicitly chosen Google Password Manager offer in the task's Chrome window."""

import sys
import time

from .native_surface import _focus, _frame, _owned_root, _reader, _same_focus, _same_process


_HEADINGS = {
    'google_save': ('save password', 'simpan sandi'),
    'google_update': ('update password', 'perbarui sandi'),
}
_BUTTONS = {
    'google_save': ('save', 'simpan'),
    'google_update': ('update', 'update password', 'perbarui', 'perbarui kata sandi'),
}


def _walk(ax, pid, root, *, toolbar=False):
    # Never enter web content, a tab strip or a form field. A sheet or menu is not an offer.
    pending = [(root, 0)]
    for _ in range(160):
        if not pending:
            return
        node, depth = pending.pop()
        if depth > 12 or ax.control_pid(node) != pid:
            raise ValueError
        role = ax.text(node, 'AXRole')
        if not role or role in ('AXSheet', 'AXMenu', 'AXPopover', 'AXDialog'):
            raise ValueError
        sub = ax.text(node, 'AXSubrole') if role == 'AXGroup' else ''
        if sub in ('AXApplicationDialog', 'AXSystemDialog', 'AXDialog'):
            raise ValueError
        yield node, role, sub
        if toolbar and sub == 'AXApplicationAlertDialog':
            continue
        if role == 'AXGroup' or (toolbar and role in ('AXWindow', 'AXToolbar', 'AXSplitGroup', 'AXUnknown')):
            pending.extend((n, depth + 1) for n in ax.children(node))
    raise ValueError


def _button(ax, pid, dialog, choice, account):
    title = ' '.join(ax.text(dialog, 'AXTitle').casefold().rstrip('?').split())
    if title not in _HEADINGS[choice]:
        return None
    providers, users, buttons = [], [], []
    for node, role, sub in _walk(ax, pid, dialog):
        if node != dialog and sub == 'AXApplicationAlertDialog':
            return None
        if role not in ('AXLink', 'AXButton', 'AXComboBox'):
            continue
        label = ' '.join(ax.text(node, 'AXTitle').casefold().split()).rstrip(':')
        if role == 'AXLink' and label in ('google password manager', 'pengelola sandi google'):
            providers.append(node)
        elif role == 'AXButton' and label in _BUTTONS[choice]:
            buttons.append(node)
        elif role == 'AXComboBox' and label in ('username', 'nama pengguna'):
            users.append(node)
    if len(providers) != 1 or len(users) != 1 or len(buttons) != 1:
        return None
    # The account is a child of the explicitly labelled username combo, not the combo value.
    fields = [n for n in ax.children(users[0]) if ax.text(n, 'AXRole') == 'AXTextField']
    if (
        len(fields) != 1 or ax.control_pid(fields[0]) != pid
        or ax.text(fields[0], 'AXSubrole') == 'AXSecureTextField'
        or ax.text(fields[0], 'AXValue') != account
    ):
        return None
    return buttons[0]


def _match(ax, pid, frame, choice, account):
    root, alert = _owned_root(ax, pid, frame)
    if not alert:
        return None
    # Geometry alone does not establish ownership. Require the *same* Chrome AX object
    # both under this standard window and inside a separate native browser bubble.
    dialogs = [n for n, _, sub in _walk(ax, pid, root, toolbar=True) if sub == 'AXApplicationAlertDialog']
    if len(dialogs) != 1:
        return None
    siblings = [
        bubble for bubble in ax.roots(pid)
        if ax.text(bubble, 'AXRole') == 'AXWindow' and ax.text(bubble, 'AXSubrole') == 'AXUnknown'
        and ax.control_pid(bubble) == pid
        and any(ax.cf.CFEqual(n, dialogs[0]) for n in ax.children(bubble))
    ]
    if len(siblings) != 1:
        return None
    button = _button(ax, pid, dialogs[0], choice, account)
    if not button:
        return None
    return root, siblings[0], dialogs[0], button


def _page(field, origin):
    def document():
        frame = field._call('Page.getFrameTree')['frameTree']['frame']
        if frame['securityOrigin'] != origin or frame['id'] != field.target or not frame['loaderId']:
            raise ValueError
        return frame['loaderId']

    before = document()
    ctx = field._call('Page.createIsolatedWorld', {'frameId': field.target})
    reply = field._call('Runtime.evaluate', {
        'contextId': ctx['executionContextId'], 'returnByValue': True,
        'expression': 'document.visibilityState==="visible" && !document.prerendering',
    })
    if reply['result'].get('value') is not True or document() != before:
        raise ValueError
    return before


def _press(ax, button):
    ax.limit(button, 1)
    return ax.ax.AXUIElementPerformAction(button, ax.string('AXPress'))


def resolve(task, field, request, account, admit):
    """One admission, no retry. Even a successful AXPress is not a storage receipt."""
    relay, target = field.relay, field.target
    identity = getattr(relay, 'identity', None)
    if sys.platform != 'darwin' or getattr(relay, 'desktop', None) is not None or not isinstance(identity, dict):
        return 'provider_unavailable'
    identity = dict(identity)
    origin, choice = request.destination.origin, request.manager
    deadline = min(request.deadline, request._clock() + 4)
    surface = task.engine.surface

    def current():
        return (
            admit() and task.engine.relay is relay and relay.private_phase
            and relay.private_observer == field.sid and not relay.clients
            and not relay.closed and not relay.disconnected and not relay.dialog_sessions
            and relay.identity == identity and target in relay.owned_pages
            and request._clock() < deadline
        )

    try:
        while current():
            status = surface.check(target)
            # While Chrome animates a toolbar chip the observer has no stable
            # surface yet. Poll only; no browser action without a positive match.
            if status in (None, 'native_surface_unverified'):
                time.sleep(0.1)
                continue
            if status != 'native_dialog_pending' or task.popup() or not current():
                return 'offer_unconfirmed'
            with task._native_lease(), surface.lock:
                ax = _reader()
                try:
                    if not ax.trusted() or not _same_process(identity):
                        return 'provider_unavailable'
                    ax.deadline = time.monotonic() + 2.5
                    doc = _page(field, origin)
                    window, frame = _frame(relay, target)
                    pid = identity['pid']
                    first = _match(ax, pid, frame, choice, account)
                    if not first:
                        return 'offer_mismatch'
                    # A newly painted button can acknowledge a press without doing
                    # anything. Match the same settled controls before acting once.
                    bounds = ax.geometry(first[1]), ax.geometry(first[-1])
                    focus = _focus(ax, first[0])

                    def same_button():
                        if not current() or _frame(relay, target) != (window, frame) or task.popup():
                            return None
                        found = _match(ax, pid, frame, choice, account)
                        if (
                            found and all(ax.cf.CFEqual(a, b) for a, b in zip(first, found))
                            and bounds == (ax.geometry(found[1]), ax.geometry(found[-1]))
                            and _same_focus(ax, focus, _focus(ax, found[0]))
                        ):
                            return found[-1]
                        return None

                    time.sleep(1)
                    if not same_button():
                        return 'offer_unconfirmed'
                    # Profile checks can wait for disk. Inspect the document, children
                    # and exact account/button again after that wait, not before it.
                    relay.check_device()
                    if not current() or _page(field, origin) != doc:
                        return 'offer_unconfirmed'
                    button = same_button()
                    if not button or not _same_process(identity) or not current():
                        return 'offer_unconfirmed'
                    status = _press(ax, button)
                finally:
                    ax.clear()
            if status or _page(field, origin) != doc or _frame(relay, target) != (window, frame):
                return 'offer_unconfirmed'
            while current():
                if not surface.check(target):
                    return choice + '_unverified' if current() else 'offer_unconfirmed'
                time.sleep(0.1)
            return 'offer_unconfirmed'
        return 'offer_not_observed' if request._clock() >= deadline else 'offer_unconfirmed'
    except Exception:
        return 'offer_unconfirmed'
