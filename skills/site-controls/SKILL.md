---
name: site-controls
description: Browse websites in Original Chrome with browser_exec, use mapped site controls, select files for upload, download, and resume a kept window.
---

# Browsing in Original Chrome

Use `browser_exec.code` for ordinary browsing. Example: `goto_url("https://example.com"); wait_for_load(); print(page_info())`.
Read the current DOM with `print(js("document.title"))`, fill a field with `fill_input(selector, text)`,
and request a button with `click("visible name")`. A named click always uses the site's catalog first.
Use Python loops to process results. Use `cdp("Page.getFrameTree")` and
`js(expression, target_id=frame)` for inspection in the task's browser session.
Use `upload_file(selector, path)` for a specific file input, including a hidden input. After a form
submit or file selection, verify the requested result on the site. Use Hermes's normal vault for credentials.

All sites share one catalog of button mappings. Name the UI target once.
The plugin tries the mapping in the current window, then uses DOM and screenshot
continuation if necessary. Chrome confirms the effect before the mapping can be
reused on another page, account or Chrome profile at the same site.
Use `list` for origins and `describe` with the returned origin for button names.
Use `browser_exec.site_control` for structured actions in the task’s session.

Use these actions in `site_control` to open a known address and fill a field
that can be identified by one CSS selector on the current page:

```json
{"action":"navigate","params":{"url":"https://example.com"}}
```

```json
{"action":"type","params":{"selector":"#search","text":"Search terms"}}
```

Keep the same `browser_exec.session` across calls. Typing replaces the existing
text by default. Pass `"clear_first":false` in `params` to type at the current
insertion point.

Read visible text from the open page with `{"action":"read"}`. To read a
specific part of the page, pass a CSS selector in `params`. The result
contains the page title, text, and a `truncated` flag. If the text was
truncated, read a smaller section in the same browser session.
`read` can also take `max_chars` and a CSS `frame` selector for an iframe.
Use `inspect` with a selector to see element attributes, or `page_info` for
the current URL, title, viewport and scroll position.

To activate a named control in the current page, use
`{"action":"click","params":{"target":"Show details"}}`. If it returns a
`screenshot_id`, use the screenshot to locate that same control. Repeat the
action and target with the returned ID and `point: [x, y]`. Measure each
coordinate as a fraction of the screenshot width or height from the top-left
corner. Use the same browser session. For `stale_screenshot`, request the
named click again. Once the click is dispatched, inspect the outcome before
deciding to click again.

The plugin selects matching catalog entries before trying
DOM and screenshot fallback. Use `read` to check the result of a dispatched
click in the same tab. That read also lets the catalog verify a delayed UI
change. Use the page's actual response to distinguish processing, success
and failure. Use `screenshot` when the requested result is an image of the page.
A screenshot from that action carries no click continuation ID.

### Verify a saved edit

When Save closes an editor, check the edited field on the same item. A closed
editor confirms the click. If the field still shows its old value, wait for any
visible save in progress. When it is safe to leave the current view, reload the same item in the same tab
and read the field again. Preserve any unsaved draft and avoid resubmitting a form.
If the detail view still leaves the result unclear, reopen the editor and
read its saved value before typing. Report success when the requested value
is present. If it remains unclear, report that the save is unconfirmed and
what you observed. Verify the existing edit before sending it again.

## Select a file

Use `upload` in the current tab with the intended file's absolute path.
When the page has one enabled file input, pass `path` by itself. When a
button opens the picker, add its visible label as `target`.

```json
{"action":"upload","params":{"path":"/absolute/path/video.mp4","target":"Pilih file"}}
```

If this returns a screenshot ID, continue the same named click with its ID
and position. The file request remains attached to that click. Pass `paths`
instead of `path` for a file input that accepts multiple files. Check the page
for upload progress after `file_selected`. Read the result before retrying an
unconfirmed selection.

## Native browser actions

- `scroll` accepts `dx`, `dy`, and optional viewport coordinates `x`, `y`.
- `press_key` accepts a `key` and the optional native modifier bitmask.
  Enter or Space on a focused control uses the named click path when that
  key activates the control.
- `wait` accepts `mode` of `load`, `element`, `network_idle`, or `seconds`.
  Use `selector` for `element` and `seconds` for a fixed delay.
- `tabs` accepts `mode` of `list`, `current`, `open`, `switch`, `close`, or
  `ensure`. Pass `url` to `open` and a task `target_id` to `switch` or `close`.
- `events` returns a summary of CDP observations from the current session.
- `screenshot` accepts optional `full`, `max_dim`, and a new absolute PNG
  `path`.

Open the requested site in the selected profile. Handle a visible welcome or
informational popup in the same window before continuing. After submitting,
check progress on the current page. Verify the result and complete requested
downloads and delivery. If an action was sent, check its effect before retrying.

When a download originates on Windows and the file is needed on the Hermes host,
use `download` with the button's `target`. If the transfer is pending, use
`download` with its `receipt` in the same window. A completed transfer supplies
a local file path and SHA-256.

## Keep a Chrome window available

Keep a window when the user explicitly asks to leave it open or when the
requested outcome clearly requires it to remain open after the turn. First
verify that the page or ongoing action the user asked to leave available is
ready. A `running` status alone does not request retention. When the user asks
to return later, report the confirmed progress as pending.

Pass `{"action":"keep_window"}` as `site_control` with the current
`browser_exec.session`. Wait for `state: kept` before
saying that the window will remain open. In a later turn in the same Hermes
conversation, `{"action":"list_windows"}` lists kept windows. To continue, use
that exact ID as `browser_exec.session` for site controls or ordinary browsing.
Check the existing page or job without starting it again. If asked to close a
kept window, pass `{"action":"close_window"}` with its exact session ID. Ask
which window only if the request is ambiguous and several windows match.
