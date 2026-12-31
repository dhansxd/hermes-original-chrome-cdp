# Original Chrome for Hermes

Use your existing signed-in Chrome profile with Hermes Main. This development branch keeps the Site Extensions provider `original-chrome-default`. See the [PRD 1.3.1 contract](docs/prd-1.3/CONTRACT.md) for requirements and [candidate evidence](docs/prd-1.3/VERIFICATION.md) for what has actually been tested.

## Which tool controls the page?

| `execution_mode` | Page actions | Guide |
|---|---|---|
| `native` (current default) | Hermes `browser_exec`, with the installed host's capabilities | [Native skill](skills/chrome-profiles/SKILL.md) |
| `independent` | `original_chrome` → upstream Browser Use CLI → Site Extensions relay → original Chrome | [Independent skill](skills/independent/chrome-profiles.md) |

One writer controls a target. Do not switch executors on failure. In independent mode, a site without a package still has CLI/DOM access. Dyra can learn and repair controls and automations from verified use, without overwriting package sources. Disabling or deleting them requires prior approval.

**Independent engine.** In the selected Hermes profile, `hermes original-chrome-engine install` uses the bundled wheels manifest for first setup only. Use `hermes original-chrome-engine status` to check the active version. Run `hermes original-chrome-engine update` for the latest official Browser Use release or append an exact version. Only this explicit update resolves upstream dependencies. The runtime stores its own verified manifest. `rebuild` repairs the selected release; `rollback` restores a verified prior runtime. Neither operation requires editing the plugin, updating Hermes or reinstalling site packages.

**Telegram design.** [Kredensial](docs/CREDENTIAL-ENTRY.md) handles private input and display, including standalone secrets. Live Browser is a separate optional Mini App for agent-owned task pages only. They have independent network settings. Neither is required for ordinary browsing. These are requirements, not a release announcement.

[Earlier task results](docs/prd-1.3/STATUS.md) · [Test boundaries](docs/prd-1.3/TESTING.md) · [Release on hold](docs/prd-1.3/G5.md)

## Native compatibility reference

The remaining setup, task and verification examples describe the stable provider or the indicated historical branch. They are not independent-mode instructions or permission to install in a daily profile.

The following instructions apply when `execution_mode` is `native`.
The stable plugin supplies device and profile selection, connection to Chrome, and
isolated task windows. Hermes registers and runs its own `browser_exec` tool.
Use the helpers described by the installed Hermes version for all page interactions.

See the [setup tutorial](docs/TUTORIAL.md) and the [stable provider contract](PLAN.md).
On `codex/chrome-site-extensions`, Hermes can [create, update and remove a site package](docs/TUTORIAL.md#try-a-complete-package-lifecycle) independently of the provider. Ask Hermes to map the controls you want. Ordinary browsing leaves those mappings unchanged.

A package can offer [named controls](docs/TUTORIAL.md#use-named-controls), [code-only jobs](docs/TUTORIAL.md#run-an-extension-without-a-model) and [optional model steps](docs/TUTORIAL.md#use-a-model-for-one-step). Hermes manages schedules. Installing a package starts no jobs. The provider works with an empty catalog.

The [social test extension](tests/fixtures/sites/sosial/manifest.json) supplies [requests and DM replies](docs/TUTORIAL.md#simulate-request-acceptance-and-dm-replies) and [comments and scheduled posts](docs/TUTORIAL.md#simulate-comment-replies-and-scheduled-posts) on synthetic loopback pages only. It requires a scheduled native session. The separate `no_agent` launcher has no verified scheduled instant. No examples are enabled by default. See the [F7 results](docs/superpowers/plans/2026-12-16-site-extension-host.md#hasil-uji-f7). The [earlier button catalog](https://github.com/dhansxd/hermes-original-chrome-cdp/tree/restore-native-browser) is a historical reference.

An upgrade to stable leaves existing experimental data on disk. Stable does not load it.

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

The command above installs the default branch. For the macOS sign-in
features in 0.22.0, use the full 40-character commit SHA from
[`codex/chrome-login-verification`](https://github.com/dhansxd/hermes-original-chrome-cdp/commits/codex/chrome-login-verification)
with `hermes plugins install --ref`. For an existing pinned installation,
follow the [update steps](docs/TUTORIAL.md#update).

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
{"session": "research", "code": "# Opening a page in the selected profile\ngoto_url('https://example.com')\nwait_for_load()\nprint(page_info())"}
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
after cleanup succeeds.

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

## Keep a window available across turns

This section describes native retention. For independent work, see [ownership and continuity](docs/prd-1.3/CONTRACT.md#chrome-ownership-and-continuity).

Only when the user asks to leave the window open, call `chrome_profiles`
with `{"action":"keep_window"}` and the current browser `session`.
An unfinished form or verification does not change normal cleanup.
In the same Hermes conversation, `{"action":"list_windows"}` shows
the kept windows. Pass the same explicit session name to `browser_exec` to continue
in its window. If several kept windows share a name, select the listed session ID.
Selecting the same profile again with the same explicit session name continues
in the kept window. The ID also works directly. Use `{"action":"close_window"}`
with the ID to close all its owned pages, including popups. That ID then
expires. Opening the same name again gives the new window its own ID.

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
   turns and reloaded providers receive new names.
6. Session-finalization hooks close owned targets, their CDP supervisor, and the
   relay. Hermes manages its native driver processes and session cache through
   its own lifecycle. Other agents and pre-existing manual pages retain ownership.

Startup covers Chrome stopped, running without windows, and running with existing
windows. Production sessions use the original Chrome application and its Dock entry.
The explicit profile-directory launch selects the requested profile directly.

Each session opens one initial window. After consent and profile verification,
the relay hands that same blank page to the native driver's first bootstrap
request. Ordinary new tabs open from the task’s page, usually in the same
window. If Chrome opens a separate window for a tab or a site popup, the
owned child stays with its task. Keep, resume and cleanup use that ownership.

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

Existing sign-ins stay in the selected local Chrome profile. Hermes uses its
native `browser_exec` for web forms and, when available, `browser_vault` for
supported saved logins and verification codes in the task's tab. Hermes handles
the code prompt or generates a TOTP from a saved authenticator key. For an
authenticator code, use `browser_vault` action `enter_code` with the matching
login handle even if Chrome filled the password. For a code sent by email
or SMS, omit the handle so Hermes asks for that specific code. Check whether
the page submitted it automatically.

Use `fill` for sign-in and `fill_registration` for sign-up when available.
On the custom Hermes build you can send an account in the configured Telegram
Home DM, then name the site and action in a later message in the same topic.
Hermes provides a temporary handle for that task and checks the site before
filling the form. The Chrome provider does not save a copy. Save a login in
Hermes Vault explicitly if you want to reuse it across sessions.
See [credential entry](docs/CREDENTIAL-ENTRY.md) for the tested paths.

The [CAPTCHA check](docs/TUTORIAL.md#check-a-captcha-or-mac-prompt) runs on demand
inside native `browser_exec`. It inspects visible widget containers, checkbox
labels and outer frames on the initiating tab. Click an available start control once,
then check the page. The agent solves interactive challenges itself in the task tab
through native `browser_exec` — including the challenge frame and response field —
and do not hand the puzzle to the user. Verify the expected account on the
resulting page before reporting a successful login.

### Native sign-in prompts on macOS

This branch adds `auth_prompt` to `chrome_profiles` for native account choices
outside the web page. It runs only on request. Use the same session and pass the
initiating tab's `targetId` as `target`. Omit both `account` and `choice` to
inspect the prompt without clicking. The returned `choices` follow the order
of the account rows. Each has a masked hint, a `password_manager`, a
`credential_type` (`password`, `passkey` or `null` when unknown) and a `choice`
reference. A mixed list reports `kind=saved_account`. The agent picks the requested row and
passes its `choice` back. For example, the last row can be selected without
knowing the email. A known email or username still works directly via `account`.

When a saved-login picker is missing, inspect with `focus=true` to bring the
task's login tab forward. If the picker is still absent, click the empty sign-in
field through `browser_exec` and inspect again before typing. Ordinary inspection
preserves foreground focus.

When the user requests a particular manager, pass `password_manager` on each
tab-specific call, including confirmation. Apple Passwords and Google
Password Manager retain the IDs `apple_passwords` and `google_password_manager`.
Other sources use the full name shown after a password or passkey marker,
such as `Example Manager` in `Passkey • Example Manager`. Matching ignores
letter case. Omit the filter when no manager was requested.
If the requested manager cannot be matched to the displayed choice,
`provider_unavailable` leaves the prompt untouched.
Chrome autofill rows labeled “Password for …” or “Sandi untuk …” identify
saved Chrome passwords. Other rows keep their own provider labels, even
when the same account also has a passkey. A change in source, credential type
or displayed sign-in domain invalidates the old choice. Inspect the current
options again if the picker changes. The `choice_pressed` result reports the
selected `credential_type`.
The picker reports `step=select`. If a passkey sign-in sheet appears, inspect
the same target again. Match the confirmation's `account_ref` to the value
in `choice_pressed`. This opaque reference compares exact account identifiers
on the same tab and host during the current plugin process. Two accounts can
have the same masked hint. For `step=confirm`, pass the confirmation's own
`choice` or the matching `account` to press Continue when the named site
matches the current host or a parent domain.
The confirmation can also appear directly. Each call acts on one prompt.

The plugin can act only when Chrome exposes the picker under the owning window
through macOS Accessibility. It recognizes English and Indonesian credential
markers. A manager that does not supply a recognizable source label cannot
be selected by name through this picker. Inline page controls
still use the native Hermes browser. An unlinked window or an ambiguous
choice needs the user. The plugin does not store credentials or return full
account identifiers. After a selection, verify sign-in in the same tab.

When macOS attaches a secure verification sheet to the current passkey
confirmation, `auth_prompt` with the original `target` reports
`state=user_action_required`, `kind=device_verification` and `scope=tab`.
Recheck that target in the same turn. Before asking for help or waiting,
check the current request, the original page and any verification input
already authorized for this task. A Keychain service name in conversation
history does not by itself authorize its use. After verification clears,
check the page and continue the task.

During sign-in, `auth_prompt` also checks for a separate macOS verification dialog.
A tab result can include a separate `chrome_prompt` with
`kind=device_verification` and `scope=chrome`, even on `no_prompt` or
`choice_pressed`. The tab result still describes that tab. Another window
may have triggered the system dialog. A blocked tab inspection can still
return `user_action_required` with the same kind and scope.

To inspect only the system dialog in a live local task session, call
`{"action":"auth_prompt","session":"work"}` using your session name. This
reads the current macOS UI without contacting Chrome or changing focus.
It reports `visible` or `no_prompt` at Chrome scope. This check cannot see
the sheet inside a tab's passkey confirmation. An unavailable check
returns an error. The plugin looks for a supported English or Indonesian
request naming Google Chrome together with a secure field or a Touch ID
instruction in the same system dialog. Ordinary browsing runs no such checks.

If a native prompt may appear late, inspect with `wait_for_prompt=true`.
This watches for its arrival for up to five seconds. Include the original
`target` for a tab prompt. Omit it and the manager for a separate system
dialog. This option cannot be combined with actions, verification inputs
or another wait. A Touch ID instruction without a secure field reports
`method=touch_id` in a matching passkey sheet or SecurityAgent dialog.
The user completes that step on the Mac. The plugin leaves the controls alone.

For recognized English or Indonesian wording, `request=password_autofill`
means Chrome is asking to fill a password. Match it to the current task.
The same field can appear inside `chrome_prompt` or on a blocked inspection.
A missing `request` gives no information about the purpose.
For `request=password_display`, SecurityAgent is asking to reveal a saved
password. Leave it hidden and continue on the sign-in form when usable.
A verification action reports `user_action_required` without looking up or
entering a Mac password. Other prompts can return that state too.
This dialog also counts when checking for multiple Chrome requests.

Use `wait_for_verification=true` in the same turn only while verification
is in progress and no other step is available. For a separate system dialog use
`{"action":"auth_prompt","session":"work","wait_for_verification":true}`.
For a passkey sheet include the original `target` and any requested manager.
The plugin checks the requested scope every half second with a 10-second
polling budget. A change in request or verification method returns immediately
for reassessment. It uses the previous inspection time to decide whether
another check can finish. If the budget expires mid-read, the result is
unknown. Recheck the original page while still owned without repeating
the prior action. Reassess after each wait. If personal input is still needed,
report the remaining step. A focus or selection request runs once. After dismissal, verify
the account on the original page, since the user may have cancelled.

Verification actions accept a user-supplied Keychain service name
(`verification_keychain`) or a value supplied for this task
(`verification_secret`). Omit `account`, `choice`, `focus` and
`wait_for_verification` for that action. A request with a `target` stays
on that tab. If the tab starts empty, the plugin watches the original
document for up to five seconds. A newly observed verification sheet
returns `user_action_required` without applying the earlier credential.
`no_prompt` refers only to the requested scope.

After a press, `verification_submitted` means the prompt closed.
`verification_pending` means closure could not be confirmed. In either
case check the original page before doing anything else. A separate
ambiguous system observation cannot undo or replace a tab selection.

For a nested passkey sheet, Chrome must own the dialog and confirmation
button. A requested manager must match a single displayed source, including
on a recheck. A missing, conflicting or different source returns
`provider_unavailable` before any credential lookup. The secure field may
belong to Chrome or to Apple's signed AuthenticationServices helper.
The plugin checks both controls before looking up the password. Before
writing and again before pressing, it rechecks their owners and the
account, site and source shown on the passkey sheet. A change cancels
the pending action. It never redirects the password to the focused application.

The system dialog identifies Chrome without identifying the requesting tab.
Inspection remains available when multiple sessions share this provider.
The provider declines a system action while another session owns a window
or the system inspection is ambiguous or incomplete. This check cannot
identify manual windows or tasks in another Hermes process. A separate
`chrome_prompt` alone never authorizes a tab action.

If the user asks to keep the window, pass the same `session` and `target` to
`keep_window`. Only an owned page can be retained as the target, even while
Chrome cannot list pages. Both `keep_window` and `list_windows` return the
explicitly requested tab ID as `target` alongside the session ID.
Browser Harness can still be attached
to the last tab used. Resume that session in `browser_exec`, find the
original `targetId` in `list_tabs()` and use `switch_tab(target)` before
checking the sign-in result. If the original tab closed, inspect the
remaining task tabs. The saved ID still identifies the original tab.
After resuming, only the current turn can use `auth_prompt` on that window.
Close the kept session when the task is done.

### Profile storage

The installation configuration consists of the browser backend and an existing
profile-directory name. Profile paths are resolved from the macOS user's home
directory at runtime.

Shared-profile cookies and website storage follow Chrome's normal behavior. Signing
out, changing account settings, or modifying shared website data can affect every
user of that same profile. Tab ownership governs the plugin's target routing.

The relay refuses browser-wide shutdown, browser-wide cookie/cache clearing, and
operations targeting another session's windows. It forwards native DOM, JavaScript,
input, screenshots, iframe, and shadow-DOM operations for owned targets.
Ordinary Browser Harness activation requests are acknowledged while Chrome keeps its current
foreground window. Native helpers select and operate on their owned CDP targets
in the background. Each agent owns its own window in the selected profile.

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
plugin's profile data, including checkpoints, artifacts and data from earlier versions.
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
| Chrome is showing a profile error | Resolve the warning in Chrome, then retry in the same session. When the plugin sees the English or Indonesian profile-open warning before startup, it sends no window request. |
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

Real-site regression checks use the native Hermes dispatcher in a temporary Hermes profile:

```sh
hermes --run-module unittest discover -s tests -p live_click_and_input.py
hermes --run-module unittest discover -s tests -p live_file_transfer.py
hermes --run-module unittest discover -s tests -p live_native_auth.py
hermes --run-module unittest discover -s tests -p live_verification.py
hermes --run-module unittest discover -s tests -p live_saved_login.py
```

## License

MIT, copyright 2026 dhansxd. The complete terms are in [LICENSE](LICENSE).
Hermes, Chrome, and Python dependencies retain their respective licenses.
