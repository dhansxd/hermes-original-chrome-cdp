"""V28: read-only evidence after provider_unavailable on a real task tab.

Use from the installed Hermes test dispatcher. Never return AX text, a control,
or a choice. A source label alone cannot authorize a confirmation.
"""

import time


def source_layout(native, task, target, owned, manager):
    relay = task.engine.relay
    pid = relay.identity['pid']
    ax = native.NativeAX()

    def current():
        if task.engine.target != target or not owned():
            raise ValueError('target_changed')
        doc = native._document(relay, target, owned, deadline=ax.deadline)
        # A sheet visible in the window need not be the dialog that produced
        # the failure. Bind both observations with the unchanged native filter.
        match = native._match(ax, pid, doc, None, manager, target, None)
        if not match or match[2:4] != ('passkey', 'provider_unavailable'):
            raise ValueError('prompt_changed')
        root, dialog = match[:2]
        if ax.control_pid(root) != pid:
            raise ValueError('owner_changed')
        return doc, root, dialog

    markers, sources = [], []
    counts = dict(combined=0, named_apple=0, other_manager=0, confirmation=0, proceed=0,
                  sheets=0, lists=0, rows=0, static=0)

    def visit(node, row=None, depth=0):
        role = ax.text(node, 'AXRole')
        if depth > 20:
            raise ValueError('incomplete_tree')
        if role in ('AXWindow', 'AXApplication', 'AXWebArea', 'AXTextField',
                    'AXSecureTextField', 'AXTextArea', 'AXComboBox'):
            return
        if role == 'AXSheet':
            counts['sheets'] += 1
        if role == 'AXList':
            counts['lists'] += 1
            if not depth:
                return
        if role == 'AXRow':
            counts['rows'] += 1
        if role == 'AXStaticText':
            counts['static'] += 1
        if role in ('AXButton', 'AXMenuItem', 'AXRow'):
            row = node
        if role in ('AXStaticText', 'AXHeading', 'AXImage', 'AXGroup', 'AXButton', 'AXRow', 'AXMenuItem'):
            attrs = ['AXTitle', 'AXDescription']
            if role == 'AXStaticText':
                attrs += ['AXValue', 'AXLabel']
            labels = {ax.text(node, attr).strip() for attr in attrs} - {''}
            for label in labels:
                value = ' '.join(label.casefold().split())
                if native._passkey_message(label):
                    counts['confirmation'] += 1
                elif value in ('passkey from', 'kunci sandi dari'):
                    markers.append(row)
                elif value in ('passwords', 'kata sandi'):
                    sources.append(row)
                elif 'passkey from' in value or 'kunci sandi dari' in value:
                    counts['combined'] += 1
                elif source := native._manager(value):
                    counts['named_apple' if source == 'apple_passwords' else 'other_manager'] += 1
                elif role == 'AXButton' and value in ('continue', 'lanjutkan'):
                    counts['proceed'] += 1
        for child in ax.children(node):
            visit(child, row, depth + 1)

    try:
        with task.native_focus(observe_target=target):
            ax.deadline = time.monotonic() + 5
            doc, root, sheet = current()
            visit(sheet)
            fresh, window, dialog = current()
            if doc != fresh or not ax.cf.CFEqual(root, window) or not ax.cf.CFEqual(sheet, dialog):
                raise ValueError('sheet_changed')
            return dict(counts, markers=len(markers), short_sources=len(sources),
                        paired_row=any(ax.cf.CFEqual(a, b) for a in markers if a for b in sources if b))
    finally:
        ax.clear()
