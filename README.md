# Original Chrome for Hermes

Use your installed, signed-in Google Chrome as the browser backend for Hermes Agent.
Choose **Original Chrome · CDP** in Hermes's Browser Automation picker, then use the
native `browser_exec` tool. Original Chrome supplies profile and window ownership
and mapped site controls. The [native harness contract](PLAN.md#akses-browser-harness-bawaan)
describes how native helpers and reusable site buttons work in the same task window.

Pass native browser helpers in `browser_exec.code` for ordinary browsing in the selected Chrome window.
For example, `goto_url("https://example.com"); wait_for_load(); print(page_info())` opens a page
and reads it. `click("Upload")` resolves a UI target. `upload_file("#video", "/absolute/demo.mp4")`
selects a file by its input even when the page contains several pickers. Normal form submission
and the final upload receipt are separate site events. Check the site for the requested outcome.

The code input supports Python loops and data processing alongside Browser Harness helpers.
Use `cdp("Page.getFrameTree")` to inspect the task's page and `js(expression, target_id=frame)`
to read an attached iframe. Chrome checks DOM expressions for side effects in the selected target.
File selection, keyboard
activation, tab ownership and named clicks share the implementations used by structured actions.
Use `browser_exec.site_control` for browser actions, visual continuation and existing structured callers.
Name the UI target for a click, for example `{"action":"click","params":{"target":"Model picker"}}`.
A visit registers the site in the catalog. A named click tries its verified
mapping on the current page. Chrome confirms the effect before the plugin
stores a new or repaired mapping. Other sessions, accounts and Chrome profiles
can reuse it on different pages of the same site. Use `list` for sites and
`describe` with the returned origin for button names. If a named click needs
visual input, continue it using the screenshot ID it returns.

If a click is dispatched before the page responds, read the result in the
same tab. The catalog can learn the click from a later control state change
or when the control disappears and the page shows fresh accessible feedback.
A submitted editor that clears its draft and disables its submit button is
also a verifiable change. A slow response preserves an existing verified button.
When an editor links to a detail page and that page links back to the same
editor, reading the newly saved field there can confirm the original click.
The field contents and verification links stay out of the catalog.
For a visual click on a named item, opening its detail
view in the same tab can confirm the click. A unique icon on that item can
identify it again when another item has a different title.
Closing the group that contained the clicked button and its companion controls
also provides evidence, including in editors with no accessible status message.
The catalog stores the UI change, not the message text. Check the actual
message to tell whether the site completed the requested task.

Use `upload` with an explicit file `path` or `paths` in the same session.
The plugin uses the page's unique file input or follows a named picker
`target` through the click path above. `file_selected` confirms selection.
Read the site's progress to verify the upload. The [site controls guide](skills/site-controls/SKILL.md#native-browser-actions)
lists scroll, keyboard, tab, iframe inspection, wait, event and screenshot
options.

Start with the [tutorial](docs/TUTORIAL.md) for a fresh installation or the [project plan](PLAN.md) for the catalog contract.

The plugin connects through Chrome DevTools Protocol (CDP). Each agent session gets
its own Chrome window and owned tabs in the selected existing profile. Saved website
sign-ins come from that Chrome profile. Separate agents can work alongside manual
browsing in the same Chrome application.

Use `chrome_profiles` to list current profiles, choose a profile for an agent's
named browser session, or change the default for new sessions. Several agents can
choose the same profile or different profiles, each with their own windows.

The [Windows setup guide](docs/WINDOWS.md) covers selecting the single Chrome
device used by the plugin. Windows connects through OpenSSH over LAN or Tailscale.

## Requirements

| Component | Requirement |
| --- | --- |
| Operating system | macOS with an active, logged-in graphical desktop |
| Browser | Google Chrome installed at `/Applications/Google Chrome.app` |
| Chrome profile | An existing profile belonging to the current macOS user |
| Debugging | Chrome's remote-debugging setting enabled |
| macOS permissions | Accessibility access for the application running Hermes |
| Hermes | BrowserProvider support, the Browser Automation picker, and `pre_tool_call` argument modification |
| Toolsets | Native Browser Automation and Terminal enabled for the intended Hermes surface |

The plugin declares `psutil>=5.9,<8` and `websockets>=15,<17` for macOS. Hermes
manages these Python dependencies during installation and enablement. The platform
markers keep its universal dependency resolver from applying this plugin's package
ranges to Hermes's Android or other operating-system environments.

The 0.12 series was verified with Hermes v0.23.2 on macOS. The plugin registers
the Chrome provider through the public Hermes API and manages Chrome startup,
consent, the CDP relay, and owned windows. Hermes manages its native browser
driver and session cache. [Hermes public plugin API](https://hermes-agent.nousresearch.com/docs/developer-guide/plugins/public-api)

## Install

Prepare Chrome once using the profile you want Hermes to use.

1. In Google Chrome, open `chrome://inspect/#remote-debugging`.
2. Under **Remote debugging**, check **Allow remote debugging for this browser
   instance**.
3. In macOS **System Settings → Privacy & Security → Accessibility**, allow the
   application that launches Hermes. For example, this can be Terminal, your IDE,
   or the Hermes application, depending on how Hermes runs.

Chrome remembers the checkbox after you quit and reopen it. Leave it checked so
Hermes can start Chrome on the next browser request. The plugin handles Chrome's
separate connection dialog during startup. See the
[detailed Chrome setup](docs/TUTORIAL.md#enable-chrome-remote-debugging-once).

Install from the public GitHub repository and enable it through Hermes.

```sh
hermes plugins install https://github.com/dhansxd/hermes-original-chrome-cdp
hermes plugins enable original-chrome-default
hermes tools
```

For a reproducible install, pass the full commit SHA from a
[GitHub release](https://github.com/dhansxd/hermes-original-chrome-cdp/releases)
to `hermes plugins install --ref`.

Approve the declared `tools.override` capability during enablement to use
Original Chrome through `browser_exec.site_control`. To grant it later, use
`hermes plugins enable original-chrome-default --allow-tool-override`.

Review the source and dependency prompts that Hermes displays. In Browser Automation,
select **Original Chrome · CDP**. Enable the native Browser Automation and Terminal
toolsets on the surface where you will use the agent.

**Manual browser selection.** After enabling the plugin, select **Original Chrome · CDP** in
`hermes tools → Browser Automation`. Hermes saves that choice for subsequent sessions. Before
disabling or removing the plugin, restore the profile's previous browser settings manually.
[Hermes browser provider guide](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/developer-guide/browser-provider-plugin.md)

## Configure

Merge the following settings into the active Hermes profile's `config.yaml`. The
normal default location is `~/.hermes/config.yaml`. Preserve your existing
configuration sections when editing it.

```yaml
browser:
  cloud_provider: original-chrome-default
  auto_local_for_private_urls: false
  use_real_profile: false

plugins:
  entries:
    original-chrome-default:
      settings:
        profile_directory: Default
```

The enable command manages `plugins.enabled`. The provider reads the default
`profile_directory` from its own plugin settings. `Default`, `Profile 1`, and
`Profile 2` are examples of Chrome directory IDs. `chrome_profiles` reads their
current IDs and display names from Chrome metadata. The final component of
**Profile Path** in `chrome://version` also identifies the directory.

| Setting | Purpose |
| --- | --- |
| `browser.cloud_provider` | Selects this registered browser provider |
| `browser.auto_local_for_private_urls: false` | Keeps Hermes's private-URL sidecar from choosing another browser backend |
| `browser.use_real_profile: false` | Leaves profile attachment to this provider |
| `plugins.entries.original-chrome-default.settings.profile_directory` | Default existing Chrome profile for new sessions |

Clear competing `browser.cdp_url`, `BROWSER_CDP_URL`, `BU_CDP_URL`, and `BU_CDP_WS`
overrides when selecting this provider. Hermes's normal private-URL permissions
continue to govern localhost and private-network navigation.

After changing settings, apply Hermes's reload or restart action for the affected
process if it reports one. The selected profile takes effect for new browser sessions.

## Select profiles per agent

The plugin provides `chrome_profiles` alongside native `browser_exec`. Its tool
schema supplies profile guidance directly to the agent. These are example tool
arguments.

```json
{"action": "list"}
```

Choose a directory ID from the returned list and select it for a named session.

```json
{"action": "select", "profile": "Profile 2", "session": "research"}
```

Use the same session alias in `browser_exec`.

```json
{"session": "research", "code": "# Opening a page in the selected profile\nnew_tab('https://example.com')\nprint(page_info())"}
```

Each agent has its own session namespace and windows, including when agents use
the same alias and the same profile. An agent can use several named sessions with
different profiles. Selection uses the original Chrome profile directly.

For a shared profile, set the saved default for new agent sessions, or have each
agent select the same returned profile ID. For different profiles, give each agent
its intended ID and have it select that profile for its own named session.

To switch an existing named session, call `select` again with the destination
profile. The plugin closes that session's previous owned browser resources and
assigns a fresh native connection name. Its next `browser_exec` opens the selected
profile. Repeating the current selection reuses its connection. The calling task's
normal finalization releases the selection together with its browser resources.

To persist a default for future sessions, use the following arguments.

```json
{"action": "set_default", "profile": "Default"}
```

Each active session uses its own selected profile. A fresh named session uses the
current default when it first browses. Explicit selection takes precedence for
that session. Default changes use Hermes's public plugin settings writer.

Profile creation and removal are handled by Chrome's profile management. The
plugin refreshes inventory for each list and selection, reflecting additions,
removals and display-name changes. A removed or replaced profile produces a
selection diagnostic so the caller can choose an available profile from the fresh
inventory.

Saving a `fixed` rule binds it to the current profile directory. If Chrome
replaces that directory, select the intended profile and save the rule again.
Older rules still use their saved directory ID. Re-save them to bind the
directory identity. Changes that switch an active browser session are saved
after cleanup succeeds. Changes deferred by an in-progress site operation
report that they apply to future browsing.

## First use

Ask Hermes to perform a small browsing task.

> Open https://example.com with browser_exec and report the page title.

Chrome may show its debugging-consent dialog. The plugin verifies the dialog and
connection identity, waits for stable geometry, and uses an Accessibility `AXPress`
to approve that exact dialog. Normal website interaction uses CDP.
Automatic dialog matching currently recognizes English and Indonesian Chrome
debugging dialogs. Compatibility with other Chrome UI languages needs verification.

To verify an existing website login, ask Hermes to open a site you already use in
the selected profile and report whether the expected signed-in interface is visible.
Keep any page content or screenshots produced during that check local.

The [step-by-step tutorial](docs/TUTORIAL.md) covers installation checks, profile
changes, parallel sessions, updates, and switching back to the built-in browser.

## Back up and share the button catalog

[Download the public catalog JSON](catalogs/original-chrome-buttons.json)
from the repository using **Download raw file**. Use the same command to
import that file or restore a catalog from another Hermes installation.

```sh
python3 ~/.hermes/plugins/original-chrome-default/catalog_transfer.py export ~/chrome-buttons.json
python3 ~/.hermes/plugins/original-chrome-default/catalog_transfer.py import ~/chrome-buttons.json
```

Add `--origin https://www.iana.org` to export one site. Repeat `--origin`
to export several sites. Use `--profile NAME` to select a Hermes profile.
The export creates a new file containing the supplied and learned buttons. Removed sites are excluded. Button labels are included. Review the file
before sharing it. Chrome profiles, cookies, account metadata, form values
and private page URLs are outside the catalog format.

Import preserves mappings the destination already has. New mappings are
used automatically by named clicks after matching the current page. The
same catalog serves concurrent tasks, each in its own Chrome window.

## Keep a window available across turns

After the requested page or action is ready, use `{"action":"keep_window"}` in
`browser_exec.site_control` with the current browser `session`.
Use it for a request to keep a window open or a task that clearly needs to remain
available. In the same Hermes conversation, `{"action":"list_windows"}` shows
the kept windows. Pass the listed session ID to `browser_exec` to continue in that
window, or use `{"action":"close_window"}` with that ID to close it.

The window stays available across turns while the Hermes process and its
Chrome connection are running. Ending the conversation or unloading the plugin
releases its kept windows.

## How sessions work

1. Hermes calls this plugin's registered `BrowserProvider` through its native tool.
2. The provider exposes a loopback-only CDP relay for that session.
3. On first use, it opens a uniquely identified startup tab directly in the requested
   original Chrome profile and verifies the resulting Chrome process and profile path.
4. The relay presents that session's owned tabs and opener-linked popups to the driver.
5. Provider-instance, task, conversation, and turn identities namespace native named
   sessions, so agents can independently use the same session alias. Replacement
   turns and reloaded providers receive new names. Pending extension operations
   reuse their owned session when continued in the same conversation.
6. Session-finalization hooks close owned targets, their CDP supervisor, and the
   relay. Hermes manages its native driver processes and session cache through
   its own lifecycle. Other agents and pre-existing manual pages retain ownership.

Startup covers Chrome stopped, running without windows, and running with existing
windows. Production sessions use the original Chrome application and its Dock entry.
The explicit profile-directory launch selects the requested profile directly.

Each session opens one initial window. After consent and profile verification,
the relay hands that same blank page to the native driver's first bootstrap
request. The handoff is consumed once. Later target requests create additional
owned windows according to the existing session ownership rules.

For running Chrome, the plugin forwards explicit profile/window arguments through
Chrome's local ProcessSingleton socket after checking the connected process ID,
process creation time, and IPC nonce. Cold startup uses normal macOS LaunchServices.
The original application owns the agent windows and uses its existing Dock entry.
Subsequent browsing uses CDP. The startup message follows Chromium's implementation.
[Chromium ProcessSingleton source](https://github.com/chromium/chromium/blob/main/chrome/browser/process_singleton_posix.cc)

Chrome can reject creation through a persistent profile's context ID after another
profile becomes last-used. On that specific pre-creation refusal, the relay uses
the same verified singleton to open an owned window in the explicitly selected
profile, then resumes CDP operations. The session's unique startup page identifies
the new window and retains it for cleanup if creation is interrupted.
[Chromium browser-context resolution](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/chrome/browser/devtools/devtools_browser_context_manager.cc)

Authentication comes from each user's local Chrome profile. The installation
configuration consists of the browser backend and an existing profile-directory
name. Profile paths are resolved from the macOS user's home directory at runtime.

Shared-profile cookies and website storage follow Chrome's normal behavior. Signing
out, changing account settings, or modifying shared website data can affect every
user of that same profile. Tab ownership governs the plugin's target routing.

The relay refuses browser-wide shutdown, browser-wide cookie/cache clearing, and
operations targeting another session's windows. It forwards native DOM, JavaScript,
input, screenshots, iframe, and shadow-DOM operations for owned targets.
CDP window-activation requests are acknowledged while Chrome keeps its current
foreground window. Native helpers select and operate on their owned CDP targets
in the background. New targets use separate agent-owned windows in the selected
profile.

For keyboard events, the relay omits a mirrored native keycode when the helper
copies the Windows keycode into the macOS-native field. DOM key/code, modifiers,
text and editor commands retain their values. Explicit distinct native keycodes
are forwarded. This avoids Cocoa menu fallback for that malformed encoding.
[Chromium keyboard dispatch](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/content/browser/devtools/protocol/input_handler.cc)

## Update and lifecycle

```sh
hermes plugins update original-chrome-default
hermes plugins list
```

The update command advances a tracked Git install. For an install pinned
with `--ref`, use the [pinned-update instructions](docs/TUTORIAL.md#update).
Apply any activation or dependency-environment action reported by your Hermes build.

Hermes keeps its browser selection when a plugin is disabled or removed. Restore
your previous browser settings before either operation. Use the browser picker
for an explicit provider or `hermes config unset browser.cloud_provider` to
restore automatic selection if the key was originally absent. See the
[switch-back instructions](docs/TUTORIAL.md#switch-back-disable-and-uninstall).

```sh
hermes plugins disable original-chrome-default
```

To enable it again, use the following command and select **Original Chrome · CDP**
in the browser picker.

```sh
hermes plugins enable original-chrome-default
hermes tools
```

For a **full uninstall**, finish active browser tasks, restore the previous
browser settings, and disable the plugin as above. Run the included cleanup
command for the selected profile:

```sh
config=$(hermes config path)
python3 "$(dirname "$config")/plugins/original-chrome-default/package_lifecycle.py" uninstall
```

The command uses the official `hermes plugins remove` and deletes this
plugin's profile data, including learned controls, checkpoints and artifacts.
For the last installation on the Mac, append `--last-installation` to also
delete its shared coordination cache. Close Hermes processes that still have
the plugin loaded before purging. The [uninstall guide](docs/TUTORIAL.md#switch-back-disable-and-uninstall)
covers named profiles and the upstream source-only removal option.

Unload closes admission before collecting sessions for cleanup. A late native call
to a retired provider receives a failing CDP endpoint, which keeps it on the CDP
error path. Failed cleanup retains exact session ownership for another attempt and
an in-process exit callback. That recovery state lasts for the lifetime of the
Hermes process. If the process ends before cleanup succeeds, owned tabs may remain.

Hermes Stop events identify their route through `session_key`. The provider records
that task-local route during each browser call and closes the matching browser names
when Stop arrives. Finalized native names lose admission, and replacement turns use
different names to keep delayed calls scoped to their original turn.

For ordinary browsing, a disconnected Chrome session first reports the interruption
and retires its exact native name once cleanup is confirmed. A subsequent
`browser_exec` call can open a new window in the selected profile. Check the
site state after an interrupted click or submission before issuing it again.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Provider absent from the picker | Confirm macOS, the Chrome application path, plugin enablement, and Hermes BrowserProvider compatibility |
| Accessibility error | Grant access to the application that actually runs Hermes and apply the process restart macOS requests |
| Remote-debugging error | [Check the Remote debugging checkbox](docs/TUTORIAL.md#enable-chrome-remote-debugging-once) in your installed Chrome, then retry in Hermes |
| Selected profile missing | Create or open that profile in Chrome, then verify its directory in `chrome://version` |
| Browser/profile override conflict | Review the competing CDP override settings listed above |
| Private URL rejected | Review Hermes's normal private-URL permission setting for the intended destination |
| Plugin configured after removal | Restore the previous browser settings and apply the reported reload |
| Cleanup unconfirmed | Inspect the identified session before retrying cleanup, preserving other agents' and manual tabs |
| Chrome disconnected while browsing | Wait for the previous session to be retired, then call `browser_exec` again to open a new window |

Chrome or an operating-system permission can reject a connection. Report a failing
case with plugin, Hermes, Chrome, and macOS versions, the startup state, and a
redacted error. Keep credentials, browser data, page contents, and unredacted logs
out of issue reports.

## Development and verification

From a checkout of this repository, use the Hermes Python environment.

```sh
hermes --run-module unittest discover -s tests -p 'test_*.py'
```

The Hermes v0.23.2 catalog validator flags the declared `browser_exec` override
as a built-in tool name collision. The public Git URL installation uses Hermes's
standard plugin commands and the explicit `tools.override` grant.

The real-site checks exercise saved clicks on IANA in two Chrome profiles, upload to the W3C validator, scroll an RFC, type in Python’s documentation search, and verify a PyPI download by SHA-256.

```sh
hermes --run-module unittest discover -s tests -p live_catalog_transfer.py
hermes --run-module unittest discover -s tests -p live_file_transfer.py
```

## License

MIT, copyright 2026 dhansxd. The complete terms are in [LICENSE](LICENSE).
Hermes, Chrome, and Python dependencies retain their respective licenses.
