---
name: chrome-profiles
description: Select an original Chrome device or profile for browsing, or keep and resume a task window.
---

Use native `browser_exec` in the selected Chrome. Navigate the initial task tab with `goto_url`. Reuse a task tab by its `targetId` when returning to its editor or result. Open another tab or window when the task needs it. Use the native helpers for forms, uploads, downloads and authentication. Check the signed-in account before writing and the result before retrying. Use `browser_vault` for authentication forms.

When an overlay is visible inside a page, read its controls and resolve it before continuing behind it. If Chrome shows a dialog during navigation or reload, keep the editor session. Use `page_info()` in a separate call. For `beforeunload`, cancel with `cdp("Page.handleJavaScriptDialog", accept=False)` to preserve an unfinished draft. Accept leaving only when the intended changes are saved or should be discarded. If several tabs are involved, `drain_events()` identifies the source of a pending `Page.javascriptDialogOpening` by URL and CDP session. Pass that event's `session_id` to the dialog command when it belongs to a different attachment. A “No dialog is showing” response on another tab says nothing about the editor.

Use chrome_profiles to list or select a Chrome profile when requested. Use the same session alias for selection and browsing. Each task opens its own window even when tasks share a profile. list_devices shows the selected device. set_device switches it when requested and all active plugin windows have finished.

When the user requests an open window or the task needs it to stay available, use `keep_window` and confirm it returned `state: kept`. In the same conversation, `list_windows` gives the session ID for resuming with `browser_exec` or closing with `close_window`. The task's tabs and any child windows belong to it throughout. Ordinary task windows close at the end of the turn.
