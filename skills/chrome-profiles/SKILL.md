---
name: chrome-profiles
description: Select an original Chrome device or profile for browsing, or keep and resume a task window.
---

Use Hermes's browser_exec tool to browse in the selected Chrome. Check its live schema and native helpers before operating; old transcripts are not authoritative. In 0.21.0, use code, session, and timeout_s; the old site_control and click() were absent in the runtime probe. Use available helpers such as goto_url, js, fill_input, and upload_file. Verify the signed-in account before writes, wait for the actual UI to mount, and verify the result before retrying. Use browser_vault for authentication forms. Do not reuse removed Flow catalog operations. Confirm state: kept before reporting a window is retained.

Use chrome_profiles to list or select a Chrome profile when requested. Use the same session alias for selection and browsing. Each task opens its own window even when tasks share a profile. list_devices shows the selected device. set_device switches it when requested and all active plugin windows have finished.

When the user requests a window be kept available, call chrome_profiles with action keep_window after opening it. In the same conversation, list_windows returns its session ID. Pass that ID as the browser_exec session to resume it, or to chrome_profiles with close_window to close it. Ordinary task windows close at the end of the turn.
