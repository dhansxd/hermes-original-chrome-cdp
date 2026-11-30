# Stable Chrome provider

The main branch provides the selected original Chrome device and profile, launches or attaches to Chrome, and gives each task its own window. All page operations use the browser_exec implementation supplied by the installed Hermes version.

## Acceptance

- Plugin loading leaves the native browser tool registration and page code intact.
- Chrome starts from a stopped or windowless state and supports an existing desktop session. The plugin only cleans up the windows it owns.
- Concurrent tasks can use the same or different profiles. Profile rules and subagent inheritance continue to apply. Changing the default leaves existing sessions intact.
- A retained window can be resumed and closed within its owning conversation. Stop, failure, disconnect and normal completion retain their established cleanup behavior.
- The selected device handles the session. Remote Windows uses the existing SSH companion. Each installation uses its own local settings.
- Test page interactions through the upstream dispatcher on real sites. Compare profile and session behavior against the previous installed revision.

Install, enable, update, disable and remove through the [documented Hermes lifecycle](README.md#update-and-lifecycle). The [experimental branch](https://github.com/dhansxd/hermes-original-chrome-cdp/tree/restore-native-browser) retains the reusable-button catalog and its history.

## Local Mac catalog experiment

The `experiment/mac-native-click-catalog` branch starts at stable `f64b26c7`. Observe native clicks on named controls in the selected Chrome task window. Store reusable locators per web origin across profiles and tasks. A name request looks up the stored control, resolves it against the live document, and dispatches one click. After a layout change, an observed click on the rediscovered control updates the stored locator. Native coordinate and JavaScript input continue through the installed Browser Harness.

Use the public Hermes dispatcher with a temporary Hermes home for the comparison. On IANA, click Domains from About, start another task in a different Chrome profile, click Domains from Numbers, and check both the destination and the reported source. On ElevenLabs, use the existing signed-in test profile to open Voice Design with a native coordinate click. Stop at the editor. Check task-window cleanup after each scenario. A separate model-driven CLI run checks whether an ordinary request finds the feature.

## Stable 0.21.0 verification

Compared the installed experiment at `28f037420f770089260d5bfcf2326a3a3eeda127` with the 0.21.0 revision containing this record on macOS 27.2.1, Chrome 158.0.8127.38 and Hermes 0.23.5.

- Both revisions passed the same four-agent profile, interruption, reload and cleanup scenarios. The stable run used the public Hermes tool dispatcher. Six agents also passed on one shared profile and split between two profiles, while an independent window stayed open.
- The experiment replaced the native tool registration and rejected the native coordinate click on the real ElevenLabs voice creation screen. Stable kept the native handler and schema, opened the Voice Design editor with the same click and closed its task window. The check ended before generation.
- The initial stable candidate opened a second window for a native new tab. After the tab placement fix the same test retained one window and the same document across native idle eviction. Explicit retention, resume and close passed in a separate real-site test.
- The W3C validator received a throwaway file, the Python documentation field accepted input, an RFC scrolled and a PyPI download matched its published checksum. A Unicode multiline textarea preserved its line breaks using native `type_text` on a focused field. Native `fill_input` on that field omitted the line breaks in this environment.
- The 236 unit tests and Hermes plugin validator passed. The real Chrome run verified the installed Browser Harness Python files against their package hashes. Remote Windows was covered by local routing, transport and cleanup tests; a physical Windows desktop was unavailable.
