# Stable Chrome provider

The main branch provides the selected original Chrome device and profile, launches or attaches to Chrome, and gives each task its own window. All page operations use the browser_exec implementation supplied by the installed Hermes version.

## Acceptance

- Plugin loading leaves the native browser tool registration and page code intact.
- Chrome starts from a stopped or windowless state and supports an existing desktop session. The plugin only cleans up the windows it owns.
- Concurrent tasks can use the same or different profiles. Profile rules and subagent inheritance continue to apply. Changing the default leaves existing sessions intact.
- Normal tabs may share a window. A site, Chrome or Browser Harness may open another window during the task. Keep, resume and close operate on the task's own pages across those windows. Preserve the windows and tabs of other tasks and the user.
- Retention is available within the owning conversation on every Hermes entry point and website. An explicit session name with one matching kept window resumes that window. The exact session ID can also identify a window. Stop, failure, disconnect and normal completion retain their established cleanup behavior.
- The selected device handles the session. Remote Windows uses the existing SSH companion. Each installation uses its own local settings.
- Test page interactions through the upstream dispatcher on real sites. Compare profile and session behavior against the previous installed revision.

Install, enable, update, disable and remove through the [documented Hermes lifecycle](README.md#update-and-lifecycle). The [experimental branch](https://github.com/dhansxd/hermes-original-chrome-cdp/tree/restore-native-browser) retains the reusable-button catalog and its history.

## Stable 0.21.4 window continuation

On macOS 27.2.1 with Chrome 158.0.8127.108, Hermes 0.23.5 and Browser Harness
0.1.13, the native dispatcher resumed the kept IANA document by exact ID on
`a1a32df`. Repeating its explicit session name in a later turn opened a second
window. With the 0.21.4 change, both calls preserved the original target ID,
document time origin and single task window.

In isolated Hermes contexts for cron and WhatsApp, the same named continuation
worked on IANA and Python.org. A locally installed beforeunload handler in each
test tab triggered a Chrome dialog. A separate call to the same session found
the dialog, cancelled navigation and read the original document. Test cleanup
preserved the pre-existing Chrome window. The six public-site scenarios passed
together on rerun. The first pass encountered a concurrent Chrome profile
metadata change during profile selection. The file-transfer test now waits
for the upload receipt and checks Chrome's configured download directory.
It passed on both revisions, including the download checksum. The 242 unit
tests and Hermes plugin validation passed on the candidate.

## Stable 0.21.3 background tab guidance

On the same macOS, Chrome, Hermes and Browser Harness versions as the dialog
comparison below, explicit tab selection on `4c5b8b7` left a background page
hidden. On that same target, native CDP focus emulation made the page visible
and disabling it restored the hidden state. This opened the actual upload
menu in YouTube Studio and advanced playback on an existing Instagram Reel.
The first Studio probe used an obsolete selector and failed to find the
button. Targeting its visible accessible name succeeded. An Instagram
composer also decoded a 47-second 1080×1920 attachment on a background
tab. The test discarded that draft inside the composer.
The change documents the existing native helper in the profile skill.

## Stable 0.21.2 dialog verification

On macOS 27.2.1, Chrome 158.0.8127.107, Hermes 0.23.5 and Browser Harness
0.1.13, an unsaved edit in the real YouTube Studio channel editor triggered
Chrome's `beforeunload` dialog when reloaded. The test used two task-owned
tabs and never published the edit. With a DOM read outstanding, both
`f64b26c7` and `0b737dee` blocked target discovery on the same client
connection. Direct CDP to the same Chrome installation could still find the
target, cancel leaving and read the unsaved text.

The stable fix ports the dialog transport and regression tests from
`ac5416fb`. Both the direct protocol probe and the native Hermes dispatcher
could dismiss the dialog and read the original unsaved text on the same
target. With the native dispatcher attached to the sibling tab, the dialog
event's CDP session also delivered the answer to the correct editor. An
initial sibling-tab run timed out in native navigation before reaching the
editor. The rerun reached the editor and passed. The comparison establishes
a blocked-recovery bug across the two stable revisions. It does not attribute
the site's decision to prompt to the number of tabs.

All 241 unit tests, the Hermes plugin validator, six public-site browser
checks, and the live file-transfer scenario passed. The latter verified a
W3C upload, RFC scrolling, Python documentation input and a PyPI download
against its published checksum.

## Stable 0.21.1 verification

On macOS 27.2.1 with Chrome 158.0.8127.107 and Hermes 0.23.5, stable
`f64b26c7` rejected retention of a task with a second physical window on IANA.
The relay regression also reproduced the rejection of an owned new tab when
Chrome placed it in another window. Ordinary turn cleanup of a site popup and
retention of a single window passed on that revision.

On `c6b56a32`, 238 unit tests and the six public-site cases in
`tests/live_click_and_input.py` passed. Native Hermes opened an ordinary tab
in the same window, retained and resumed the same three page IDs across two
windows, and closed only the owning task's pages. After the original page was
closed between turns, the native `ensure_real_tab()` helper selected the
surviving popup. Ordinary turn cleanup also closed a separate `noopener` popup
while the other task continued browsing on the same profile.

## Stable 0.21.0 verification

Compared the installed experiment at `28f037420f770089260d5bfcf2326a3a3eeda127` with the 0.21.0 revision containing this record on macOS 27.2.1, Chrome 158.0.8127.38 and Hermes 0.23.5.

- Both revisions passed the same four-agent profile, interruption, reload and cleanup scenarios. The stable run used the public Hermes tool dispatcher. Six agents also passed on one shared profile and split between two profiles, while an independent window stayed open.
- The experiment replaced the native tool registration and rejected the native coordinate click on the real ElevenLabs voice creation screen. Stable kept the native handler and schema, opened the Voice Design editor with the same click and closed its task window. The check ended before generation.
- The initial stable candidate opened a second window for a native new tab. After the tab placement fix the same test retained one window and the same document across native idle eviction. Explicit retention, resume and close passed in a separate real-site test.
- The W3C validator received a throwaway file, the Python documentation field accepted input, an RFC scrolled and a PyPI download matched its published checksum. A Unicode multiline textarea preserved its line breaks using native `type_text` on a focused field. Native `fill_input` on that field omitted the line breaks in this environment.
- The 236 unit tests and Hermes plugin validator passed. The real Chrome run verified the installed Browser Harness Python files against their package hashes. Remote Windows was covered by local routing, transport and cleanup tests; a physical Windows desktop was unavailable.
