"""V28: read-only evidence after provider_unavailable on a real task tab.

Use from the installed Hermes test dispatcher. Never return AX text, a control,
or a choice. A source label alone cannot authorize a confirmation.
"""

import time


def source_layout(native, task, target, owned):
    relay = task.engine.relay
    pid = relay.identity['pid']
    ax = native.NativeAX()

    def current():
        if task.engine.target != target or not owned():
            raise ValueError('target_changed')
        doc = native._document(relay, target, owned, deadline=ax.deadline)
        root = native._window(ax, pid, doc)
        if ax.control_pid(root) != pid:
            raise ValueError('owner_changed')
        sheets = []
        for node in native._dialogs(ax, root):
            if ax.text(node, 'AXRole') == 'AXSheet' and not any(ax.cf.CFEqual(node, x) for x in sheets):
                sheets.append(node)
        if len(sheets) != 1:
            raise ValueError('sheet_not_unique')
        return doc, root, sheets[0]

    markers, sources = [], []
    counts = dict(combined=0, named_apple=0, other_manager=0, confirmation=0, proceed=0)

    def visit(node, row=None, depth=0):
        role = ax.text(node, 'AXRole')
        if depth > 20:
            raise ValueError('incomplete_tree')
        if depth and role in ('AXSheet', 'AXWindow', 'AXApplication', 'AXWebArea', 'AXList',
                              'AXTextField', 'AXSecureTextField', 'AXTextArea', 'AXComboBox'):
            return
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
                elif manager := native._manager(value):
                    counts['named_apple' if manager == 'apple_passwords' else 'other_manager'] += 1
                elif role == 'AXButton' and value in ('continue', 'lanjutkan'):
                    counts['proceed'] += 1
        for child in ax.children(node):
            visit(child, row, depth + 1)

    try:
        with task.native_focus(observe_target=target):
            ax.deadline = time.monotonic() + 2
            doc, root, sheet = current()
            visit(sheet)
            fresh, window, dialog = current()
            if doc != fresh or not ax.cf.CFEqual(root, window) or not ax.cf.CFEqual(sheet, dialog):
                raise ValueError('sheet_changed')
            return dict(counts, markers=len(markers), short_sources=len(sources),
                        paired_row=any(ax.cf.CFEqual(a, b) for a in markers if a for b in sources if b))
    finally:
        ax.clear()
