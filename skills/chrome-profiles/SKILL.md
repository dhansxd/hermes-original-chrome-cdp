---
name: chrome-profiles
description: Select an original Chrome device or profile for browsing, or keep and resume a task window.
---

Use native `browser_exec` in the selected Chrome. Navigate the initial task tab with `goto_url`. Reuse a task tab by its `targetId` when returning to its editor or result. Open another tab or window when the task needs it. Use the native helpers for forms, uploads, downloads and authentication. Check the signed-in account before writing and the result before retrying. Use `browser_vault` for authentication forms.

If a control or media preview stalls in a background tab, check `document.visibilityState` on its owned target. When it is `hidden`, native `browser_exec` can temporarily focus that page with `cdp("Emulation.setFocusEmulationEnabled", enabled=True)`. Check the actual control or preview. Turn this off on the same target with `enabled=False` in `finally` before switching away.

When an overlay is visible inside a page, read its controls and resolve it before continuing behind it. If navigation or reload times out, use `page_info()` in a separate call on the same session before retrying. It can report a pending Chrome dialog even when the page stops responding. For `beforeunload`, cancel with `cdp("Page.handleJavaScriptDialog", accept=False)` to preserve an unfinished draft. Accept leaving only when the intended changes are saved or should be discarded. If several tabs are involved, `drain_events()` identifies the source of a pending `Page.javascriptDialogOpening` by URL and CDP session. Pass that event's `session_id` to the dialog command when it belongs to a different attachment. A “No dialog is showing” response on another tab says nothing about the editor.

Use chrome_profiles to list or select a Chrome profile when requested. Use the same session alias for selection and browsing. Each task opens its own window even when tasks share a profile. list_devices shows the selected device. set_device switches it when requested and all active plugin windows have finished. Pass the device ID from list_devices in chrome_device.

Ordinary task windows close automatically when the turn ends. When the user requests an open window or the task needs one to stay available, use `keep_window` and confirm it returned `state: kept`. To continue there in the same conversation, pass the same explicit session name or the kept session ID to `browser_exec`. Use `list_windows` to find the ID when the name is unknown or matches several kept windows. Use `close_window` with the ID to release the window, including its owned tabs and child windows. Closing expires that ID. For a fresh window, use a session name.
