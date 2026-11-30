---
name: chrome-profiles
description: Browse with original Chrome, click a named page control, select a profile, or keep and resume a task window.
---

Use Hermes's browser_exec to browse in the selected Chrome, with code, session and timeout_s. On this experimental branch, when using local Original Chrome and you know the name of the button or link, call `print(cdp("OriginalChrome.click", target="Domains"))` with its actual UI name. The provider looks up the button in the shared site catalog, then the current DOM. A dispatched click must not be repeated just because the website takes time to respond. If the control could not be located, inspect the current page or screenshot and use the normal native helpers in the same window. Native clicks work independently of the catalog. Continue using goto_url, js, fill_input, upload_file and the other live helpers normally. Verify the signed-in account before writes and use browser_vault for authentication forms.

For a control on a named card or section, pass the button label as `target` and the visible card title separately as `within`, for example `cdp("OriginalChrome.click", target="Edit", within="Notifications")`.

Use chrome_profiles to list or select a Chrome profile when requested. Use the same session alias for selection and browsing. Each task opens its own window even when tasks share a profile. list_devices shows the selected device. set_device switches it when requested and all active plugin windows have finished.

When the user requests a window be kept available, call chrome_profiles with action keep_window after opening it. Confirm the reported state is kept. In the same conversation, list_windows returns its session ID. Pass that ID as the browser_exec session to resume it, or to chrome_profiles with close_window to close it. Ordinary task windows close at the end of the turn.
