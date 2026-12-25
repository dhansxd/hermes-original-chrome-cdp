"""Purpose-bound Keychain storage. No global search, listing or plaintext tool API."""

import ctypes as c
import sys
from contextlib import ExitStack
from dataclasses import dataclass

from .effects import key


@dataclass(frozen=True)
class Reference:
    service: str
    item: str


class Vault:
    def __init__(self, workspace, backend=None):
        self.workspace = workspace.resolve()
        self.backend = backend or Keychain()

    def reference(self, destination, device, label):
        if (
            not label
            or not isinstance(label, str)
            or not label.strip()
            or not label.isprintable()
            or len(label) > 100
            or destination.kind in ('otp', 'passkey', 'device', 'captcha')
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
        return Reference('org.original-chrome.private.v1.' + service, key(label))

    def save(self, ref, value, *, replace=False):
        if not isinstance(value, str) or not 1 <= len(value) <= 8192:
            return 'empty_or_invalid'
        return self.backend.perform('update' if replace else 'add', ref, value=value)

    def remove(self, ref):
        return self.backend.perform('delete', ref)

    def apply(self, ref, consume):
        return self.backend.perform('apply', ref, consume=consume)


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
            (self.cf, 'CFDictionaryCreate', [ptr, c.POINTER(ptr), c.POINTER(ptr), c.c_long, ptr, ptr], ptr),
            (self.cf, 'CFRelease', [ptr], None),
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

    def _query(self, stack, ref, operation, value):
        # No implicit CF retention: ExitStack holds all keys/values to the end of the operation.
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
        if operation != 'add':
            query.update(kSecUseAuthenticationUI=self._symbol('kSecUseAuthenticationUIFail'))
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
            or not ref.service.startswith('org.original-chrome.private.v1.')
            or not ref.item
            or operation not in ('add', 'update', 'delete', 'apply')
        ):
            return 'invalid_reference'
        with ExitStack() as stack:
            query, attributes = self._query(stack, ref, operation, value)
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
