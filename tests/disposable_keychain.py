"""macOS integration tests only: private file keychains, never the default/search list."""

import ctypes as c
import os
import secrets
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from original_engine.vault import Keychain


class Disposable(Keychain):
    handle = None

    def _destination(self, stack):
        return self.handle

    def _query(self, stack, ref, operation, value, *, destination):
        assert destination and destination == self.handle
        query, attrs = super()._query(stack, ref, operation, value, destination=destination)
        get = self.cf.CFDictionaryGetValue
        assert get(query, self._symbol('kSecAttrSynchronizable')) == self._symbol('kCFBooleanFalse')
        scope = get(query, self._symbol('kSecMatchSearchList'))
        single = get(query, self._symbol('kSecUseKeychain'))
        if operation == 'add':
            assert single == self.handle and not scope
        else:
            assert not single and scope and self.cf.CFArrayGetCount(scope) == 1
            assert self.cf.CFArrayGetValueAtIndex(scope, 0) == self.handle
        return query, attrs


def check(status):
    if status:
        raise RuntimeError('scratch file OSStatus ' + str(status))


@contextmanager
def scratch():
    home = Path.home().resolve()
    temp = Path(os.environ['TMPDIR']).resolve()
    lab = home.parent.parent
    repo_lab = home.parent == Path(__file__).resolve().parents[2] / '.lab/homes' and temp == home / 'tmp'
    tmp_lab = (
        lab.parent == Path('/tmp').resolve()
        and lab.name.startswith('oc-lab.')
        and home in (lab / 'home/core', lab / 'home/main')
        and temp == lab / 'tmp'
        and lab.stat().st_uid == os.getuid()
        and lab.stat().st_mode & 0o777 == 0o700
    )
    if (
        not __debug__
        or sys.platform != 'darwin'
        or os.environ.get('OC_DISPOSABLE_TEST') != 'yes'
        or 'HERMES_HOME' in os.environ
        or not (repo_lab or tmp_lab)
    ):
        raise RuntimeError('Only available in an isolated macOS lab process')
    backend = Disposable()
    cf, sec, ptr = backend.cf, backend.sec, c.c_void_p
    u32, buf, flag = c.c_uint32, c.c_char_p, c.c_ubyte
    for name, args, result in (
        ('CFDictionaryGetValue', [ptr, ptr], ptr),
        ('CFArrayGetCount', [ptr], c.c_long),
        ('CFArrayGetValueAtIndex', [ptr, c.c_long], ptr),
    ):
        fn = getattr(cf, name)
        fn.argtypes, fn.restype = args, result
    for name, args in (
        ('SecKeychainCreate', [buf, u32, buf, flag, ptr, c.POINTER(ptr)]),
        ('SecKeychainLock', [ptr]),
        ('SecKeychainUnlock', [ptr, u32, buf, flag]),
        ('SecKeychainGetPath', [ptr, c.POINTER(u32), buf]),
        ('SecKeychainGetUserInteractionAllowed', [c.POINTER(flag)]),
        ('SecKeychainSetUserInteractionAllowed', [flag]),
    ):
        fn = getattr(sec, name)
        fn.argtypes, fn.restype = args, c.c_int32

    with (
        TemporaryDirectory(prefix='oc-items-', dir='/tmp') as tmp,
        patch.object(
            Keychain, '_destination', side_effect=AssertionError('default store not available in this test')
        ),
    ):
        root = Path(tmp).resolve()
        assert root.parent == Path('/tmp').resolve() and root.stat().st_uid == os.getuid()
        assert root.stat().st_mode & 0o777 == 0o700 and not any(root.iterdir())
        path = root / ('items-' + secrets.token_hex(8) + '.keychain')
        password = secrets.token_urlsafe(32).encode('ascii')
        interaction = flag()
        check(sec.SecKeychainGetUserInteractionAllowed(c.byref(interaction)))
        check(sec.SecKeychainSetUserInteractionAllowed(False))
        handle = ptr()
        try:
            check(sec.SecKeychainCreate(bytes(path), len(password), password, False, None, c.byref(handle)))
            assert handle.value
            actual = c.create_string_buffer(4096)
            size = u32(len(actual))
            check(sec.SecKeychainGetPath(handle, c.byref(size), actual))
            found = Path(os.fsdecode(actual.value)).resolve()
            assert found in (path, path.with_name(path.name + '-db')) and found.is_file()
            backend.handle = handle.value

            def locked(state):
                assert handle.value and handle.value == backend.handle
                if state:
                    check(sec.SecKeychainLock(handle))
                else:
                    check(sec.SecKeychainUnlock(handle, len(password), password, True))
                status = u32()
                check(sec.SecKeychainGetStatus(handle, c.byref(status)))
                assert bool(status.value & 1) is not state

            try:
                yield backend, locked
            finally:
                locked(True)
        finally:
            backend.handle = None
            if handle.value:
                cf.CFRelease(handle)
            check(sec.SecKeychainSetUserInteractionAllowed(interaction))
