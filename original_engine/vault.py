"""Purpose-bound Keychain storage. No global search, listing or plaintext tool API."""

import ctypes as c
import re
import sys
from contextlib import ExitStack
from dataclasses import dataclass

from .effects import key
from .receipt_log import change_item


_PREFIX = 'org.original-chrome.private.v1.'
_HEX = re.compile('[a-f0-9]{64}')
PROVIDER_FAILURES = frozenset(('provider_unavailable', 'provider_configuration_required',
                               'provider_operation_unavailable', 'not_found'))
_COMMON = PROVIDER_FAILURES | {'locked', 'cancelled', 'keychain_unavailable', 'unavailable', 'unconfirmed'}
_RESULTS = {
    'add': _COMMON | {'saved', 'label_exists'},
    'update': _COMMON | {'updated'},
    'delete': _COMMON | {'deleted'},
    'apply': _COMMON | {'used', 'invalid_item'},
}


@dataclass(frozen=True)
class Reference:
    service: str
    item: str
    scope: str = ''

    def valid(self):
        return (
            type(self.service) is str
            and self.service.startswith(_PREFIX)
            and _HEX.fullmatch(self.service[len(_PREFIX) :]) is not None
            and type(self.item) is str
            and _HEX.fullmatch(self.item) is not None
            and type(self.scope) is str
            and _HEX.fullmatch(self.scope) is not None
        )


class Vault:
    def __init__(self, workspace, backend=None, *, can_read_back=True, use_keychain=True):
        self.workspace = workspace.resolve()
        self.backend = backend
        self.can_read_back = can_read_back
        if backend is None and use_keychain:
            try:
                self.backend = Keychain()
            except (OSError, RuntimeError, AttributeError):
                # Keep private one-shot input usable even without local storage.
                pass

    def reference(self, destination, device, label):
        if (
            not isinstance(device, str)
            or not device
            or not device.isprintable()
            or not label
            or not isinstance(label, str)
            or not label.strip()
            or not label.isprintable()
            or len(label) > 100
            or destination.kind in ('otp', 'passkey', 'device')
        ):
            raise ValueError('invalid_storage_scope')
        service = key(
            str(self.workspace),
            destination.owner,
            device,
            destination.profile,
            destination.origin,
            destination.purpose,
            destination.kind,
            destination.context,
        )
        service = _PREFIX + service
        item = key(label)
        return Reference(service, item, key(str(self.workspace), service, item))

    def item(self, kind, label, *, provider='keychain'):
        """An explicitly selected item in this Hermes workspace, not an old site binding."""
        if not all(type(x) is str and x.strip() and x.isprintable() and len(x) <= 160 for x in (kind, label)):
            raise ValueError('invalid_storage_scope')
        service = _PREFIX + key(str(self.workspace), 'standalone', provider, kind)
        item = key(label)
        return Reference(service, item, key(str(self.workspace), service, item))

    def _perform(self, action, ref, *, admit=None, **kwargs):
        if (
            not isinstance(ref, Reference)
            or not ref.valid()
            or ref.scope != key(str(self.workspace), ref.service, ref.item)
        ):
            return 'invalid_reference'
        if self.backend is None:
            return 'keychain_unavailable'

        def perform():
            # A receipt reservation can wait on SQLite. Revalidate at dispatch, not
            # just before that wait. A refused edit releases only its own intent.
            if admit is not None and not admit():
                return 'cancelled'
            result = self.backend.perform(action, ref, **kwargs)
            # Never pass backend diagnostics, exception text or arbitrary return data to a tool.
            if type(result) is str and result in _RESULTS[action]:
                return result
            return 'unconfirmed'

        try:
            if action in ('update', 'delete'):
                return change_item(self.workspace, key(ref.service, ref.item), perform)
            return perform()
        except Exception:
            return 'unconfirmed'

    def save(self, ref, value, *, replace=False, admit=None):
        if not isinstance(value, str) or not 1 <= len(value) <= 8192:
            return 'empty_or_invalid'
        if type(replace) is not bool:
            return 'invalid_action'
        return self._perform('update' if replace else 'add', ref, value=value, admit=admit)

    def remove(self, ref, *, admit=None):
        return self._perform('delete', ref, admit=admit)

    def apply(self, ref, consume):
        from threading import Lock

        guard = Lock()
        open_callback, used, accepted = True, False, False

        def once(value):
            nonlocal used, accepted
            with guard:
                if not open_callback or used:
                    return False
                used = True
                if not isinstance(value, str) or not 1 <= len(value) <= 8192:
                    return False
                accepted = consume(value) is True
                return accepted

        try:
            outcome = self._perform('apply', ref, consume=once)
        finally:
            with guard:
                open_callback = False
        if outcome == 'used' and not accepted or outcome != 'used' and used:
            return 'unconfirmed'
        return outcome


class Keychain:
    """Apple Security.framework, exact service + account; never pass secret values via argv."""

    def __init__(self):
        if sys.platform != 'darwin':
            raise RuntimeError('keychain_unavailable')
        self.cf = c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        self.sec = c.CDLL('/System/Library/Frameworks/Security.framework/Security')
        ptr = c.c_void_p
        for lib, name, args, result in (
            (self.cf, 'CFStringCreateWithCString', [ptr, c.c_char_p, c.c_uint32], ptr),
            (self.cf, 'CFDataCreate', [ptr, c.c_char_p, c.c_long], ptr),
            (self.cf, 'CFDataGetLength', [ptr], c.c_long),
            (self.cf, 'CFDataGetBytePtr', [ptr], ptr),
            (self.cf, 'CFArrayCreate', [ptr, c.POINTER(ptr), c.c_long, ptr], ptr),
            (self.cf, 'CFDictionaryCreate', [ptr, c.POINTER(ptr), c.POINTER(ptr), c.c_long, ptr, ptr], ptr),
            (self.cf, 'CFRelease', [ptr], None),
            (self.sec, 'SecKeychainCopyDefault', [c.POINTER(ptr)], c.c_int32),
            (self.sec, 'SecKeychainGetStatus', [ptr, c.POINTER(c.c_uint32)], c.c_int32),
            (self.sec, 'SecItemAdd', [ptr, ptr], c.c_int32),
            (self.sec, 'SecItemCopyMatching', [ptr, c.POINTER(ptr)], c.c_int32),
            (self.sec, 'SecItemUpdate', [ptr, ptr], c.c_int32),
            (self.sec, 'SecItemDelete', [ptr], c.c_int32),
        ):
            fn = getattr(lib, name)
            fn.argtypes = args
            fn.restype = result

    def _symbol(self, name):
        return c.c_void_p.in_dll(self.cf if name.startswith('kCF') else self.sec, name).value

    def _destination(self, stack):
        handle = c.c_void_p()
        if self.sec.SecKeychainCopyDefault(c.byref(handle)) or not handle.value:
            return None
        stack.callback(self.cf.CFRelease, handle)
        return handle.value

    def _query(self, stack, ref, operation, value, *, destination):
        # No implicit CF retention: ExitStack holds all keys/values to the end of the operation.
        if not destination:
            raise RuntimeError('keychain_unavailable')

        def owned(ptr):
            if not ptr:
                raise RuntimeError('keychain_unavailable')
            stack.callback(self.cf.CFRelease, ptr)
            return ptr

        def string(text):
            return owned(self.cf.CFStringCreateWithCString(None, text.encode('utf8'), 0x08000100))

        def dictionary(mapping):
            array = c.c_void_p * len(mapping)
            keys = array(*(self._symbol(k) for k in mapping))
            return owned(
                self.cf.CFDictionaryCreate(None, keys, array(*mapping.values()), len(mapping), None, None)
            )

        query = dict(
            kSecClass=self._symbol('kSecClassGenericPassword'),
            kSecAttrService=string(ref.service),
            kSecAttrAccount=string(ref.item),
            kSecAttrSynchronizable=self._symbol('kCFBooleanFalse'),
        )
        attributes = None
        if operation == 'add':
            query.update(kSecUseKeychain=destination)
        else:
            # A service name alone would also match copies in other file keychains.
            only = owned(self.cf.CFArrayCreate(None, (c.c_void_p * 1)(destination), 1, None))
            query.update(
                kSecMatchSearchList=only,
                kSecUseAuthenticationUI=self._symbol('kSecUseAuthenticationUIFail'),
            )
        if operation in ('update', 'add'):
            encoded = value.encode('utf8')
            data = owned(self.cf.CFDataCreate(None, encoded, len(encoded)))
            if operation == 'update':
                attributes = dictionary(dict(kSecValueData=data))
            else:
                query.update(
                    kSecValueData=data, kSecAttrLabel=string('Original Chrome · private browser item')
                )
        if operation == 'apply':
            query.update(
                kSecReturnData=self._symbol('kCFBooleanTrue'),
                kSecMatchLimit=self._symbol('kSecMatchLimitOne'),
            )
        return dictionary(query), attributes

    def perform(self, operation, ref, *, value=None, consume=None):
        if (
            not isinstance(ref, Reference)
            or not ref.valid()
            or operation not in ('add', 'update', 'delete', 'apply')
        ):
            return 'invalid_reference'
        with ExitStack() as stack:
            destination = self._destination(stack)
            status = c.c_uint32()
            if not destination or self.sec.SecKeychainGetStatus(destination, c.byref(status)):
                return 'keychain_unavailable'
            if not status.value & 1:  # kSecUnlockStateStatus
                return 'locked'
            query, attributes = self._query(stack, ref, operation, value, destination=destination)
            data = c.c_void_p()
            if operation == 'add':
                code = self.sec.SecItemAdd(query, None)
            elif operation == 'update':
                code = self.sec.SecItemUpdate(query, attributes)
            elif operation == 'delete':
                code = self.sec.SecItemDelete(query)
            else:
                code = self.sec.SecItemCopyMatching(query, c.byref(data))
            if code:
                return {
                    -25299: 'label_exists',
                    -25300: 'not_found',
                    -25308: 'locked',
                    -25293: 'locked',
                    -128: 'cancelled',
                }.get(code, 'keychain_unavailable')
            if operation == 'apply':
                if not data.value:
                    return 'not_found'
                stack.callback(self.cf.CFRelease, data)
                size = self.cf.CFDataGetLength(data)
                if not 0 < size <= 32768:
                    return 'invalid_item'
                try:
                    raw = c.string_at(self.cf.CFDataGetBytePtr(data), size)
                    return 'used' if consume(raw.decode('utf8')) is True else 'unconfirmed'
                except Exception:
                    return 'unconfirmed'
            return {'add': 'saved', 'update': 'updated', 'delete': 'deleted'}[operation]
