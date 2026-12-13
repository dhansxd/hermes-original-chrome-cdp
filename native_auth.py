"""On-demand Chrome authentication UI and read-only macOS verification status."""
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

    def press_choice(self, button, pid):
        actual = self.c.c_int()
        self.limit(button)
        if self.ax.AXUIElementGetPid(button, self.c.byref(actual)) or actual.value != pid:
            raise RuntimeError('The selected account control changed process.')
        self.limit(button, 1)
        if self.ax.AXUIElementPerformAction(button, self.string('AXPress')):
            raise RuntimeError('Account selection unconfirmed. Check the existing tab before retrying.')


def _document(session, target, owns_target):
    if not owns_target() or not process_alive(session.identity):
        raise ValueError('Use the active task’s local Chrome tab.')
    wire = session.wire
    pages = [p for p in wire.call('Target.getTargets', timeout=2)['targetInfos'] if p['type'] == 'page']
    page = next((p for p in pages if p['targetId'] == target), None)
    if not page or page.get('browserContextId') != session.context:
        raise ValueError('The original Chrome tab is unavailable.')
    url = page['url']
    if urlsplit(url).scheme not in ('http', 'https'):
        raise ValueError('Open the sign-in page first.')

    def window(tab):
        return wire.call('Browser.getWindowForTarget', {'targetId': tab}, timeout=2)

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
    if label in ('apple passwords', 'icloud passwords', 'sandi apple', 'sandi icloud', 'kata sandi icloud'):
        return 'apple_passwords'
    if label in ('google password manager', 'pengelola sandi google'):
        return 'google_password_manager'


_CHOICE_KEY = os.urandom(32)


def _option(target, host, step, index, name, manager, credential_type):
    # Recreate references from the current prompt without storing account data.
    identity = repr((target, host, step, index, name, manager, credential_type)).encode()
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


def _inspect(ax, dialog, account, host, password_manager, target, choice):
    # Read native labels only. Never read input values or walk a website.
    headings, sign_in = [], []
    confirmations, proceed = [], []
    verification_parents = set()
    sources = {}
    password_rows = set()
    credential_types = {}
    choices = {}
    from_rows = set()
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
            account_label = re.fullmatch(r'(?:Sandi untuk|Password for)\s+([^\s,]+)(?:,\s+\S+)?',
                                         label, re.IGNORECASE)
            if account_label:
                label = account_label[1]
                lower = label.casefold()
                labeled = True
                password_rows.add(row)
        if row is not None:
            if masked or row in password_rows:
                credential_types[row] = 'password'
            # Chrome can expose both lines of a suggestion as one AX label.
            option = re.fullmatch(
                r'([^\s,]+),?\s+((?:kunci sandi|passkey)\s*[·•]\s*)?'
                r'(Apple Passwords|Google Password Manager|Pengelola Sandi Google)', label, re.IGNORECASE)
            if option:
                labeled = True
                label = option[1]
                lower = label.casefold()
                if option[2]:
                    credential_types[row] = 'passkey'
            # A list can mix providers, even for identical usernames. The
            # browser's Manage passwords footer does not identify a row.
            source = _manager(option[3].casefold() if option else lower)
            if lower in ('passkey from', 'kunci sandi dari'):
                from_rows.add(row)
                credential_types[row] = 'passkey'
            if row in from_rows and lower in ('passwords', 'kata sandi'):
                source = 'apple_passwords'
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

    def matched(kind, step, buttons, shared_name=None):
        options = []
        for index, button in enumerate(buttons):
            name = shared_name or choices[button]
            if account is not None and name != account:
                continue
            labels = sources.get(button, sources.get(None, ()))
            manager = next(iter(labels)) if len(labels) == 1 else None
            method = credential_types.get(button, 'passkey' if kind == 'passkey' else None)
            options.append((button, _option(target, host, step, index, name, manager, method)))
        if password_manager is not None and options:
            options = [(b, o) for b, o in options if o['password_manager'] == password_manager]
            if not options:
                return kind, 'provider_unavailable', []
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
            kind = next(iter(managers)) if len(managers) == 1 and None not in managers else 'saved_account'
        return kind, step, options

    if confirmations:
        site, user, sheet = confirmations[0]
        site = site.lower()
        sign_in_matches = (len(confirmations) == 1 and any(h in ('masuk', 'sign in') for h in headings)
                           and (host == site or host.endswith('.' + site))
                           and (account is None or account == user))
        if sign_in_matches and sheet in verification_parents:
            return 'device_verification', 'confirm', []
        valid = sign_in_matches and len(proceed) == 1 and not (protected or choices or named or sign_in)
        for row in from_rows:
            sources.setdefault(None, set()).update(sources.get(row, ()))
        return matched('passkey', 'confirm', proceed if valid else [], user)
    if re.search(r'\b(passkeys?|kunci sandi)\b', title):
        kind = 'passkey'
        if is_list and re.search(r'\b(passwords?|(?<!kunci )sandi)\b', title):
            kind = 'saved_account'
    elif sources:
        managers = set().union(*sources.values())
        kind = next(iter(managers)) if len(managers) == 1 else 'saved_account'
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


def _chrome_verification(ax):
    # A SecurityAgent request can name Chrome without identifying the source tab.
    import psutil
    ax.deadline = time.monotonic() + 2
    try:
        agents = [p for p in psutil.process_iter(['name']) if p.info['name'] == 'SecurityAgent']
    except (psutil.Error, OSError):
        return None
    unreadable = False
    for process in agents:
        try:
            if not process.exe().startswith('/System/Library/'):
                continue
            for window in ax.roots(process.pid):
                chrome = secure = False
                for node in ax.nodes(window):
                    role = ax.text(node, 'AXRole')
                    if role == 'AXStaticText' and not chrome:
                        label = ax.text(node, 'AXTitle') or ax.text(node, 'AXValue')
                        # Match the requesting app, not an item named in another app's request.
                        chrome = bool(re.match(
                            r'(?:Google Chrome|“Google Chrome”|"Google Chrome")\s+'
                            r'(?:meminta|mencoba|ingin|is trying to|wants to|requests)\b',
                            ' '.join(label.split())))
                    elif not secure:
                        secure = _secure_field(ax, node, role)
                    if chrome and secure:
                        return True
        except (psutil.Error, OSError, ConsentError):
            unreadable = True
    return None if unreadable else False


def auth_prompt(session, target, owns_target, account, password_manager=None, choice=None, *, focus=False):
    inspect = account is None and choice is None
    system_only = target is None and inspect and not focus and password_manager is None
    if not system_only and (not isinstance(target, str) or not target):
        raise ValueError('Pass the targetId from current_tab() in target.')
    if account is not None and (not isinstance(account, str) or not account.strip()):
        raise ValueError('Omit account to inspect or supply an exact username or email.')
    ax = NativeAX()

    def tab_result(**fields):
        # Sample after a selection too. A device prompt can appear during AXPress.
        # Never replace this tab's result with a signal shared by all windows.
        if owns_target() and _chrome_verification(ax) and owns_target():
            fields['chrome_prompt'] = {'kind': 'device_verification', 'scope': 'chrome'}
        return {'success': True, **fields}

    try:
        if system_only:
            # The caller still needs a live local session. Do not query or focus Chrome.
            if not owns_target() or not process_alive(session.identity):
                raise ValueError('Use the active task’s local Chrome session.')
            if not ax.trusted():
                raise RuntimeError('Chrome prompt inspection needs macOS Accessibility access.')
            visible = _chrome_verification(ax)
            if not owns_target():
                raise RuntimeError('Chrome session ended during prompt inspection.')
            if visible is None:
                raise RuntimeError('Could not inspect macOS verification for Chrome.')
            if visible:
                return {'success': True, 'scope': 'chrome', 'state': 'visible', 'kind': 'device_verification'}
            return {'success': True, 'scope': 'chrome', 'state': 'no_prompt'}
        document = _document(session, target, owns_target)
        pid = session.identity['pid']
        ax.deadline = time.monotonic() + 5
        if not ax.trusted():
            raise RuntimeError('Chrome prompt inspection needs macOS Accessibility access.')
        if inspect and focus is True:
            # Native autofill needs the actual tab in front. Keep ordinary
            # Browser Harness activation requests in the background.
            if not owns_target():
                raise ValueError('Use the active task’s local Chrome tab.')
            session.wire.call('Target.activateTarget', {'targetId': target}, timeout=2)
        match = _match(ax, pid, document, account, password_manager, target, choice)
        if match is None:
            return tab_result(state='no_prompt')
        window, dialog, kind, step, options = match
        if kind == 'device_verification':
            result = tab_result(kind=kind, state='user_action_required', scope='tab')
            if not owns_target():
                raise RuntimeError('Chrome session ended during prompt inspection.')
            return result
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
        if owns_target() and ax.trusted() and _chrome_verification(ax) and owns_target():
            return {'success': True, 'state': 'user_action_required',
                    'kind': 'device_verification', 'scope': 'chrome'}
        if str(error):
            raise
        raise RuntimeError('Chrome did not respond while checking the sign-in prompt.') from error
    finally:
        ax.clear()
