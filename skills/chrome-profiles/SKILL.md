---
name: chrome-profiles
description: Browse with original Chrome, click a named page control, select a profile, or keep and resume a task window.
---

Use Hermes's native `browser_exec` to browse in the selected Chrome. On local Original Chrome, when the button or link name is known, call `print(cdp("OriginalChrome.click", target="Domains"))` with its actual UI label. The provider checks the shared site catalog first and resolves a missing or stale entry against the current page. It can learn from an observed native click as well. Reuse works across tasks and Chrome profiles on the same web origin.

For a control on a named card or section, pass the button label as `target` and the visible card title separately as `within`, for example `cdp("OriginalChrome.click", target="Edit", within="Notifications")`.

Read the click result before acting again. With `dispatched: true`, Chrome has received the click. Continue from the resulting page or wait for the requested outcome. With `dispatched: false`, no click was sent. If the page is still loading, wait for the control to appear. If the name is ambiguous, supply its visible card or section title. To find an unknown or covered control, inspect the relevant DOM in the same window, then use a screenshot if needed. Use native helpers for other page actions, including typing, scrolling, uploading and downloading. Verify the signed-in account before writes and use `browser_vault` for authentication forms.

Use chrome_profiles to list or select a Chrome profile when requested. Use the same session alias for selection and browsing. Each task opens its own window even when tasks share a profile. list_devices shows the selected device. set_device switches it when requested and all active plugin windows have finished.

When the user requests a window be kept available, call chrome_profiles with action keep_window after opening it. Confirm the reported state is kept. In the same conversation, list_windows returns its session ID. Pass that ID as the browser_exec session to resume it, or to chrome_profiles with close_window to close it. Ordinary task windows close at the end of the turn.
