# Stable Chrome provider

The main branch provides the selected original Chrome device and profile, launches or attaches to Chrome, and gives each task its own window. All page operations use the browser_exec implementation supplied by the installed Hermes version.

## Acceptance

- Plugin loading leaves the native browser tool registration and page code intact.
- Chrome starts from a stopped or windowless state and supports an existing desktop session. The plugin only cleans up the windows it owns.
- Concurrent tasks can use the same or different profiles. Profile rules and subagent inheritance continue to apply. Changing the default leaves existing sessions intact.
- A retained window can be resumed and closed within its owning conversation. Stop, failure, disconnect and normal completion retain their established cleanup behavior.
- The selected device handles the session. Remote Windows uses the existing SSH companion. Each installation uses its own local settings.
- Test page interactions through the upstream dispatcher on real sites. Compare profile and session behavior against the previous installed revision.

Install, enable, update, disable and remove through the [documented Hermes lifecycle](README.md#update-and-lifecycle). Reusable-button work for local Chrome continues on [experiment/mac-native-click-catalog](https://github.com/dhansxd/hermes-original-chrome-cdp/tree/experiment/mac-native-click-catalog). The [earlier catalog implementation](https://github.com/dhansxd/hermes-original-chrome-cdp/tree/restore-native-browser) remains available separately.

## Local Mac catalog experiment

The `experiment/mac-native-click-catalog` branch starts at stable `f64b26c7`. Observe native clicks on named controls in the selected Chrome task window. Store reusable locators per web origin across profiles and tasks. Consult saved controls during ordinary native input as well as explicit name requests. Preserve the original click target, return value and side effects, including whether a script asks for the first or last matching element. A coordinate still targets the specified point. After a layout change, an observed click on the rediscovered control updates the stored locator.

Use the public Hermes dispatcher with a temporary Hermes home for the comparison. On IANA, click Domains from About, start another task in a different Chrome profile, click Domains from Numbers, and check both the destination and the reported source. On ElevenLabs, use the existing signed-in test profile to open Voice Design with a native coordinate click. Stop at the editor. Check task-window cleanup after each scenario. A separate model-driven CLI run checks whether an ordinary request finds the feature.

### Verification on December 1, 2026

Candidate `b6756c1613153deeb773c7f14b9e4fb4b3db5c17` was tested on macOS 27.2.1, Chrome 158.0.8127.38 and Hermes 0.23.5. The installed stable comparison was `56b840b7`; its provider code matches the branch base `f64b26c7`. Only their bundled skill differs.

- Stable and candidate opened IANA Domains and the real ElevenLabs Voice Design editor using native coordinates. Stable returned CDP error -32601 for the experimental named click.
- On the candidate, native coordinate and JavaScript clicks taught the catalog. A stale locator in the temporary catalog resolved through the live IANA DOM. The next click reused the repaired entry. Before the event-order fix, a release acknowledged just before the DOM event left the stale entry in place.
- Two independent Hermes CLI conversations received ordinary browsing requests. The first clicked Domains from IANA About and reported `source=dom`. The second used another Chrome profile and clicked Domains from IANA Numbers with `source=catalog`. Both reached `https://www.iana.org/domains`. The model received no click syntax in either user prompt. A coordinate-only request still uses the supplied coordinates.
- All four real-site dispatcher scenarios and both final CLI conversations returned to their starting window inventories. An earlier exploratory CLI inventory check observed one extra window. The final runs kept the independently open window throughout.
- All 236 unit tests passed, as did the Hermes plugin validator. The dispatcher tests checked native tool handler identity and schema equality. Windows and transfer of catalog data are outside this experiment.

### Repeated button labels on December 1, 2026

Compared `8c4e8dfa` with `6bbb01fe9f98404d31dce44c997c4d1bac197742` (0.22.0-alpha.2) on macOS 27.2.1, Chrome 158.0.8127.38 and Hermes 0.23.5. Both used an isolated Hermes home and the same existing Chrome test profile.

- The real ElevenLabs Voice Creation page had four visible `Create new` buttons. On the baseline, two fresh CLI sessions reached the Voice Design editor through DOM fallback. Neither reused the catalog. The dispatcher also returned `ambiguous` when given the button and card names together.
- The candidate takes the visible card or section name in `within` for a repeated button label. The real-site regression checked three requests on both visits. A bare label returned `ambiguous`, a nonexistent card returned `not_found`, and the Voice Design card dispatched once. Its first visit used the DOM and its second visit used the catalog. Both visits reached the Voice Design editor URL and displayed an editable field.
- All five real-site dispatcher scenarios, 236 unit tests and the Hermes plugin validator passed. Ordinary coordinate clicks still opened the editor and IANA still reused a saved link across profiles. Each real-site dispatcher scenario restored its starting window inventory.
- In two fresh Hermes CLI conversations the prompt asked to use the card's button and report the visible description field. It supplied no tool or catalog syntax. The first dispatched click reported `source=dom`, the second `source=catalog`. Both sessions reached the URL with `creationType=voiceDesign`, found the Prompt field and closed their task windows. The model still inspected page text while waiting for the UI and checking the result. An early lookup before the card appeared dispatched no input. No voice was generated.

### Concurrent catalog use on December 1, 2026

Tested `d60bcd10a26ec566cd7e7c0e63e4c7481ccb8cae` (0.22.0-alpha.2) with two model-driven Hermes CLI conversations in the same isolated Hermes home. Both used local Chrome's Default profile on macOS 27.2.1, Chrome 158.0.8127.38 and Hermes 0.23.5. The test started with an empty catalog and zero Chrome windows.

- A clicked Domains from IANA About. Its tool returned `source=dom` and the Domains URL. Once the database contained the new entry, the test started B. A stayed in its active turn, waiting for a local test signal.
- B clicked Domains from IANA Numbers. Its tool returned `source=catalog` and the Domains URL while macOS showed both distinct task windows open. Neither user prompt supplied click syntax.
- B finished first. The native window inventory matched the original A window's identity. The test then released A, which clicked Numbers and read the Numbers URL. When A finished, the native inventory returned to zero.

The first attempt stopped when the external macOS window observer returned `-25204`. The repeat started with a fresh catalog and retried transient window reads. All browser and cleanup checks passed on that repeat with the same plugin revision.

### Automatic reuse in ordinary browser actions on December 1, 2026

Compared `2405fd1fec7da113cc7f280d6f34c744818bc03e` with `e4331a1c56c90f6b968e2ef8278f9e5fdf483172` (0.22.0-alpha.3) on macOS 27.2.1, Chrome 158.0.8127.38 and Hermes 0.23.5. The experimental runs used temporary Hermes homes. The default Telegram gateway ran stable 0.21.0 from `f64b26c7` with its bundled profile skill.

- Three failures reproduced on the earlier revision. The IANA JavaScript click missed the saved locator, a Threads composer click by visible label returned `not_found`, and a native click on a resolved CDP element went unrecorded. The same scenarios passed on the candidate. The Threads test opened the editor without posting.
- Two independent Hermes conversations clicked Domains from different IANA pages and Chrome profiles. Both reached the requested destination. The first created a catalog entry. The second matched the saved control. Each returned to its initial window count.
- All 238 unit tests, the Hermes plugin validator and 14 real Chrome tests passed. The real tests included upload, download, typing, scrolling and retaining, resuming and closing a task window. The experiment leaves explicit page reads and coordinate targets under Browser Harness control.

### Threads composer in two independent Hermes CLI sessions, December 1, 2026

Tested `458f07173ab36dbcbd6ff7b3a80f78da93c8ff47` on macOS 27.2.1 with Chrome 158.0.8127.38 and Hermes 0.23.5. Two fresh CLI conversations used one isolated gateway, one signed-in Chrome profile and an initially empty catalog. Both received the same ordinary request to open the composer from its visible home-page label and leave it empty.

- Both sessions used native `browser_exec`. A read-only check found a visible, empty editable field in the dialog each time. Chrome returned to its starting window count after each turn.
- The first click saved one Threads button. The second produced the provider log `Native Chrome input matched a saved control.` Both conversations also read the computer-use skill and searched the page for the visible label.
- The second conversation searched `body *`, used a predicate to find a visible text node, walked to its closest button, then clicked. Checking that exact expression against the stored locator returned unchanged JavaScript. The catalog recognized the resulting click. It did not save the second search in this scenario.

### Reusing a saved control before a page-wide label search, December 1, 2026

Compared `ed037c7375108c0130103f7dd868792c863969c4` (0.22.0-alpha.3) with `8adcb304b385c0084f6029b3fed46689e54dcdbc` (0.22.0-alpha.4) on macOS 27.2.1, Chrome 158.0.8127.38 and Hermes 0.23.5. The test gateway and its catalog used a temporary Hermes home. The default gateway ran stable 0.21.0 throughout.

- Replaying the native Threads click on alpha.3 found the visible text by searching the whole document again. An intermediate fix handled the direct click, but a second CLI run revealed that finding the same label to calculate a pointer position still repeated the search.
- On alpha.4 the cold click saved its interactive parent. Two new task windows reused that entry to find the label beneath it, once for a click on its closest button and once for a native coordinate click. In both cases the test observed the stored element during the lookup, before the click, and checked that the original page-wide search never executed. All three tasks opened an empty editor and closed their own window.
- Two fresh Hermes CLI conversations received the same ordinary request with an empty catalog at the start of the first. The first used native coordinates. The second used a JavaScript click, and an independent observer recorded a catalog hit before that click. Both editors opened empty and the window count returned to its starting value after each conversation. Both sessions read the computer-use skill, and the second also inspected open applications through the terminal before navigating with `browser_exec`.
- All 240 unit tests passed, as did the Hermes plugin validator. Fourteen of the 15 real Chrome scenarios passed on the first final run. The multiline typing test timed out navigating to httpbin before reaching the input and passed on an immediate repeat. The scenarios included clicking the first of several matching elements, retaining JavaScript return values and regular expression captures, reusing a button on another page and profile, repairing a stale location, uploads, downloads and window cleanup. In the baseline comparison the ElevenLabs editor also failed to appear once and passed on repeat.

### Unsaved editor and reload dialog, December 2, 2026

Compared `f0f53749` (0.22.0-alpha.4) and `ac5416fb17ed49a0f76451e5b206db67d694a1dc` (0.22.0-alpha.5) on macOS 27.2.1 with Chrome 158.0.8127.107 and Hermes 0.23.5. The public Hermes dispatcher used an isolated home and a task-owned window in a signed-in Chrome profile.

- Each run opened the real YouTube Studio channel description editor, added an unsaved marker to the draft, and requested a reload. The test never clicked Publish. On both revisions, `page_info()` reported `beforeunload` and the native dismissal kept the draft when no page read was outstanding.
- Repeating the Telegram sequence with a DOM read pending during reload reproduced the failure on alpha.4. The plugin's downstream connection waited for the read to finish before answering the target discovery needed for the next call. On alpha.5 the original read still timed out, then a new `browser_exec` call in the same session detected the dialog and dismissed it. The marker remained in the same editor after opening the public channel in a second tab and switching back. Cleanup restored the original window count.
- Both revisions preserved a peer task window on the same profile while browsing IANA and Python.org. All 243 candidate unit tests and the plugin validator passed. Thirteen of 15 real Chrome scenarios passed on the first final suite run. The Threads catalog test used the full search once, and the Python documentation typing assertion in the transfer test read an empty field once. Both passed on individual reruns, including the W3C upload and checksum-verified PyPI download. A separate dialog run initially timed out navigating to Studio before the editor loaded and passed on repeat.

### Reusing the last matching label, December 2, 2026

Compared `feee9b05d94b09fce54cf9202f3ae6bc3d22d60e` (alpha.5) with `54b869fc313b294954665dd272a6459d5e0ce077` (alpha.6) on macOS 27.2.1, Chrome 158.0.8127.107 and Hermes 0.23.5. Both used native `browser_exec` in temporary Hermes homes.

- On the real Facebook profile page, the original Telegram script chose the last matching label and opened the editor on both versions. Its document-wide search ran on both visits to alpha.5. On alpha.6 it ran on the first visit only. Each visit verified the exact click recipient and the open editor. The test made no edits. An initial navigation timed out before the editor test started. An intermediate implementation still repeated the search because the site wrapped layout methods unrelated to the text comparison.
- On the real IANA About page, the last of multiple links labeled Protocols received one click per visit. On alpha.5 the second visit still ran the full query. On alpha.6 a second profile reused the saved location. Pointing that entry at an earlier identical label in the test catalog triggered the original lookup, then the next visit reused the corrected entry. The tests checked task-window cleanup.
- All 245 candidate unit tests and the Hermes plugin validator passed. The real Chrome suite passed 15 of 16 cases on its first candidate run. Threads reported an obscured composer control once and passed on repeat. On the comparison version, 13 of 15 passed on the first run and both ElevenLabs scenarios passed on repeat. The suite also exercised native typing, scrolling, upload, download and task-window retention.

### Icon-only controls and switching tabs, December 2, 2026

Compared `d767ecd6812640a90dd516b8bc97786c051f31e9` (alpha.6) and `137a1c835bafd13547caeee27f3b8e50c3aa2d76` (alpha.7) on macOS 27.2.1, original Chrome 158.0.8127.107 and Hermes 0.23.5. The native dispatcher used temporary Hermes homes and a signed-in test profile.

- On the Instagram profile page, native clicks opened the new-post editor and its crop menu on alpha.6. The catalog had no entry for either control. On alpha.7 both clicks taught the catalog. On the site's home page, a second task reused both entries by name. A third task repeated the original native clicks and opened the same editor and crop menu without evaluating the original document-wide icon queries. Each task closed its own window. A disposable video remained a draft throughout.
- On both versions, activating the IANA tab while attached to Python.org left a subsequent read on Python.org. Switching the attachment returned the IANA and Python hostnames in order in the same browser call. The browser skill now documents this distinction.
- All 245 unit tests and the plugin validator passed. The first candidate suite run passed 16 of 17 real Chrome scenarios. The ElevenLabs card test initially missed the editor, and one repeat queried the buttons while they were still disabled. Waiting for enabled buttons passed on both versions. Two Threads cases were intermittent on alpha.6 and passed on repeat. The suite also covered native typing, scrolling, upload, download and window retention.

### Learning a control that contains another link, December 3, 2026

Compared `33792b077c1a1f1a59ea21a4780b2ec99335945a` (alpha.7) and `6319530c254bf68b78f6058840fb07c70a0b80ed` (alpha.8) on macOS 27.2.1, Chrome 158.0.8127.107 and Hermes 0.23.5. The native dispatcher used isolated Hermes homes and real Chrome task windows.

- On Instagram's mobile layout, the center of the user's Story button hit a separate, unnamed link around the picture. Alpha.7 dispatched input to that link and saved no entry. Alpha.8 clicked the exposed surface of the Story button. The actual event recipient matched the requested visible label. A second task found that saved label and clicked the same control with `source=catalog`. Both windows closed. The test did not submit media.
- A reload and resource-read check found the visible profile image and read JPEG bytes from the loaded Chrome resource through CDP. An initial exploratory reload ran too early, before the first page was attached. Waiting for the initial page, reloading and waiting for the target element succeeded.
- All 245 unit tests and plugin validation passed. The baseline suite passed 17 real Chrome scenarios. On the first candidate run, 15 of 18 passed. A Threads query repeated its full search once and passed on repeat. Two window comparisons saw the same additional window appear and later disappear. Both passed on repeat. The ElevenLabs comparison also intermittently reached the expected Voice Design URL before the editor appeared on both revisions. Waiting for initial network activity to settle before clicking passed on both. The final targeted run passed ElevenLabs and both Story visits.

## Stable 0.21.0 verification

Compared the installed experiment at `28f037420f770089260d5bfcf2326a3a3eeda127` with the 0.21.0 revision containing this record on macOS 27.2.1, Chrome 158.0.8127.38 and Hermes 0.23.5.

- Both revisions passed the same four-agent profile, interruption, reload and cleanup scenarios. The stable run used the public Hermes tool dispatcher. Six agents also passed on one shared profile and split between two profiles, while an independent window stayed open.
- The experiment replaced the native tool registration and rejected the native coordinate click on the real ElevenLabs voice creation screen. Stable kept the native handler and schema, opened the Voice Design editor with the same click and closed its task window. The check ended before generation.
- The initial stable candidate opened a second window for a native new tab. After the tab placement fix the same test retained one window and the same document across native idle eviction. Explicit retention, resume and close passed in a separate real-site test.
- The W3C validator received a throwaway file, the Python documentation field accepted input, an RFC scrolled and a PyPI download matched its published checksum. A Unicode multiline textarea preserved its line breaks using native `type_text` on a focused field. Native `fill_input` on that field omitted the line breaks in this environment.
- The 236 unit tests and Hermes plugin validator passed. The real Chrome run verified the installed Browser Harness Python files against their package hashes. Remote Windows was covered by local routing, transport and cleanup tests; a physical Windows desktop was unavailable.
