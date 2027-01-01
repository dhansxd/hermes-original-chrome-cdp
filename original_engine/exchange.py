"""Private owner-to-store operations. There is no browser or agent-readable value endpoint."""

import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from types import SimpleNamespace

from .harness import EngineError
from .private_ui import wording
from .vault import PROVIDER_FAILURES, Vault


def _capabilities(backend):
    if backend is None:
        raise EngineError('not_found')
    try:
        if getattr(backend, 'configured', True) is not False:
            ops = getattr(backend, 'capabilities', None)
            return None if ops is None else frozenset(ops)
    except Exception:
        raise EngineError('provider_operation_unavailable') from None
    raise EngineError('provider_configuration_required')


class _HermesItem:
    """A private source/sink supplied by a trusted Hermes caller, never a tool argument."""

    def __init__(self, port, kind=None, label=None):
        self.port = port
        self.kind, self.label = kind, label
        self.capabilities = {'use', 'view', 'copy'} if port.read is not None else set()
        if port.write is not None:
            self.capabilities.add('save')

    def for_item(self, *, kind, label):
        return _HermesItem(self.port, kind, label)

    def perform(self, action, ref, *, value=None, consume=None):
        if action == 'apply' and self.port.read is not None:
            try:
                secret = self.port.read(self.kind, self.label)
            except EngineError:
                # The source failed before consume; no input has reached the site.
                return 'provider_unavailable'
            if secret is None:
                return 'not_found'
            return 'used' if consume(secret) else 'unconfirmed'
        if action == 'add' and self.port.write is not None:
            result = self.port.write(self.kind, self.label, value)
            if result is True:
                return 'saved'
            if type(result) is str and result == 'label_exists':
                return result
            return 'unconfirmed'
        return 'provider_operation_unavailable'


class Stores:
    """Trusted integrations register a backend in process, never from tool arguments."""

    def __init__(self, workspace):
        self.workspace = workspace
        self.backends = {}
        self.lock = threading.Lock()

    def register(self, name, backend):
        if (type(name) is not str or not name.strip() or not name.isprintable()
                or name == 'keychain' or not callable(getattr(backend, 'perform', None))):
            raise ValueError('invalid_provider')
        with self.lock:
            if name in self.backends:
                raise ValueError('duplicate_provider')
            self.backends[name] = backend

    @contextmanager
    def with_hermes(self, callbacks):
        # Never publish the caller's callbacks to another task, even under the same alias.
        scoped = Stores(self.workspace)
        with self.lock:
            scoped.backends.update(self.backends)
        ports = []
        try:
            for alias, (read, write) in callbacks.items():
                port = SimpleNamespace(read=read, write=write)
                ports.append(port)
                scoped.register(alias, _HermesItem(port))
            yield scoped
        finally:
            # A closed presenter can still hold an old request.
            for port in ports:
                port.read = port.write = None

    def resolve(self, name, kind, label, *, operation=None):
        store, ref, allowed = self._item(name, kind, label, operation)
        if operation and allowed is not None and operation not in allowed:
            raise EngineError('provider_operation_unavailable')
        return store, ref

    def for_result(self, name, kind, label):
        try:
            store, ref = self.resolve(name, kind, label, operation='save')
            return store, ref, None
        except EngineError as exc:
            if str(exc) not in PROVIDER_FAILURES:
                raise
            # Rebuild only the original receipt binding. Never switch storage providers.
            store = Vault(self.workspace, use_keychain=False)
            return store, store.item(kind, label, provider=name), str(exc)

    def for_site(self, name, kind, label):
        store, ref, allowed = self._item(name, kind, label)
        use, save = (allowed is None or op in allowed for op in ('use', 'save'))
        if not use and not save:
            raise EngineError('provider_operation_unavailable')
        return store, ref, use, save

    def _backend(self, name):
        with self.lock:
            backend = self.backends.get(name)
        if backend is None:
            raise EngineError('provider_unavailable')
        return backend, _capabilities(backend)

    def _item(self, name, kind, label, operation=None):
        allowed = None
        if name == 'keychain':
            store = Vault(self.workspace)
        else:
            backend, allowed = self._backend(name)
            if operation and allowed is not None and operation not in allowed:
                raise EngineError('provider_operation_unavailable')
            try:
                selected = callable(getattr(backend, 'for_item', None))
                if selected:
                    backend = backend.for_item(kind=kind, label=label)
                if backend is not None and not callable(getattr(backend, 'perform', None)):
                    raise ValueError()
            except Exception:
                raise EngineError('provider_operation_unavailable') from None
            if selected and (item_ops := _capabilities(backend)) is not None:
                allowed = item_ops if allowed is None else allowed & item_ops
            # The selected item can be a write-only destination. An add receipt
            # does not imply the backend can supply the saved value for comparison.
            readable = allowed is None or not allowed.isdisjoint({'use', 'view', 'copy'})
            store = Vault(self.workspace, backend, can_read_back=readable)
        return store, store.item(kind, label, provider=name), allowed


@dataclass(frozen=True)
class Item:
    owner: str
    task: str
    operation: str
    provider: str
    kind: str
    label: str = ''
    source_provider: str = ''
    source_label: str = ''


class ItemRequest:
    def __init__(self, stores, owner, task, spec, *, clock=time.monotonic, site_value=None, site=None):
        fields = {'operation', 'provider', 'kind', 'label'}
        if type(spec) is not dict or spec.get('operation') not in ('save', 'view', 'update', 'delete', 'copy'):
            raise EngineError('invalid_credential_request')
        if spec['operation'] == 'copy':
            fields.update(('source_provider', 'source_label'))
        if spec['operation'] == 'save' and 'label' not in spec:
            fields.remove('label')
        if not owner or not task or set(spec) != fields or not all(
                type(v) is str and v.strip() and v.isprintable() and len(v) <= 160 for v in spec.values()):
            raise EngineError('invalid_credential_request')
        self.destination = d = Item(owner, task, **spec)
        self._site_value = site_value
        self.site = site or {}
        if not d.label and site_value is None:
            # The provider is known now. Resolve the item only after the owner names it.
            if d.provider != 'keychain':
                _, allowed = stores._backend(d.provider)
                if allowed is not None and 'save' not in allowed:
                    raise EngineError('provider_operation_unavailable')
            self.stores = stores
        elif site_value is None:
            self.store, self.ref = stores.resolve(d.provider, d.kind, d.label,
                                                 operation='save' if d.operation == 'copy' else d.operation)
        elif d.operation != 'view' or not callable(site_value):
            raise EngineError('invalid_credential_request')
        if d.operation == 'copy':
            if (d.source_provider, d.source_label) == (d.provider, d.label):
                raise EngineError('same_item')
            self.source, self.original = stores.resolve(d.source_provider, d.kind, d.source_label, operation='copy')
        self.clock = clock
        self.deadline = clock() + (90 if d.kind == 'otp' else 300)
        self.done = threading.Event()
        self.lock = threading.RLock()
        self._status = 'waiting'
        self.cancelled = False
        self._dispatched = False

    def summary(self):
        d = self.destination
        return ' · '.join(filter(None, (d.operation, d.kind, d.source_provider, d.source_label,
                                        d.provider, *self.site.values(), d.label)))

    def describe(self):
        d = self.destination
        return dict(**wording(d), **self.site, operation=d.operation, kind=d.kind, label=d.label, provider=d.provider,
                    source_provider=d.source_provider, source_label=d.source_label,
                    remaining_ms=max(0, int((self.deadline - self.clock()) * 1000)))

    def _finish(self, result):
        if self.done.is_set():
            return self._status
        self._site_value = None
        self._status = result
        self.done.set()
        return result

    def _cancellable(self):
        # A provider can still be reading the source. Only a write or display
        # already dispatched must wait for its actual outcome.
        return self._status in ('waiting', 'showing') or (self._status == 'processing' and not self._dispatched)

    @property
    def status(self):
        with self.lock:
            if self._cancellable() and self.clock() >= self.deadline:
                self._finish('expired')
            return self._status

    def poll_site(self):
        # Same presenter lifecycle as a site form, without an observation callback.
        return self.status

    def _admit(self):
        with self.lock:
            if self.status != 'processing' or self.cancelled:
                return False
            self._dispatched = True
            return True

    def _start(self, owner, operation):
        with self.lock:
            if owner != self.destination.owner or operation != self.destination.operation or self.status != 'waiting':
                return False
            self._status = 'processing'
            return True

    def reveal(self, owner, display):
        """Only an authenticated presenter can provide this sink, never a tool result."""
        site_value = self._site_value
        if not self._start(owner, 'view'):
            return 'inactive'
        shown = False

        def present(value):
            nonlocal shown
            if not self._admit():
                return False
            shown = display(value) is True
            return shown

        if site_value is not None:
            try:
                result = 'used' if site_value(present) else 'unconfirmed'
            except Exception:
                result = 'unconfirmed'
            finally:
                self._site_value = None
        else:
            result = self.store.apply(self.ref, present)
        with self.lock:
            if result == 'used' and shown and not self.cancelled and self.clock() < self.deadline:
                self._status = 'showing'
                return self._status
            return self._finish('unconfirmed' if shown else result)

    def receive(self, owner, action, value=None):
        with self.lock:
            if owner != self.destination.owner:
                return 'inactive'
            state = self.status
            if action in ('status', 'resume_input'):
                return state
            if action in ('cancel', 'expire'):
                self.cancelled = True
                reason = 'expired' if action == 'expire' else 'cancelled'
                return self._finish(reason) if self._cancellable() else state
            if state == 'showing' and action == 'done':
                return self._finish('viewed')
            if action not in ('save', 'copy', 'update', 'delete') or not self._start(owner, action):
                return 'inactive'
        if action == 'save' and not self.destination.label:
            d = self.destination
            try:
                if type(value) is not dict or set(value) != {'label', 'value'}:
                    raise ValueError()
                label = value['label']
                if type(label) is not str or not label.strip() or not label.isprintable() or len(label) > 160:
                    raise ValueError()
                store, ref = self.stores.resolve(d.provider, d.kind, label, operation='save')
                result = store.save(ref, value['value'], admit=self._admit)
            except ValueError:
                result = 'invalid_label'
            except EngineError as error:
                result = str(error) if str(error) in PROVIDER_FAILURES else 'provider_operation_unavailable'
        elif action == 'delete':
            result = self.store.remove(self.ref, admit=self._admit)
        elif action == 'copy':
            outcome = None

            def write(secret):
                nonlocal outcome
                outcome = self.store.save(self.ref, secret, admit=self._admit)
                return True

            source = self.source.apply(self.original, write)
            result = outcome if outcome is not None else source
        else:
            result = self.store.save(self.ref, value, replace=action == 'update', admit=self._admit)
        with self.lock:
            return self._finish(result)
