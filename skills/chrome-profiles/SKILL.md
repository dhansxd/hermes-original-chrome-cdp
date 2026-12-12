---
name: chrome-profiles
description: Use when choosing a Chrome device or profile, keeping or resuming a browser window, signing in, signing up or handling password and passkey prompts.
---

Use native `browser_exec` in the selected Chrome. Navigate the initial task tab with `goto_url`. Reuse a task tab by its `targetId` when returning to its editor or result. Open another tab or window when the task needs it. Check the signed-in account before writing and the result before retrying.

For sign-in, sign-up and password tasks, follow the requested method and the form or dialog currently visible. Use native browser helpers for page controls and `browser_vault` for supported credentials or verification codes when appropriate. Skip steps that do not appear.

For a native sign-in prompt on local Mac Chrome, call `chrome_profiles` with `action="auth_prompt"`, the same `session` and the initiating tab's `current_tab()['targetId']` in `target`. Never pass passwords or codes here.

- If a saved-login picker is needed and missing, inspect with `focus=true` to bring the task's login tab forward. If it still reports `no_prompt`, click the empty login field with `browser_exec` and inspect again before typing. A field that just gained focus may need another click. Leave normal browsing in the background.
- Omit `account` and `choice` to inspect. For `account_required`, choose from `choices` in display order using the user's request, masked hints and displayed managers. Pass the chosen row's `choice` back. For “last account”, use the last row. If the exact username or email is known, you can pass it directly as `account`.
- If the user specified Apple Passwords or Google Password Manager, pass `password_manager="apple_passwords"` or `"google_password_manager"` on each `auth_prompt` call. Otherwise omit it. Follow the displayed provider label. A Google login page may offer Apple passkeys. On `provider_unavailable`, report that the requested source cannot be matched in this prompt. Never silently switch providers.
- `step=select` chooses the saved account. If sign-in is still pending after `choice_pressed`, inspect the current prompt on the same target. For `step=confirm`, use the matching confirmation's own `choice` or the same exact `account` to press Continue. A passkey dialog can start directly at `confirm`.
- Verify the result in the same tab. Never repeat an unchanged selection or treat a press as proof of login. `no_prompt` only means no recognized prompt on this tab.
- For `user_action_required` or device verification, let the user finish on their device. Keep and resume this window across turns. Do not use `computer_use`.

If a control or media preview stalls in a background tab, check `document.visibilityState` on its owned target. When it is `hidden`, native `browser_exec` can temporarily focus that page with `cdp("Emulation.setFocusEmulationEnabled", enabled=True)`. Check the actual control or preview. Turn this off on the same target with `enabled=False` in `finally` before switching away.

When an overlay is visible inside a page, read its controls and resolve it before continuing behind it. If navigation or reload times out, use `page_info()` in a separate call on the same session before retrying. It can report a pending Chrome dialog even when the page stops responding. For `beforeunload`, cancel with `cdp("Page.handleJavaScriptDialog", accept=False)` to preserve an unfinished draft. Accept leaving only when the intended changes are saved or should be discarded. If several tabs are involved, `drain_events()` identifies the source of a pending `Page.javascriptDialogOpening` by URL and CDP session. Pass that event's `session_id` to the dialog command when it belongs to a different attachment. A “No dialog is showing” response on another tab says nothing about the editor.

Use chrome_profiles to list or select a Chrome profile when requested. Use the same session alias for selection and browsing. Each task opens its own window even when tasks share a profile. list_devices shows the selected device. set_device switches it when requested and all active plugin windows have finished. Pass the device ID from list_devices in chrome_device.

Ordinary task windows close automatically when the turn ends. When the user requests an open window or the task needs one to stay available, use `keep_window` and confirm it returned `state: kept`. To continue there in the same conversation, pass the same explicit session name or the kept session ID to `browser_exec`. Use `list_windows` to find the ID when the name is unknown or matches several kept windows. Use `close_window` with the ID to release the window, including its owned tabs and child windows. Closing expires that ID. For a fresh window, use a session name.
