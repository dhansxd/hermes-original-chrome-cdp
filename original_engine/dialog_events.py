"""Chrome AX notifications only wake up a site check. They never authorize a result."""

from contextlib import contextmanager
import ctypes as c
import sys
import time

from .native_surface import _reader, _same_process


def _subscribe(ax, pid):
    p = c.c_void_p
    callback = c.CFUNCTYPE(None, p, p, p, p)(lambda *_: None)
    api, cf = ax.ax, ax.cf
    api.AXObserverCreate.argtypes = (c.c_int, type(callback), c.POINTER(p))
    api.AXObserverAddNotification.argtypes = (p, p, p, p)
    api.AXObserverGetRunLoopSource.argtypes = (p,)
    api.AXObserverGetRunLoopSource.restype = p
    cf.CFRunLoopGetCurrent.restype = p
    cf.CFRunLoopAddSource.argtypes = cf.CFRunLoopRemoveSource.argtypes = (p, p, p)
    cf.CFRunLoopAddSource.restype = cf.CFRunLoopRemoveSource.restype = None
    cf.CFRunLoopRunInMode.argtypes = (p, c.c_double, c.c_bool)
    app = api.AXUIElementCreateApplication(pid)
    if not app:
        return None
    ax.refs.append(app)
    ax.limit(app)
    observer = p()
    if api.AXObserverCreate(pid, callback, c.byref(observer)):
        return None
    ax.refs.append(observer)
    events = ('AXSheetCreated', 'AXWindowCreated', 'AXFocusedWindowChanged', 'AXUIElementDestroyed')
    registered = [
        name for name in events if not api.AXObserverAddNotification(observer, app, ax.string(name), None)
    ]
    if not registered:
        return None
    source = api.AXObserverGetRunLoopSource(observer)
    loop, mode = cf.CFRunLoopGetCurrent(), ax.string('OriginalChromeVerification')
    if not source or not loop or not mode:
        return None
    # Keep the callback alive until the source has been removed and released.
    return loop, source, mode, callback


@contextmanager
def dialog_events(relay):
    identity = getattr(relay, 'identity', None)
    if sys.platform != 'darwin' or getattr(relay, 'desktop', None) is not None or not isinstance(identity, dict):
        yield time.sleep
        return
    ax = _reader()
    try:
        subscription = None
        try:
            if ax.trusted() and _same_process(identity):
                subscription = _subscribe(ax, identity['pid'])
        except (OSError, RuntimeError):
            # An unavailable notification must not cancel or satisfy the existing site proof.
            pass
        if not subscription:
            yield time.sleep
            return
        loop, source, mode, _callback = subscription
        ax.cf.CFRunLoopAddSource(loop, source, mode)
        try:
            yield lambda seconds: ax.cf.CFRunLoopRunInMode(mode, seconds, True)
        finally:
            ax.cf.CFRunLoopRemoveSource(loop, source, mode)
    finally:
        ax.clear()
