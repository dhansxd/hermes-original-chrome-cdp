"""Execution boundary shared by standalone and the plugin's tool adapter."""
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from .harness import EngineError, Harness


@dataclass(frozen=True)
class Identity:
    workspace: Path
    conversation: str
    task: str
    device: str
    profile: str

    def __post_init__(self):
        if not (self.workspace.is_absolute() and self.conversation and self.task and self.device and self.profile):
            raise EngineError('invalid_identity')


class Task:
    def __init__(self, identity, python, session):
        self.identity = identity
        self.engine = Harness(python, session)
        self.lock = Lock()

    def perform(self, action, *, url=None, target=None):
        if not self.lock.acquire(blocking=False):
            raise EngineError('writer_busy')
        try:
            if action not in {'open', 'new_tab', 'inspect'}:
                raise EngineError('unsupported_action')
            if action != 'inspect' and (not isinstance(url, str) or not url or target is not None):
                raise EngineError('invalid_navigation')
            if action == 'inspect' and (url is not None or (target is not None and not isinstance(target, str))):
                raise EngineError('invalid_inspection')
            if self.engine.proc is None:
                self.engine.__enter__()
            if action == 'inspect':
                result = self.engine.inspect(target)
            else:
                result = self.engine.navigate(url, new=action == 'new_tab')
            return dict(success=True, executor='independent', **result)
        finally:
            self.lock.release()

    def stop(self):
        self.engine.close()
