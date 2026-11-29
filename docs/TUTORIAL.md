# Tutorial

This walkthrough connects Hermes's native browser tools to your original Google
Chrome profile on macOS. It uses your own local Chrome installation and sign-ins.
For Chrome on a second device, see [Windows setup](WINDOWS.md).

Use `browser_exec` for both ordinary browsing and site controls. Pass each
request below as JSON text in its `site_control` parameter. Pass the same
session to subsequent browser calls. See the [native harness contract](../PLAN.md#akses-browser-harness-bawaan)
for current helper availability and the planned native request path.

## Prepare Chrome and macOS

1. Install Hermes Agent and Google Chrome. Confirm Chrome is available at
   `/Applications/Google Chrome.app`.
2. Open the Chrome profile you want to use. Visit `chrome://version` and look at
   **Profile Path**. Note its final component, for example `Default` or `Profile 2`.
3. [Enable Chrome remote debugging once](#enable-chrome-remote-debugging-once).
4. Open **System Settings → Privacy & Security → Accessibility**. Grant access to
   the application that runs Hermes. Follow any restart request from macOS.

The Accessibility permission belongs to the launching application or process. A
Terminal-launched Hermes session and an IDE-launched session can have different
permission identities.

### Enable Chrome remote debugging once

1. Paste `chrome://inspect/#remote-debugging` into the address bar in Google
   Chrome and press **Enter**.
2. Under **Remote debugging**, check **Allow remote debugging for this browser
   instance**.
3. Leave the checkbox enabled. You can quit Chrome completely after setup.

Chrome stores the checkbox across normal quits and restarts. If you reset Chrome
or turn the checkbox off, enable it again before using this provider. On a browser
request, the plugin opens Chrome in the selected profile when needed and handles
Chrome's separate **Allow remote debugging?** connection dialog when it appears.

## Install the provider

Run the following commands in the environment where you use Hermes.

```sh
hermes plugins install https://github.com/dhansxd/hermes-original-chrome-cdp
hermes plugins enable original-chrome-default
hermes plugins list
```

During enablement, grant the declared Hermes capability `tools.override` to use
Original Chrome through `browser_exec.site_control`. To review the grant later, use
`hermes plugins enable original-chrome-default --allow-tool-override`.

Hermes displays source-scan and dependency information during installation or
enablement. Review the findings for the revision being installed. The declared
Python dependencies are `psutil` and `websockets`.

Open the native configuration picker.

```sh
hermes tools
```

Enable Browser Automation and Terminal on the intended Hermes surface, then select
**Original Chrome · CDP** as the browser backend.

## Apply the provider settings

Open the active Hermes profile's `config.yaml`, normally `~/.hermes/config.yaml`
for the default profile. Merge these keys into the existing sections.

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

Use the Chrome directory recorded earlier. The plugin enable command manages the
enabled-plugin list. Preserve other plugin entries and browser settings you need.

Review existing direct-CDP settings. Clear `browser.cdp_url`, `BROWSER_CDP_URL`,
`BU_CDP_URL`, and `BU_CDP_WS` when choosing this backend, so the selected provider
can own the browser connection. Apply the supported reload or restart action that
your Hermes version reports for configuration or dependency changes.

## Run a first browsing task

Start or return to a Hermes chat and send the following request.

> Use browser_exec to open https://example.com and report its title.

The first CDP connection can activate Chrome briefly for its debugging permission
dialog. The plugin checks the exact Chrome process, dialog, and socket before
performing the Accessibility press.

The task should use a new agent-owned Chrome window in the chosen profile. Chrome
can initially be stopped, running without windows, or already have windows open.
At task finalization, the plugin closes the targets it owns.

For a sign-in check, ask Hermes to open a website that you already use in that
profile and describe the signed-in state. This verifies the login stored by Chrome.
Review any screenshots or page excerpts locally before sharing them.

## Use another Chrome profile

Ask Hermes to list the current Chrome profiles with `chrome_profiles`. The result
contains each directory ID and display name. Profile additions, removals and name
changes are reflected on the next read.

Use this tool with the following arguments to select a profile for a named session.

```json
{"action": "select", "profile": "Profile 2", "session": "research"}
```

Run the browsing work through `browser_exec` with `session` set to `research`.
Several agents can use the same alias and profile with separate owned windows.
The same agent can also choose another profile for another named session.

To share one profile across several agents, give each agent the same current
directory ID and have each call `select` for its own session. To use different
profiles, assign the intended directory ID to each agent and use the same flow.

Call `select` with a different profile and the same alias to switch that session.
The previous owned connection is cleaned up and the next browser call opens the
destination profile directly. Returning to an earlier profile gets a fresh
connection. Repeating the current choice preserves the active connection.

For example, ask Hermes the following.

> List my Chrome profiles, select Profile 2 for the research browser session, then
> open example.com in that session and report its title.

To change the saved default for future sessions, use `chrome_profiles` with the
following arguments, choosing a directory ID from your actual inventory.

```json
{"action": "set_default", "profile": "Profile 2"}
```

The default is stored in `plugins.entries.original-chrome-default.settings.profile_directory`.
Each active session keeps its own choice. A new named session uses the current
default when it first browses. Separate Hermes profile homes have their own plugin
settings. A profile removed from Chrome can be replaced by selecting an available
profile from the refreshed inventory.

To move several active agents to one profile, have each agent call `select` with
the shared destination ID. Refresh `list` when a profile is added, removed or
renamed, or when selection reports that a profile is unavailable or replaced.
Chrome's profile management handles profile creation and removal.

## Check parallel browsing

1. Keep a manual Chrome tab open with a page you can recognize.
2. In two distinct Hermes agent tasks, ask each agent to open a different page with
   `browser_exec`. Both agents may use the same native session alias.
3. Confirm each task has its own window and page.
4. Finish one task and verify that the other task and the manual tab remain usable.

Repeat with agents assigned to different Chrome profiles. Change the default while
they are active, then create a new named session and check its chosen profile.

Hermes task and conversation identities separate the native session names. The
relay routes each session to its owned tabs and opener-linked popups. Within the
same Chrome profile, cookies and website storage remain shared. Signing out of a
site can therefore affect the other agent and manual browsing on that profile.

## Automatically learned controls on Mac

Use a named click on the current page:

```json
{"action":"click","params":{"target":"Show details"}}
```

The plugin checks the site’s catalog first, then falls back to DOM
and screenshot as needed. When a screenshot ID is returned, continue the same
click with its target, ID, and a point expressed as fractions of the image
width and height. Inspect an uncertain result before repeating a dispatched
click. The catalog reuses controls once Chrome confirms a navigation or UI
state change in the owned tab. Other tasks can reuse a saved control while
the first task is still running. To share or restore the saved buttons,
use the [catalog transfer commands](../README.md#back-up-and-share-the-button-catalog).

## Keep a window across turns

Ask Hermes to leave the Chrome window open when you want to return to the page.

> Open https://example.com, tell me its title, and leave the Chrome window open.

In the same Hermes conversation, ask Hermes to continue in that window or close
it. Hermes uses `keep_window`, `list_windows`, and `close_window` through
`browser_exec.site_control`. Use the returned session ID to resume or close
the exact window. The window remains available while the Hermes process and
Chrome connection are running.

## Update

Use the official update command for a tracked Git installation.

```sh
hermes plugins update original-chrome-default
hermes plugins list
```

An installation pinned with `--ref` stays on that commit. To advance it,
reinstall from the same Git URL with `--force --ref` and the new full commit
hash. Check capability grants, provider selection, and the reload guidance
after the replacement.

Review the update result and apply the reload or dependency-environment action
requested by Hermes. Check the provider selection in `hermes tools` afterward.

## Switch back, disable, and uninstall

Hermes stores the selected browser separately from plugin activation. Record the
original browser settings before applying the provider settings above. Before
disabling or removing Original Chrome, restore those settings. Select the previous
provider in `hermes tools → Browser Automation`, or use the official config
command. For example, restore a previously selected Browserbase provider with:

```sh
hermes config set browser.cloud_provider browserbase
```

If the setting was originally absent, remove it to restore Hermes's automatic
provider selection.

```sh
hermes config unset browser.cloud_provider
```

Restore the original values of any other browser settings changed during setup,
then disable this provider through the native command.

```sh
hermes plugins disable original-chrome-default
```

To use Original Chrome again, enable the plugin and select it in the picker.

```sh
hermes plugins enable original-chrome-default
hermes tools
```

For a full uninstall, finish active browser tasks, restore the previous browser
settings, then disable as above. Apply the reload requested by Hermes and close
any CLI sessions still using Original Chrome. Copy out any artifacts you want
to keep. Run this for the current profile:

```sh
config=$(hermes config path)
python3 "$(dirname "$config")/plugins/original-chrome-default/package_lifecycle.py" uninstall
```

For a named profile, pass the same `--profile NAME` to both `hermes config path`
and the cleanup command. Append `--last-installation` when removing the final
installation and every process that uses the shared Mac cache is stopped. The
cleanup command checks standard profile locations for other installations.
This cache contains cross-profile Chrome attachment locks and peer records.

Full uninstall calls the upstream manager to remove the installed tree and
settings, then purges only this plugin's profile data. A later install starts with
a fresh learned catalog. The manager's standalone `hermes plugins remove
original-chrome-default` preserves durable plugin data. Use the same cleanup
command from a checkout of this release to finish a previously interrupted
purge. User-created site packages, personal Chrome profiles and downloads saved
outside the plugin's data directory keep their existing locations. Hermes owns
the manager's per-plugin update lock and shared dependency caches across
installs.

## Understand cleanup limits

Normal finalization closes the agent-owned targets, relay, and CDP supervisor.
Hermes manages its native driver processes and session cache through its own
lifecycle. Unload first closes admission, so concurrent calls cannot leave a new
active relay after its cleanup snapshot. A late call fails through the CDP path.

An unconfirmed cleanup retains session ownership in memory for another attempt
and an exit callback. When cleanup succeeds, that state is released. If the process
ends before cleanup succeeds, the in-memory record is lost and an owned tab may
remain. Inspect the exact session before attempting manual cleanup.

## Report a problem

Include plugin, Hermes, Chrome, and macOS versions, whether Chrome started stopped
or already running, the selected profile-directory type, and the redacted error.
Describe whether the problem happened during startup, browsing, or cleanup.
Keep account identities, cookies, credentials, full profile paths, and page contents
local when preparing a public issue.

Native install and lifecycle commands are described in the official documentation.
[Hermes plugin guide](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins)
