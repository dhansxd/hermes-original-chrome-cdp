---
name: chrome-profiles
description: Browse with original Chrome, click a named page control, select a profile, or keep and resume a task window.
---

Use Hermes's native `browser_exec` to browse in the selected Chrome. When you know the button's visible text or accessibility label, use `print(cdp("OriginalChrome.click", target="Domains"))` with that label. The provider checks the site's saved controls across tasks and Chrome profiles. Ordinary native clicks also teach the catalog. The provider can use a saved locator inside a native script automatically. Use the usual browser helpers when the task specifies an exact element, gesture, or point.

For a control on a named card or section, pass the button label as `target` and the visible card title separately as `within`, for example `cdp("OriginalChrome.click", target="Edit", within="Notifications")`.

Read the click result before acting again. With `dispatched: true`, Chrome has received the click. Continue from the resulting page or wait for the requested outcome. With `dispatched: false`, no click was sent. If the page is still loading, wait for the control to appear. If the name is ambiguous, supply its visible card or section title. To find an unknown or covered control, inspect the relevant DOM in the same window, then use a screenshot if needed. Use native helpers for other page actions, including typing, scrolling, uploading and downloading. Verify the signed-in account before writes and use `browser_vault` for authentication forms.

Download files through the current Chrome session. Use the page's download control when available. For an image already loaded in the page, use CDP `Page.getResourceTree` to find its frame and exact resource URL, then `Page.getResourceContent` to read Chrome's copy. Decode the returned content when `base64Encoded` is true and write the file locally. Keep the network request in Chrome, including for media served from a CDN.

After a reload, wait for the element you intend to read, for example `if wait_for_element(selector, timeout=20, visible=True): ...`. The helper returns a boolean. Read the element when it appears. If it is still missing, inspect the current page or dialog before deciding the next action.

When working across tabs in the same task window, keep the tab IDs from `new_tab()` or `list_tabs()`. Use `switch_tab(target_id)` before reading or acting in another tab. To bring that tab to the front as well, use `switch_tab(target_id, activate=True)`. Calling `activate_tab()` alone changes which tab is visible while browser commands still target the previously attached tab.

After Save or Publish, keep the editor open if the save is still uncertain. When confirmation is needed and the page gives none, open the saved result in another tab of the same `browser_exec` session. If a page read times out during reload, run `print(page_info())` in that session as a separate call. A `beforeunload` dialog means the page may have unsaved changes. Choose Cancel with `cdp("Page.handleJavaScriptDialog", accept=False)` to keep the draft, then continue in the same session.

Use chrome_profiles to list or select a Chrome profile when requested. Use the same session alias for selection and browsing. Each task opens its own window even when tasks share a profile. list_devices shows the selected device. set_device switches it when requested and all active plugin windows have finished.

When the user requests a window be kept available, call chrome_profiles with action keep_window after opening it. Confirm the reported state is kept. In the same conversation, list_windows returns its session ID. Pass that ID as the browser_exec session to resume it, or to chrome_profiles with close_window to close it. Ordinary task windows close at the end of the turn.
