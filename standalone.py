"""Explicit, host-free entry point for local tools and scheduled actions."""
from contextlib import contextmanager

if __package__:
    from .original_engine.task import Task
    from .original_engine.distribution import Distribution
    from .original_engine.windows import Windows
    from .original_engine.harness import EngineError
    from .profiles import get_profile, verify_profile
    from .relay import ChromeSession
else:
    from original_engine.task import Task
    from original_engine.distribution import Distribution
    from original_engine.windows import Windows
    from original_engine.harness import EngineError
    from profiles import get_profile, verify_profile
    from relay import ChromeSession


@contextmanager
def open_task(identity, runtime, data, *, desktop=None, selected_device, session_factory=ChromeSession):
    def require_device():
        if (selected_device() != identity.device or (identity.device == 'local') != (desktop is None)
                or desktop is not None and desktop.device != identity.device):
            raise EngineError('device_changed')
    require_device()
    release = Distribution(runtime)
    release.ensure_installed()
    python = release.python()
    profile = desktop.profile(identity.profile) if desktop else get_profile(identity.profile, data)
    if profile.id != identity.profile:
        raise EngineError('profile_changed')

    def check():
        require_device()
        if desktop:
            if desktop.profile(profile.id).identity != profile.identity:
                raise EngineError('profile_changed')
        else:
            verify_profile(profile, data)

    session = session_factory(data, profile.id, desktop=desktop, check_device=check,
                              profile_identity=profile.identity)
    if desktop is None and isinstance(session, ChromeSession):
        session.ledger = Windows(identity.workspace / 'chrome-windows')
        session.scheduled = True
        session.window_request = (identity.task, (identity.task, identity.conversation, identity.conversation), identity.task)
    task = None
    try:
        task = Task(identity, python, session)
        yield task
    finally:
        try:
            if task is not None:
                task.stop()
        finally:
            if not session.close():
                raise EngineError('cleanup_unconfirmed')
