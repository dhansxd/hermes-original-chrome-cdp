"""On-demand Chrome authentication UI and task-scoped macOS verification."""
import hashlib
import os
import re
import time
from urllib.parse import urlsplit

if __package__:
    from .consent import AX, ConsentError
    from .startup import process_alive
else:
    from consent import AX, ConsentError
    from startup import process_alive


class NativeAX(AX):
    def roots(self, pid):
        app = self.ax.AXUIElementCreateApplication(pid)
        self.refs.append(app)
        windows = self.attr(app, 'AXWindows')
        return [self.cf.CFArrayGetValueAtIndex(windows, i)
                for i in range(self.cf.CFArrayGetCount(windows))] if windows else []

    def control_pid(self, node):
        owner = self.c.c_int()
        self.limit(node)
        if not self.ax.AXUIElementGetPid(node, self.c.byref(owner)) and owner.value > 0:
            return owner.value
        return None

    def apple_auth_helper(self, pid):
        # The secure field in Chrome's passkey sheet may be hosted by an XPC
        # service. Verify the running code, not its display name or bundle path.
        import psutil
        c, cf = self.c, self.cf
        p = c.c_void_p
        try:
            process = psutil.Process(pid)
            if process.uids().effective != os.geteuid():
                return False
            security = c.CDLL('/System/Library/Frameworks/Security.framework/Security')
            key = p.in_dll(security, 'kSecGuestAttributePid')
            cf.CFNumberCreate.restype = cf.CFDictionaryCreate.restype = p
            cf.CFNumberCreate.argtypes = [p, c.c_long, p]
            cf.CFDictionaryCreate.argtypes = [p, p, p, c.c_long, p, p]
            number = p(cf.CFNumberCreate(None, 3, c.byref(c.c_int32(pid))))  # kCFNumberSInt32Type
            if not number:
                return False
            self.refs.append(number)
            attrs = cf.CFDictionaryCreate(None, c.byref(key), c.byref(number), 1, None, None)
            if not attrs:
                return False
            self.refs.append(attrs)
            code, requirement = p(), p()
            security.SecCodeCopyGuestWithAttributes.argtypes = [p, p, c.c_uint, c.POINTER(p)]
            security.SecRequirementCreateWithString.argtypes = [p, c.c_uint, c.POINTER(p)]
            security.SecCodeCheckValidity.argtypes = [p, c.c_uint, p]
            if security.SecCodeCopyGuestWithAttributes(None, attrs, 0, c.byref(code)) or not code:
                return False
            self.refs.append(code)
            rule = self.string('anchor apple and identifier "com.apple.AuthenticationServices.Helper"')
            if security.SecRequirementCreateWithString(rule, 0, c.byref(requirement)) or not requirement:
                return False
            self.refs.append(requirement)
            return security.SecCodeCheckValidity(code, 0, requirement) == 0 and process.is_running()
        except (psutil.Error, OSError, AttributeError, ValueError):
            return False

    def press_choice(self, button, pid):
        if self.control_pid(button) != pid:
            raise RuntimeError('The selected account control changed process.')
        self.limit(button, 1)
        if self.ax.AXUIElementPerformAction(button, self.string('AXPress')):
            raise RuntimeError('Account selection unconfirmed. Check the existing tab before retrying.')

    def can_fill_secret(self, field, pid):
        # Query the exact native control, never its contents. A protected or
        # read-only field must not trigger a credential lookup.
        c = self.c
        writable = c.c_bool()
        if self.control_pid(field) != pid:
            return False
        if not _secure_field(self, field, self.text(field, 'AXRole')):
            return False
        check = self.ax.AXUIElementIsAttributeSettable
        check.restype = c.c_int
        check.argtypes = [c.c_void_p, c.c_void_p, c.POINTER(c.c_bool)]
        self.limit(field)
        return not check(field, self.string('AXValue'), c.byref(writable)) and writable.value

    def fill_secret(self, field, pid, secret):
        # Address the retained field directly. Never redirect to the current
        # keyboard focus, even if the native control rejects this write.
        if not self.can_fill_secret(field, pid):
            return False
        c, p = self.c, self.c.c_void_p
        write = self.ax.AXUIElementSetAttributeValue
        write.restype = c.c_int
        write.argtypes = [p, p, p]
        self.limit(field)
        return write(field, self.string('AXValue'), self.string(secret)) == 0

    def press_button(self, button, pid):
        if self.control_pid(button) != pid:
            raise RuntimeError('The macOS verification control changed process.')
        self.limit(button, 1)
        status = self.ax.AXUIElementPerformAction(button, self.string('AXPress'))
        # -25204 can return after the press was delivered. The caller confirms
        # by watching the prompt close, so do not retry and do not claim success.
        if status and status != -25204:
            raise RuntimeError('macOS verification confirmation failed: ' + str(status))


def _document(session, target, owns_target, *, deadline=None):
    if not owns_target() or not process_alive(session.identity):
        raise ValueError('Use the active task’s local Chrome tab.')

    def timeout():
        if deadline is None:
            return 2
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError('Verification wait expired while checking the Chrome tab.')
        return min(2, remaining)

    wire = session.wire
    pages = [p for p in wire.call('Target.getTargets', timeout=timeout())['targetInfos'] if p['type'] == 'page']
    page = next((p for p in pages if p['targetId'] == target), None)
    if not page or page.get('browserContextId') != session.context:
        raise ValueError('The original Chrome tab is unavailable.')
    url = page['url']
    if urlsplit(url).scheme not in ('http', 'https'):
        raise ValueError('Open the sign-in page first.')

    def window(tab):
        return wire.call('Browser.getWindowForTarget', {'targetId': tab}, timeout=timeout())

    current = window(target)
    bounds = current['bounds']
    for other in pages:
        if other['targetId'] != target and other.get('url') == url:
            match = window(other['targetId'])
            if match['windowId'] == current['windowId'] or match['bounds'] == bounds:
                raise ValueError('Several identical documents could own this prompt.')
    return url, current['windowId'], tuple(bounds[k] for k in ('left', 'top', 'width', 'height'))


def _window(ax, pid, document):
    url, _, frame = document
    matches = [w for w in ax.roots(pid) if ax.text(w, 'AXSubrole') == 'AXStandardWindow'
               and ax.geometry(w) == frame and ax.text(w, 'AXDocument') == url]
    if len(matches) != 1:
        raise ValueError('Cannot identify the selected tab in a unique Chrome window.')
    return matches[0]


def _dialogs(ax, node, depth=0):
    # Chrome also exposes a dialog as a separate app window. Only use the
    # reference reached through the owning window's children.
    role = ax.text(node, 'AXRole')
    if role in ('AXWebArea', 'AXScrollArea') or depth > 6:
        return
    if role in ('AXSheet', 'AXPopover', 'AXList', 'AXMenu') or ax.text(node, 'AXSubrole') == 'AXApplicationDialog':
        yield node
        return
    for child in ax.children(node):
        yield from _dialogs(ax, child, depth + 1)


def _passkey_message(label):
    # macOS quotes the relying party and account, with direction isolates
    # around the domain. Preserve the account's spelling and case.
    text = label.translate(str.maketrans('“”', '""', '\u2066\u2067\u2068\u2069'))
    return re.fullmatch(
        r'(?:Masuk ke|Sign in to) "([^"]+)" (?:dengan kunci sandi Anda untuk|with your passkey for) "([^"]+)"\?',
        ' '.join(text.splitlines()), re.IGNORECASE)


def _manager(label):
    if label in ('apple passwords', 'icloud passwords', 'sandi apple', 'sandi icloud',
                 'kata sandi apple', 'kata sandi icloud'):
        return 'apple_passwords'
    if label in ('google password manager', 'pengelola sandi google'):
        return 'google_password_manager'


def _displayed_source(label):
    # Only use the source portion of an explicitly labelled credential.
    # A second account, masked value or extra line is not a manager name.
    if label and not re.search(r'[@•·●\r\n]', label):
        return _manager(label.casefold()) or label


def _manager_kind(managers):
    # Keep the existing result kinds even for a source named by Chrome.
    if managers == {'apple_passwords'} or managers == {'google_password_manager'}:
        return next(iter(managers))
    return 'saved_account'


_CHOICE_KEY = os.urandom(32)


def _option(target, host, step, index, name, manager, credential_type, site=None):
    # Recreate references from the current prompt without storing account data.
    identity = repr((target, host, step, index, name, manager, credential_type, site)).encode()
    ref = hashlib.blake2s(identity, key=_CHOICE_KEY, digest_size=8).hexdigest()
    # The picker and confirmation have different controls. Masked hints can collide.
    account = repr((target, host, name)).encode()
    account_ref = hashlib.blake2s(account, key=_CHOICE_KEY, digest_size=8).hexdigest()
    local, sep, domain = name.partition('@')
    hint = (local[:1] + '…' + local[-1:] if len(local) > 2 else '…') + sep + domain
    return {'choice': ref, 'account_ref': account_ref, 'hint': hint,
            'password_manager': manager, 'credential_type': credential_type}


def _secure_field(ax, node, role):
    return role == 'AXSecureTextField' or (
        role == 'AXTextField' and ax.text(node, 'AXSubrole') == 'AXSecureTextField')


_TOUCH_ID = re.compile(r'\bTouch ID\b', re.IGNORECASE)


def _inspect(ax, dialog, account, host, password_manager, target, choice):
    # Read native labels only. Never read input values or walk a website.
    headings, sign_in = [], []
    confirmations, proceed = [], []
    verification_parents = set()
    touch_parents = set()
    sources = {}
    password_rows = {}
    credential_types = {}
    choices = {}
    from_rows = set()
    sheet_labels = {}
    named = set()
    protected = False
    is_list = ax.text(dialog, 'AXRole') == 'AXList'

    def visit(node, row=None, depth=0, account_row=False, sheets=()):
        nonlocal protected
        role = ax.text(node, 'AXRole')
        if role == 'AXSheet':
            sheets = (*sheets, node)
        if role in ('AXTextField', 'AXSecureTextField', 'AXWebArea', 'AXTextArea') or depth > 20:
            protected = True
            # macOS can attach a second sheet to the passkey confirmation.
            # Only inspect the field role, never its contents.
            if len(sheets) >= 2 and _secure_field(ax, node, role):
                verification_parents.add(sheets[-2])
            return
        label = (ax.text(node, 'AXTitle') or ax.text(node, 'AXDescription')).strip()
        if role in ('AXHeading', 'AXStaticText') and not label:
            label = ax.text(node, 'AXValue').strip()
        lower = label.casefold()
        if depth == 0 or role == 'AXHeading':
            headings.append(lower)
        if depth == 0 or role == 'AXHeading' or (role == 'AXStaticText' and row is None and not is_list):
            if source := _manager(lower):
                sources.setdefault(None, set()).add(source)
        if role == 'AXStaticText' and not is_list:
            # Chrome can expose the source as two static texts without AXRow.
            # Keep their order within one sheet, not the account or other text.
            if sheets and row is None:
                text = ' '.join(lower.split())
                marker = text in ('passkey from', 'kunci sandi dari')
                short = text in ('passwords', 'kata sandi')
                sheet_labels.setdefault(sheets[-1], []).append('from' if marker else 'apple' if short else None)
            if len(sheets) >= 2 and _TOUCH_ID.search(label):
                touch_parents.add(sheets[-2])
            message = _passkey_message(label)
            if message:
                confirmations.append((*message.groups(), sheets[-1] if sheets else None))
                return
        if is_list and lower.rstrip('.…') in ('manage passwords', 'kelola sandi', 'kelola kata sandi',
                                               'manage passwords and passkeys', 'kelola sandi dan passkeys'):
            headings.append('manage passwords')
            return
        if role == 'AXButton' and lower in ('continue', 'lanjutkan'):
            proceed.append(node)
            return
        if role in ('AXButton', 'AXMenuItem', 'AXRow'):
            row = node
            account_row = is_list and role == 'AXRow'
            if lower in ('sign in', 'log in', 'masuk', 'login'):
                sign_in.append(node)
                return
        if role == 'AXStaticText' and row is None and is_list:
            # Chromium maps list box options to AXStaticText on macOS.
            row = node
        masked = 0
        if is_list:
            label, masked = re.subn(r'(?:^|,?\s+)[•●]{3,}$', '', label)
            lower = label.casefold()
        labeled = bool(masked)
        if is_list and role == 'AXStaticText':
            # Chromium's IDS_PASSWORD_MANAGER_PASSWORD_FOR_ACCOUNT can
            # include a related sign-in domain after the username.
            account_label = re.fullmatch(r'(?:Sandi untuk|Password for)\s+([^\s,]+)(?:,\s+(\S+))?',
                                         label, re.IGNORECASE)
            if account_label:
                label = account_label[1]
                lower = label.casefold()
                labeled = True
                # A child may repeat the account without its parent's related domain.
                password_rows[row] = account_label[2] or password_rows.get(row)
        if row is not None:
            if masked or row in password_rows:
                credential_types[row] = 'password'
            # Chrome can put the account and "Passkey • <source>" on one
            # label, or expose that subtitle separately under the same row.
            # Prefer a complete "Kunci sandi" subtitle over a user named Kunci.
            typed = re.fullmatch(
                r'(?:([^\s,]+),?\s+)??(passkey|kunci sandi|password|kata sandi|sandi)\s*[·•]\s*(.+)',
                label, re.IGNORECASE)
            source = _manager(lower)
            if typed and (typed[1] or node != row) and (source := _displayed_source(typed[3])):
                label = typed[1] or ''
                lower = label.casefold()
                labeled = True
                credential_types[row] = ('passkey' if typed[2].casefold() in ('kunci sandi', 'passkey')
                                         else 'password')
            elif lower in ('passkey from', 'kunci sandi dari'):
                from_rows.add(row)
                credential_types[row] = 'passkey'
            elif row in from_rows and role == 'AXStaticText':
                source = 'apple_passwords' if lower in ('passwords', 'kata sandi') else _displayed_source(label)
            elif not source:
                # Without a credential marker only a known provider label
                # distinguishes a source from other text next to the account.
                option = re.fullmatch(r'([^\s,]+),?\s+(.+)', label)
                if option and (source := _manager(option[2].casefold())):
                    label = option[1]
                    lower = label.casefold()
                    labeled = True
            if source:
                sources.setdefault(row, set()).add(source)
        # Standalone action buttons can also say Cancel, Allow or Use another
        # device. Only treat explicit identifiers as standalone account buttons.
        email = re.fullmatch(r'[^\s@]+@[^\s@]+', label)
        exact = role in ('AXStaticText', 'AXRow', 'AXMenuItem') and label == account
        username = ((labeled or account_row or exact) and label.strip('•●')
                    and lower not in ('allow', 'izinkan', 'batal', 'cancel', 'ok', 'continue', 'lanjutkan')
                    and not any(c.isspace() for c in label))
        if row is not None and (username or email):
            existing = next((c for c in choices if ax.cf.CFEqual(c, row)), None)
            if existing is None:
                choices[row] = label
            elif email or label == account:
                choices[existing] = label
        if role == 'AXStaticText' and row is None and (username or email):
            named.add(label)
        for child in ax.children(node):
            visit(child, row, depth + 1, account_row, sheets)

    visit(dialog)
    title = ' '.join(headings)
    if re.search(r'\b(delete|remove|save|create|hapus|simpan|buat)\b', title):
        return None
    if password_rows and ('manage passwords' in headings
                          or headings[0] in ('isi otomatis', 'autofill', 'autofill suggestions')):
        for row in password_rows:
            if row not in sources and None not in sources:
                sources[row] = {'google_password_manager'}

    requested = password_manager.strip().casefold() if isinstance(password_manager, str) else ''
    requested = _manager(requested) or requested

    def matches_manager(manager):
        return manager and manager.casefold() == requested

    def matched(kind, step, buttons, shared_name=None, site=None):
        options = []
        for index, button in enumerate(buttons):
            name = shared_name or choices[button]
            if account is not None and name != account:
                continue
            labels = sources.get(button, sources.get(None, ()))
            manager = next(iter(labels)) if len(labels) == 1 else None
            method = credential_types.get(button, 'passkey' if kind == 'passkey' else None)
            options.append((button, _option(target, host, step, index, name, manager, method,
                                            site or password_rows.get(button))))
        if password_manager is not None and options:
            options = [(b, o) for b, o in options if matches_manager(o['password_manager'])]
            if not options:
                return kind, 'provider_unavailable', [], None
        if choice is not None:
            options = [(b, o) for b, o in options if o['choice'] == choice]
        # Summarize only the matching rows. A manager can offer both methods.
        methods = {o['credential_type'] for _, o in options}
        if methods == {'passkey'}:
            kind = 'passkey'
        elif len(methods) > 1:
            kind = 'saved_account'
        elif methods == {'password'}:
            managers = {o['password_manager'] for _, o in options}
            kind = _manager_kind(managers)
        return kind, step, options, None

    if confirmations:
        site, user, sheet = confirmations[0]
        site = site.lower()
        sign_in_matches = (len(confirmations) == 1 and any(h in ('masuk', 'sign in') for h in headings)
                           and (host == site or host.endswith('.' + site))
                           and (account is None or account == user))
        for row in from_rows:
            sources.setdefault(None, set()).update(sources.get(row, ()))
        if sign_in_matches and not from_rows and not sources.get(None):
            parts = sheet_labels.get(sheet, ())
            if (parts.count('from') == parts.count('apple') == 1
                    and parts.index('apple') == parts.index('from') + 1):
                sources[None] = {'apple_passwords'}
        if sign_in_matches and (sheet in verification_parents or sheet in touch_parents):
            labels = sources.get(None, ())
            if password_manager is not None and (len(labels) != 1 or not matches_manager(next(iter(labels)))):
                return 'passkey', 'provider_unavailable', [], None
            # The sheet and its controls may survive an account or relying party change.
            method = 'touch_id' if sheet not in verification_parents else None
            return 'device_verification', 'confirm', [], (site, user, frozenset(labels), method)
        valid = sign_in_matches and len(proceed) == 1 and not (protected or choices or named or sign_in)
        return matched('passkey', 'confirm', proceed if valid else [], user, site)
    if re.search(r'\b(passkeys?|kunci sandi)\b', title):
        kind = 'passkey'
        if is_list and re.search(r'\b(passwords?|(?<!kunci )sandi)\b', title):
            kind = 'saved_account'
    elif sources:
        managers = set().union(*sources.values())
        kind = _manager_kind(managers)
    elif any(s in title for s in ('icloud passwords', 'apple passwords', 'sandi icloud', 'sandi apple')):
        kind = 'apple_passwords'
    elif 'google password manager' in title or 'pengelola sandi google' in title:
        kind = 'google_password_manager'
    elif 'manage passwords' in headings:
        kind = 'saved_account'
    else:
        return None
    if not choices and len(named) == 1:
        return matched(kind, 'select', [] if protected else sign_in, next(iter(named)))
    return matched(kind, 'select', [] if protected else choices)


def _match(ax, pid, document, account, password_manager, target, choice):
    window = _window(ax, pid, document)
    matches = []
    for dialog in _dialogs(ax, window):
        result = _inspect(ax, dialog, account, urlsplit(document[0]).hostname or '', password_manager,
                          target, choice)
        if result is not None:
            matches.append((window, dialog, *result))
    if len(matches) > 1:
        raise ValueError('Cannot distinguish the native authentication prompts.')
    return matches[0] if matches else None


_CHROME_NAME = r'(?:Google Chrome|“Google Chrome”|"Google Chrome")\s+'
_REQUESTING_CHROME = _CHROME_NAME + r'(?:meminta|mencoba|ingin|is trying to|wants to|requests)\b'
_PASSWORD_DISPLAY = _CHROME_NAME + (
    r'(?:(?:(?:sedang )?mencoba|ingin) (?:menampilkan|melihat) (?:kata )?sandi'
    r'|(?:is trying to|wants to) (?:show|display|reveal|view) '
    r'(?:(?:your|the|a) )?(?:saved )?passwords?)\b')
_PASSWORD_AUTOFILL = _CHROME_NAME + (
    r'(?:(?:(?:sedang )?mencoba|ingin) mengisi (?:otomatis )?(?:kata )?sandi'
    r'|(?:is trying to|wants to) (?:autofill|fill) passwords?)\b')
_CONFIRM_LABELS = ('continue', 'lanjutkan', 'ok', 'allow', 'izinkan', 'unlock', 'buka kunci')


def _chrome_dialog(ax, *, observe_only=False):
    # A SecurityAgent request can name Chrome without identifying the source tab.
    import psutil
    try:
        agents = [p for p in psutil.process_iter(['name']) if p.info['name'] == 'SecurityAgent']
    except (psutil.Error, OSError):
        return None
    unreadable = False
    matches = []
    for process in agents:
        try:
            if not process.exe().startswith('/System/Library/'):
                continue
            for window in ax.roots(process.pid):
                chrome = secure = touch_id = False
                request = None
                for node in ax.nodes(window):
                    role = ax.text(node, 'AXRole')
                    if role == 'AXStaticText':
                        label = ax.text(node, 'AXTitle') or ax.text(node, 'AXValue')
                        # Match the requesting app, not an item named in another app's request.
                        label = ' '.join(label.split())
                        touch_id = touch_id or bool(_TOUCH_ID.search(label))
                        if request == 'password_display':
                            continue
                        if re.match(_PASSWORD_DISPLAY, label):
                            request = 'password_display'
                        elif re.match(_PASSWORD_AUTOFILL, label):
                            request = 'password_autofill'
                        elif re.match(_REQUESTING_CHROME, label):
                            chrome = True
                    elif not secure and _secure_field(ax, node, role):
                        secure = True
                # Inspection and actions must count the same windows before choosing one.
                if (chrome or request) and (secure or touch_id):
                    matches.append({'window': window, 'pid': process.pid, 'request': request,
                                    'touch_only': not secure})
        except (psutil.Error, OSError, ConsentError):
            unreadable = True
    if len(matches) > 1:
        # An ambiguous observation must not erase an action already taken.
        if observe_only:
            return None
        raise RuntimeError('Cannot distinguish the macOS verification prompts for Chrome.')
    if unreadable:
        return None
    return matches[0] if matches else False


def _chrome_prompt_info(dialog):
    info = {'kind': 'device_verification', 'scope': 'chrome'}
    if dialog.get('touch_only'):
        info['method'] = 'touch_id'
    if dialog['request']:
        info['request'] = dialog['request']
    return info


def _chrome_verification(ax):
    dialog = _chrome_dialog(ax, observe_only=True)
    return _chrome_prompt_info(dialog) if dialog else dialog


def _verification_target(ax, dialog):
    # Give each sheet its own list of controls. The field keeps that list even
    # when the button appears later in the tree. Never borrow a control from
    # the passkey confirmation behind it or a different sheet.
    fields = []
    window_buttons = []

    def visit(node, buttons, depth=0):
        role = ax.text(node, 'AXRole')
        # Match the native inspection depth. Never silently ignore another
        # secure field or button just because it is inside a deeper group.
        if depth > 20:
            raise ConsentError('consent_ax_tree_depth')
        if role in ('AXWebArea', 'AXScrollArea'):
            return
        if role == 'AXSheet':
            buttons = []
        if _secure_field(ax, node, role):
            fields.append((node, buttons))
            return
        if role == 'AXButton':
            label = ax.text(node, 'AXTitle') or ax.text(node, 'AXDescription')
            title = ' '.join(label.split()).casefold()
            if (title in _CONFIRM_LABELS or (buttons is not window_buttons and title == 'buka')
                    or (ax.text(node, 'AXSubrole') == 'AXDefaultButton'
                        and title not in ('cancel', 'batal', 'batalkan', 'close', 'tutup'))):
                buttons.append(node)
            return
        for child in ax.children(node):
            visit(child, buttons, depth + 1)

    visit(dialog, window_buttons)
    if len(fields) != 1:
        return None, None
    field, buttons = fields[0]
    return (field, buttons[0]) if len(buttons) == 1 else (None, None)


def _keychain_secret(service):
    import subprocess
    try:
        done = subprocess.run(['/usr/bin/security', 'find-generic-password', '-w', '-s', service],
                              capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError('Cannot read the Mac password from the Keychain.') from error
    value = done.stdout[:-1] if done.stdout.endswith('\n') else done.stdout
    if done.returncode or not value:
        raise RuntimeError('No Mac password is stored in the Keychain for this task.')
    return value


def _verification_reader(secret, keychain):
    # Validate the source here, but read it only when a password field is about
    # to be filled. A passkey chooser that never asks for the Mac password must
    # not touch the Keychain.
    if secret is not None and keychain is not None:
        raise ValueError('Pass a Mac password or a Keychain item, not both.')
    if keychain is not None:
        if not isinstance(keychain, str) or not keychain.strip():
            raise ValueError('Pass the Keychain item name that stores the Mac password.')
        item = keychain.strip()
        return lambda: _keychain_secret(item)
    if secret is None:
        return None
    if not isinstance(secret, str) or not secret:
        raise ValueError('The supplied Mac password is empty.')
    return lambda: secret


# A prompt can open a moment after the action that triggered it.
_VERIFICATION_WAIT = 5.0


def auth_prompt(session, target, owns_target, account, password_manager=None, choice=None, *,
                focus=False, wait_for_prompt=False, wait_for_verification=False, verification_secret=None,
                verification_keychain=None):
    read_secret = _verification_reader(verification_secret, verification_keychain)
    if wait_for_prompt is not False:
        if (wait_for_prompt is not True or wait_for_verification is not False or read_secret is not None
                or account is not None or choice is not None or focus):
            raise ValueError('wait_for_prompt is for inspection only. Omit actions, credentials and other waits.')
        return _auth_prompt_once(session, target, owns_target, None, password_manager, None,
                                 focus=False, wait_for_prompt=True, deadline=time.monotonic() + _VERIFICATION_WAIT)
    if read_secret is not None:
        if wait_for_verification is not False or account is not None or choice is not None or focus:
            raise ValueError('Complete a verification prompt with a Mac password in a single call. '
                             'Omit account, choice, focus and wait_for_verification.')
        return _auth_prompt_once(session, target, owns_target, None, password_manager, None,
                                 focus=False, read_secret=read_secret)
    if wait_for_verification is not True or account is not None or choice is not None or focus:
        return _auth_prompt_once(session, target, owns_target, account, password_manager, choice, focus=focus)

    # A Chrome-wide signal can belong to another window. Only poll the requested scope.
    scope = 'chrome' if target is None else 'tab'
    started = time.monotonic()
    deadline = started + 10
    interval = 0.5
    previous = None
    while True:
        try:
            result = _auth_prompt_once(session, target, owns_target, None, password_manager, None,
                                       focus=False, deadline=deadline)
        except ConsentError as error:
            if not str(error).startswith('consent_deadline: phase=accessibility') or time.monotonic() < deadline:
                raise
            # The final read was incomplete. Never infer dismissal from a timeout.
            result = None
            break
        finished = time.monotonic()
        remaining = deadline - finished
        if remaining <= 0:
            result = None
            break
        if result.get('kind') != 'device_verification' or result.get('scope') != scope:
            break
        # Let the caller reassess a different request or a fallback from Touch ID.
        current = result.get('request'), result.get('method')
        if previous is not None and current != previous:
            break
        previous = current
        # Leave time for a complete inspection, including after a delayed wake-up.
        duration = finished - started
        if remaining <= interval + duration:
            break
        time.sleep(interval)
        started = time.monotonic()
        if deadline - started <= duration:
            break
    # The task can lose its tab during the final sleep, without another read.
    if not owns_target():
        raise RuntimeError('Chrome session ended during prompt inspection.')
    if result is None:
        raise RuntimeError('Verification wait expired. Recheck the original page without repeating any action.')
    return result


def _auth_prompt_once(session, target, owns_target, account, password_manager, choice, *, focus, deadline=None,
                       read_secret=None, wait_for_prompt=False):
    inspect = account is None and choice is None
    system_only = target is None and inspect and not focus and password_manager is None
    if not system_only and (not isinstance(target, str) or not target):
        raise ValueError('Pass the targetId from current_tab() in target.')
    if account is not None and (not isinstance(account, str) or not account.strip()):
        raise ValueError('Omit account to inspect or supply an exact username or email.')
    ax = NativeAX()
    arrival_deadline = deadline if wait_for_prompt else None
    if read_secret is not None:
        arrival_deadline = time.monotonic() + _VERIFICATION_WAIT

    def start_scan(seconds):
        # CDP, the tab sheet and the separate system dialog share one wait budget.
        now = time.monotonic()
        ax.deadline = now + seconds
        if deadline is not None:
            ax.deadline = min(ax.deadline, deadline)
        return now < ax.deadline

    def chrome_verification():
        return _chrome_verification(ax) if start_scan(2) else None

    def wait_for_rescan():
        if time.monotonic() + 0.25 >= arrival_deadline:
            return False
        time.sleep(0.25)
        if not owns_target() or not process_alive(session.identity):
            raise RuntimeError('Chrome session ended during prompt inspection.')
        if time.monotonic() >= arrival_deadline:
            return False
        ax.clear()
        ax.deadline = arrival_deadline
        return True

    def system_result(dialog):
        if dialog is None:
            raise RuntimeError('Could not inspect macOS verification for Chrome.')
        if not dialog:
            return {'success': True, 'scope': 'chrome', 'state': 'no_prompt'}
        info = _chrome_prompt_info(dialog)
        if read_secret is None:
            return {'success': True, 'state': 'visible', **info}
        if dialog['request'] == 'password_display' or dialog.get('touch_only'):
            return {'success': True, 'state': 'user_action_required', **info}

        def still():
            return chrome_verification() is not False

        def refresh():
            current = _chrome_dialog(ax)
            if current and current['request'] == dialog['request'] and current['pid'] == dialog['pid']:
                return current['window']
            return None

        state = confirm(dialog['pid'], dialog['window'], refresh, still)
        if not owns_target(after_press=state in ('verification_submitted', 'verification_pending')):
            raise RuntimeError('Chrome session ended during prompt inspection.')
        return {'success': True, 'state': state, **info}

    def confirm(pid, dialog, refresh, still, *, passkey=False):
        field, button = _verification_target(ax, dialog)
        if read_secret is None or field is None or button is None:
            return 'user_action_required'
        if not owns_target():
            raise RuntimeError('Chrome session ended during prompt inspection.')
        # Only the secure field may be delegated. Pin its owner independently
        # and keep the sheet and its confirmation in the original process.
        field_pid = ax.control_pid(field)

        def owners_match(current, entry, action):
            return (field_pid is not None and ax.control_pid(current) == pid and ax.control_pid(action) == pid
                    and ax.control_pid(entry) == field_pid
                    and (field_pid == pid or (passkey and ax.apple_auth_helper(field_pid))))

        if not owners_match(dialog, field, button) or not ax.can_fill_secret(field, field_pid):
            return 'user_action_required'

        def verified_controls():
            # Both credential lookup and native input can block or replace the
            # sheet. Recheck the original controls before each side effect.
            changed = 'The macOS verification prompt changed. No confirmation sent.'
            if not owns_target() or not process_alive(session.identity) or not start_scan(2):
                raise RuntimeError(changed)
            current = refresh()
            if current is None or not ax.cf.CFEqual(current, dialog):
                raise RuntimeError(changed)
            fresh_field, fresh_button = _verification_target(ax, current)
            if (fresh_field is None or fresh_button is None or not ax.cf.CFEqual(fresh_field, field)
                    or not ax.cf.CFEqual(fresh_button, button)
                    or not owners_match(current, fresh_field, fresh_button) or not owns_target()):
                raise RuntimeError(changed)
            return fresh_field, fresh_button

        value = read_secret()
        fresh_field, _ = verified_controls()
        if not ax.fill_secret(fresh_field, field_pid, value):
            return 'user_action_required'
        _, fresh_button = verified_controls()
        ax.press_button(fresh_button, pid)
        for _ in range(12):
            if deadline is not None and time.monotonic() >= deadline:
                break
            if not still():
                return 'verification_submitted'
            time.sleep(0.25)
        return 'verification_pending'

    def tab_result(**fields):
        # Sample after a selection too. A device prompt can appear during AXPress.
        # Never replace this tab's result with a signal shared by all windows.
        visible = owns_target() and chrome_verification()
        owned = owns_target()
        # A completed selection can itself close the tab. Discard stale reads.
        if not owned and fields['state'] != 'choice_pressed':
            raise RuntimeError('Chrome session ended during prompt inspection.')
        if owned and visible:
            fields['chrome_prompt'] = visible
        return {'success': True, **fields}

    try:
        if system_only:
            # The caller still needs a live local session. Do not query or focus Chrome.
            if not owns_target() or not process_alive(session.identity):
                raise ValueError('Use the active task’s local Chrome session.')
            if not ax.trusted():
                raise RuntimeError('Chrome prompt inspection needs macOS Accessibility access.')
            if arrival_deadline is not None:
                ax.deadline = arrival_deadline
                dialog = _chrome_dialog(ax)
                while dialog is False and wait_for_rescan():
                    dialog = _chrome_dialog(ax)
                if not owns_target():
                    raise RuntimeError('Chrome session ended during prompt inspection.')
                return system_result(dialog)
            visible = chrome_verification()
            if not owns_target():
                raise RuntimeError('Chrome session ended during prompt inspection.')
            if visible is None:
                raise RuntimeError('Could not inspect macOS verification for Chrome.')
            if visible:
                return {'success': True, 'state': 'visible', **visible}
            return {'success': True, 'scope': 'chrome', 'state': 'no_prompt'}
        document = _document(session, target, owns_target, deadline=deadline)
        pid = session.identity['pid']
        if not start_scan(5):
            raise RuntimeError('Verification wait expired while checking the Chrome tab.')
        if not ax.trusted():
            raise RuntimeError('Chrome prompt inspection needs macOS Accessibility access.')
        if inspect and focus is True:
            # Native autofill needs the actual tab in front. Keep ordinary
            # Browser Harness activation requests in the background.
            if not owns_target():
                raise ValueError('Use the active task’s local Chrome tab.')
            session.wire.call('Target.activateTarget', {'targetId': target}, timeout=2)
        match = _match(ax, pid, document, account, password_manager, target, choice)
        if match is None and arrival_deadline is not None:
            # No sheet was present for this action. Observe late arrivals on
            # the same document without carrying the secret into a new prompt.
            read_secret = None
            while match is None:
                if wait_for_prompt:
                    result = tab_result(state='no_prompt')
                    if 'chrome_prompt' in result:
                        return result
                if not wait_for_rescan():
                    if wait_for_prompt:
                        return result
                    break
                if _document(session, target, owns_target, deadline=arrival_deadline) != document:
                    raise RuntimeError('The original Chrome document changed during prompt inspection.')
                match = _match(ax, pid, document, None, password_manager, target, None)
        if match is None:
            # A tab request never authorizes an action on a Chrome-wide dialog.
            return tab_result(state='no_prompt')
        window, dialog, kind, step, options, verification = match
        if kind == 'device_verification':
            state = 'user_action_required'
            if verification[-1] == 'touch_id':
                return tab_result(kind=kind, state=state, scope='tab', method='touch_id')
            if read_secret is not None:
                def still():
                    # The tab keeps its own verdict: only its own sheet decides.
                    if not start_scan(2) or not owns_target():
                        return True
                    try:
                        fresh = _match(ax, pid, document, None, None, target, None)
                    except (ValueError, ConsentError):
                        return True
                    return fresh is not None and fresh[2] == 'device_verification'

                def refresh():
                    if _document(session, target, owns_target) != document:
                        return None
                    fresh = _match(ax, pid, document, None, password_manager, target, None)
                    if fresh and fresh[2] == kind and fresh[5] == verification and ax.cf.CFEqual(fresh[0], window):
                        return fresh[1]
                    return None

                state = confirm(pid, dialog, refresh, still, passkey=True)
            return tab_result(kind=kind, state=state, scope='tab')
        if step == 'provider_unavailable':
            return tab_result(kind=kind, state=step)
        if not options or (not inspect and len(options) != 1):
            return tab_result(kind=kind, state='user_action_required')
        if inspect:
            return tab_result(kind=kind, state='account_required', step=step,
                              choices=[o for _, o in options])
        button, option = options[0]
        fresh = _match(ax, pid, document, account, password_manager, target, choice)
        changed = 'Chrome authentication prompt changed. No account selected.'
        if not fresh or fresh[2:4] != (kind, step) or len(fresh[4]) != 1:
            raise RuntimeError(changed)
        fresh_button, fresh_option = fresh[4][0]
        if (not ax.cf.CFEqual(window, fresh[0]) or not ax.cf.CFEqual(dialog, fresh[1])
                or not ax.cf.CFEqual(button, fresh_button) or option != fresh_option
                or _document(session, target, owns_target) != document or not owns_target()):
            raise RuntimeError(changed)
        ax.press_choice(button, pid)
        return tab_result(kind=kind, state='choice_pressed', step=step,
                          account_ref=option['account_ref'], credential_type=option['credential_type'])
    except (TimeoutError, ConsentError) as error:
        if isinstance(error, ConsentError) and str(error) != 'consent_ax_read:-25204':
            raise
        visible = owns_target() and ax.trusted() and chrome_verification()
        if visible and owns_target():
            return {'success': True, 'state': 'user_action_required', **visible}
        if str(error):
            raise
        raise RuntimeError('Chrome did not respond while checking the sign-in prompt.') from error
    finally:
        ax.clear()
