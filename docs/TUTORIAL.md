# Tutorial

## First install

Use a new Hermes Main profile on an Apple silicon Mac with Google Chrome in `/Applications`, Git, an internet connection and Hermes running on CPython 3.11–3.14. The installation uses the active Hermes profile. A configured Hermes model is required for chat, not for installation.

1. Open the Chrome profile you want to use. In `chrome://inspect/#remote-debugging`, turn on **Allow remote debugging for this browser instance**. In **System Settings → Privacy & Security → Accessibility**, allow the app that launches Hermes. If macOS requests a restart, follow that prompt.
2. Download [install.command](https://raw.githubusercontent.com/dhansxd/hermes-original-chrome-cdp/dev/prd-1.3/install.command) to Downloads, review it, and run `/bin/sh "$HOME/Downloads/install.command"` once. Approve the dependencies in Hermes. Answer **No** to **Edit these now?** to keep the defaults. No separate engine or skill commands are required.
3. The installer resolves the current commit of `dev/prd-1.3`, enables it through Hermes, installs the official Browser Use CLI in the selected profile, then selects **Original Chrome · CDP**. A failure before selection stops the installer. Follow any restart notice from Hermes for the relevant gateway.
4. In a fresh chat ask: “Open example.org in Chrome and report its title.” The expected title is **Example Domain**. The provider uses `original_chrome` and the bundled `chrome-profiles` skill. If needed, ask Hermes to list profiles and choose the intended one. No Telegram, VPN, cloud browser or external password manager is required for this check.

**Using the Hermes plugin manager directly:** install this development revision, enable it and select **Original Chrome · CDP** in **hermes tools → Browser Automation**. Select the intended provider yourself: enabling a plugin is not a provider selection. An ordinary URL without a revision still fetches GitHub's default branch. When the full installer wasn't used, the first browser task installs a missing Browser Use runtime automatically. The plugin operates Chrome menus and toolbar controls with macOS Accessibility, without another CLI. Explicit `native` configurations remain native. A failed install never switches to a different engine.

**Ask the agent:** “Check Original Chrome setup. Which steps are still needed for my profile?” The [bundled setup checklist](../skills/independent/references/setup.md) explains `hermes original-chrome-engine status`, Chrome permissions, private input and storage, and optional Telegram connections. It includes a one-bot configuration example for the two independent Mini Apps, proxy and private-network options, and Live Browser media settings. The installer does not create accounts or configure endpoints.

**After setup:** see [pinned plugin updates](#update) and [switch back, disable and uninstall](#switch-back-disable-and-uninstall). Engine updates are separate from plugin updates.

## Choose the guide for the selected mode

Follow the [PRD 1.3.1 contract](prd-1.3/CONTRACT.md). In independent mode use the [independent skill](../skills/independent/chrome-profiles.md). For a site task, check the profile, origin, account and task tab. Use `original_chrome` with Browser Use CLI through the Site Extensions relay. Prefer an applicable automation, then a verified control, then CLI/DOM if neither covers the step. Verify the result before continuing. Do not substitute the native examples below on failure.

Learn and repair from verified use without overwriting installed packages. Ask before disabling or removing. For private input or storage, see the [credential guide](CREDENTIAL-ENTRY.md). The separate Live Browser Mini App is optional and is not a credential form.

The catalog and direct CLI use the same engine. Give the matching catalog action when known. Label CLI drafts, submissions and transfers by their actual effect; arbitrary Python is not interpreted as a workflow or a guarantee of exactly-once delivery.

A Live Browser viewer is matched to the Telegram actor supplied by Hermes for the task. Tasks from other platforms can be shown to a sole Telegram operator identified by Hermes (`TELEGRAM_ALLOWED_USERS`); the plugin does not link accounts. A visible frame that cannot be checked for private input suspends the preview, not the task.

## Native compatibility walkthrough

The setup, scripts and examples below describe native mode and earlier test builds, not the current acceptance procedure. Their example commands do not authorize any installation, publication, package removal or schedule change.

This walkthrough connects Hermes's native browser tools to your original Google
Chrome profile on macOS. It uses your own local Chrome installation and sign-ins.
For Chrome on a second device, see [Windows setup](WINDOWS.md).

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

The command above installs the default branch. To install the macOS sign-in
build, add `--ref` followed by the full commit SHA from
[`codex/chrome-login-verification`](https://github.com/dhansxd/hermes-original-chrome-cdp/commits/codex/chrome-login-verification).
See [Update](#update) for an existing pinned installation.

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

To check an existing session, ask Hermes to open a website that you already
use in that profile and describe the signed-in state. An active session
does not establish whether Chrome can sign in again after logout.
Review any screenshots or page excerpts locally before sharing them.

### Use details from a previous Telegram message

On the custom Hermes build with the private Home DM configured, send
`demo@example.org|example-password` in one message. In the same conversation,
send `Login ke https://example.org pakai Chrome profil B5` or
`Daftar di https://example.org pakai data tadi` with the intended site
and profile. The account and site here are examples. Send
`Template GPT` to format the account, or `Lupakan data tadi` to clear it.
A new session or gateway restart clears the temporary details.

### Check a Mac prompt

The [Apple Passwords flow](../PRD-Original-Chrome/07-Apple-Passwords.md) uses the passkey confirmation in the initiating tab. When the nested sheet asks for the Mac password, the existing flow confirms it and resumes on that tab. Check the signed-in account on the site. A separate system prompt is not that sheet.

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

## Keep a window across turns

Ask Hermes to leave the Chrome window open when you want to return to the page.

> Open https://example.com, tell me its title, and leave the Chrome window open.

In the same Hermes conversation, ask Hermes to continue in that window or close
it. Hermes uses `keep_window`, `list_windows`, and `close_window` through
`chrome_profiles`. Resume with the same explicit session name or the returned ID.
If several kept windows share the name, use the ID. Close by ID to release the
task's tabs and popup windows. Its pages remain available while the Hermes process and
Chrome connection are running.

## Manage experimental site catalogs

The package operations below are examples. Before disabling or deleting a control, automation or package, ask the user and wait for approval.

On `codex/chrome-site-extensions`, tell Hermes which site and controls
you want to reuse. For example, “Map the inbox link on this site and save
it for my next visit.” Hermes inspects the page, chooses stable selectors,
writes the JSON and calls `install_site` to save it in the active Hermes
profile. On that branch, ordinary browsing leaves the catalog unchanged.

Format 1 supports one control selector inside an identified item for an
account. Use [format 2](#manage-format-2-extensions) for several named
controls or a custom workflow. Disabling a catalog keeps its versions
available for restoration. Use `remove_site` to delete all versions of
one catalog.

The following example shows the format Hermes writes for a test inbox.
The account and item IDs are supplied at lookup time.

```json
{
  "format": 1,
  "id": "demo-inbox",
  "version": "1",
  "origins": ["https://inbox.example"],
  "paths": ["/inbox"],
  "catalog": {
    "account": {"selector": "header", "attribute": "data-account"},
    "item": {"selector": "article", "attribute": "data-request"},
    "control": "button"
  }
}
```

Use each exact Chrome origin, including any non-default port. List aliases
separately. Optional `paths` match `location.pathname` exactly, including a
trailing slash. Omit `paths` to cover all routes on the listed origins.
Queries and fragments are ignored. A match requires one visible account,
one item with the requested ID and one visible control inside it.

Hermes uses the following Python helpers inside native
`browser_exec`. From the active profile's `plugins/original-chrome-default`
directory, import `install_site`, `list_sites`, `disable_site`, `restore_site` and `remove_site` from
`site_packages`, and `read_site` from `site_reader`.

| Request | Call |
|---|---|
| Install a local file or update it with a new version string | `install_site(js, path)` |
| List installed versions and see which are active | `list_sites()` |
| Check the current page after it loads | `read_site(js, "shop", "new")` |
| Disable on the next lookup in all tasks | `disable_site("demo-inbox")` |
| Reactivate a stored version | `restore_site(js, "demo-inbox", "1")` |
| Remove every stored version and detach its monitors | `remove_site("demo-inbox")` |

The first lookup on an indexed origin fixes the catalog versions for that
task. Check an update or rollback in a new task. If more than one catalog
covers a route, the reader reports `conflict`. A site without a matching
catalog returns `no_package`. Native browsing remains available in both cases.
The lookup itself leaves the page unchanged and creates no schedules.

The active Hermes profile keeps manifests and the active index in
`plugin-data/agent-plugin-original-chrome-default-31c84a78/sites/`.
The first management operation indexes existing stage 1 manifests.
Use the helpers for subsequent changes. Installation checks the format and
CSS syntax. Verify the actual selectors on the page with `read_site`.
Keep a separate copy of your source files outside the plugin data directory
if you plan a full uninstall.

### Manage format 2 extensions

Install a site package once per Hermes profile. All Chrome profiles used by
that Hermes profile can use it on matching origins and routes. Select the
Chrome profile for each task or job and check the current account. Changing
Chrome profiles requires no reinstallation. Separate Hermes profiles keep
their own packages.

For a manifest with named controls, give `install_site(js, path)` the
directory containing `manifest.json`. A minimal search form needs one file.

```json
{
  "format": 2,
  "id": "formulir",
  "version": "1",
  "origins": ["https://formulir.example"],
  "controls": {
    "cari": {"selectors": ["input[type='search']"]}
  }
}
```

For the [research example](superpowers/specs/2026-12-16-site-extensions-design.md#rancangan-paket-situs),
include `automation.py` with a top-level function for each name in
`automations`. Installation checks selector syntax and function declarations
without importing the module. Change the version when editing either file.
The index checks the manifest and module together. Use the same listing,
disable, restore and removal calls as for format 1.

In a new task, import `site_manifests` from `site_packages` and use
`list(site_manifests(js('location.origin')))` to inspect the active manifests
for that origin. This checks package integrity. For a specific page, use
[named controls](#use-named-controls) to check the route and live DOM.
No jobs are created and no extension code runs.

Removal revokes the installation before deleting its directory. If cleanup
was interrupted, repeat the removal or reinstall that ID to finish cleanup.
Old tasks and job launchers stay disconnected after reinstallation.
Other packages, external source files and history remain in place.
Hermes still owns the schedule. An old launcher returns `inactive`.

### Try a complete package lifecycle

Use a disposable Hermes profile for this example. In native `browser_exec`,
load the plugin helpers as above. The code creates a controls-only package,
adds a second control in version 2, disables it, restores version 1 and
removes both versions. It needs no model, navigation or plugin update.

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from site_packages import install_site, list_sites, disable_site, restore_site, remove_site

with TemporaryDirectory() as folder:
    source = Path(folder) / "manifest.json"
    package = {"format": 2, "id": "demo-search", "version": "1",
               "origins": ["https://search.example"],
               "controls": {"query": {"selectors": ["input[type=search]"]}}}
    source.write_text(json.dumps(package))
    install_site(js, folder)
    package["version"] = "2"
    package["controls"]["submit"] = {"selectors": ["button[type=submit]"]}
    source.write_text(json.dumps(package))
    install_site(js, folder)
    print(list_sites())
    disable_site("demo-search")
    restore_site(js, "demo-search", "1")
    remove_site("demo-search")
    print(list_sites())
```

The first listing shows version 2 enabled. The second has no `demo-search`
entry. To keep a package, keep its source directory and omit the removal.
Check its controls in a new task on the configured origin.

### Use named controls

In a normal request, give Hermes the site and the goal, for example
“Buka rincian pesanan contoh A17”. The Chrome skill gives priority to an
active automation that matches the request, then a named control, then
direct DOM interaction. Each uses the selected Chrome through native
`browser_exec`. The agent chooses whether to load the skill. Installing
an extension starts no work on its own.

For a list of orders, this manifest identifies the correct row by its
current attribute. The requested order ID stays in the task.

```json
{
  "format": 2,
  "id": "pesanan",
  "version": "1",
  "origins": ["https://pesanan.example"],
  "paths": ["/"],
  "controls": {
    "rincian_pesanan": {
      "target": {"selector": "article", "attribute": "data-order"},
      "selectors": ["button[data-action='detail']"]
    }
  }
}
```

In native `browser_exec`, after the requested page loads, import the
helpers from the active profile. A new call needs fresh imports.

```python
import os, sys
sys.path.insert(0, os.path.join(os.environ["HERMES_HOME"], "plugins", "original-chrome-default"))
from site_packages import site_manifests
from site_reader import list_controls, resolve_control
from site_runner import run_site_step
origin, path = js('[location.origin, location.pathname]')
for m in site_manifests(origin):
    paths = m.get('paths', [])
    if not paths or path in paths:
        print(m['id'], m['version'], 'automations', m.get('automations', []))
    else:
        print(m['id'], 'other routes', paths)
print('controls', list_controls(js))
```

An empty control list can coexist with an automation. Check the step's
purpose, execution mode, inputs and effects. Use `run_site_step(js, package,
name, inputs)` for a matching current tab step. A [standalone
job](#run-an-extension-without-a-model) uses its own task. A request to
inspect a page does not start a job or a schedule. After a redirect or
opening an editor, repeat discovery on the destination. If a step made
partial progress, inspect that same editor and finish only the outstanding
part. Check the account and existing result before attempting an action
that could duplicate an attachment, post or message.

The list gives the package ID, name and required inputs for each control
declared on this origin and route. It does not scan the page. Once the
user's request identifies the control, resolve it immediately before
the native action. This example includes the expected page check for
the [local test site](../tests/live_site_packages.py).

```python
hit = resolve_control(js, "pesanan", "rincian_pesanan", target="A17")
if hit["status"] == "matched":
    click_at_xy(*hit["point"])
    print(js('document.querySelector("h1").textContent') == "Rincian pesanan A17")
else:
    print(hit["status"])
```

Omit `target` for a standalone control. If an account matters, define
`account` on that control using the same selector and attribute shape.
Pass `account=` with the exact expected ID. An account marker must be
unique on the page. Use `None` for an unselected package. Two packages
offering the same name then produce `conflict`.

Selectors are alternatives. Several matches on the same node count
once. Multiple visible rows or distinct controls return no point. A
disabled, offscreen or covered control also returns no point. After a
scroll, navigation, tab change, account switch or DOM update, resolve
again. Use `fill_input(hit["selector"], value)` for an ordinary input only
when a unique document selector is returned. Never save the coordinates.

The resolver checks the current document and the visible part of the
control in the top-level DOM. It does not enter frames or shadow roots.
Virtual rows must be rendered first. Native actions are separate calls.
A page can change after resolution, so verify the result before any retry.

### Choose Chrome profiles for a standalone automation

Install the package once in the selected Hermes profile. Its controls and
current-tab steps remain available across Chrome profiles. Select the
profiles for each background operation separately. For example, one
profile can monitor an inbox while another uses only the manual controls.

Use the full result of `chrome_profiles` with `action="list"` as
`inventory`. Use directory IDs from that device. For an account-specific
job, verify the intended account on each selected profile through native
`browser_exec`. The extension must also check the active account when it runs.

```python
from site_runner import list_automation_profiles, set_automation_profiles

url = "https://www.threads.com/messages"
current = list_automation_profiles("threads", "pantau_pesan", url=url,
                                   device=inventory["device"])
accounts = {first_profile_id: first_account_href, second_profile_id: second_account_href}
result = set_automation_profiles("threads", "pantau_pesan", url=url, inventory=inventory,
                                 profiles=list(accounts), accounts=accounts)
```

The selection replaces the previous one for this package, function, start
URL, device and JSON `inputs`. When adding a profile, retain the other
enabled profiles and their accounts from `current`. For public pages omit
`accounts`. For jobs with accounts provide a complete mapping. Keep
credentials out of both the package and the job parameters.

| Requested scope | Value of `profiles` |
|---|---|
| One profile | `[first_profile_id]` |
| Several | `[first_profile_id, second_profile_id]` |
| All profiles currently listed on the device | `"all"` |
| Pause this operation everywhere on the device | `[]` |

New Chrome profiles join only on a later selection. Adding an account
creates a separate launcher. Selecting the same profile and account again
reuses its launcher and progress across updates and restores. A paused
launcher returns `inactive` even if an old schedule fires. A running action
may already have started. Check its outcome before retrying.

Hermes owns the schedules. Match the script filenames in `result["active"]`
(keyed by profile ID) and `result["paused"]` against Hermes cron. Create or
resume the requested schedules using the [standalone job settings](#run-an-extension-without-a-model)
and pause the affected schedules. Verify both the saved choices and the
actual cron state. These helpers alone never open Chrome or start a job.

### Run an extension without a model

On the experimental branch, a trusted format 2 directory can supply
`automation.py` and an `automations` list in its manifest. Each listed
function takes `context, inputs`. Review the whole module before use.
It runs with the local job's permissions, including any top-level code.
Installation and control lookup leave it dormant.

For example, the [research fixture](../tests/fixtures/sites/riset/automation.py)
reads stable IDs after opening the latest view. The [integration test](../tests/live_site_no_agent.py)
sets the manifest origin to the loopback server in a temporary copy.
After installing the copy, use the plugin directory on the import path
in the selected Hermes profile. For a new independent launcher, bind
the requested operation once. To change which profiles run the operation,
use [profile selection](#choose-chrome-profiles-for-a-standalone-automation)
to reuse existing launchers.

```python
from site_runner import bind_automation

script = bind_automation('riset', 'hitung_baru', url=origin + '/riset',
                         device='local', profile='Default')
```

Use the requested device, Chrome profile directory ID and exact start URL.
Pass `account=` when the operation needs a stable site account ID and
`inputs=` for JSON parameters. These values stay in the local binding.
Keep secrets and page contents out of it. Binding creates a launcher only.
Give Hermes cron the returned filename as `script`, `no_agent=True`, the
Hermes Python interpreter and the requested schedule. Use local delivery
for the test. Reuse that launcher across checks.

- `context.browser(code)` opens the bound URL on the first call and runs
  trusted Python in native `browser_exec` on the job's own task. Set
  `result` to a JSON value. The snippet has `package`, `account`, `inputs`,
  `list_controls` and `resolve_control`. Treat page data as data throughout.
- `context.record_new(ids)` records stable IDs atomically and returns the
  count newly seen by this binding. A first read of just A17 returns
  `{"status": "ok", "new": 1}` from the example job. Later reads return zero
  until another entry appears. Separate bindings have separate progress.
- For a change to the site, the [form fixture](../tests/fixtures/sites/formulir/automation.py)
  uses `effect(kind, target, event, inspect, act)` inside the native call.
  The extension checks the account, row and event. Only `ready` permits
  a new attempt. The helper records intent before the click and checks
  for `verified` evidence afterwards. A lost confirmation leaves the
  action on hold. Recheck the same event to resolve it. Do not retry
  the click manually. An event needs its own stable ID. The script has
  no proof of an exact scheduled instant.

The profile's `automations.sqlite3` stores hashed IDs and evidence status
outside the package. Jobs sharing an origin, account, kind, target and
event share evidence even across Chrome profiles and package versions.
Independent Hermes data directories cannot coordinate.

Pause or remove individual schedules in Hermes. Request cancellation of a running job separately.
Check for actions already started. Forced termination may delay window
cleanup until the next run. A package update takes effect on a fresh run. A
changed version or revoked binding stops further calls with `inactive`.
Removing a function retires its old launchers even after rollback.
Removing a package revokes all its bindings. Remove the corresponding
schedules in Hermes too. A leftover schedule can still start its script.

### Use a model for one step

The same [research package](../tests/fixtures/sites/riset/manifest.json)
offers the direct control `terbaru`, the counter `hitung_baru` and the
optional summary `ringkas_baru`. Use a separate launcher and schedule for
each requested job. For the test server with the package installed, bind
the summary in the same profile as the counter.

```python
from site_runner import bind_automation

summary_script = bind_automation('riset', 'ringkas_baru', url=origin + '/riset',
                                 device='local', profile='Default')
```

Pass `summary_script` to Hermes cron with `no_agent=True` and the Hermes
Python interpreter. No chat turn starts. Both jobs open the latest view
with the same native controls. The summary job collects the titles for
IDs it has yet to process. A duplicate ID appears only once per batch.
Pause the summary schedule to keep just the counter and direct control.

In [the extension](../tests/fixtures/sites/riset/automation.py),
`context.process_new(ids, process)` calls `process(fresh_ids)` only when
new entries exist. The callback passes fixed instructions and the new
titles to `context.complete(instructions, data)`. Hermes receives two
messages, with the data encoded as JSON. The model has no browser tools
or conversation history. Use its text only as output. Keep routing,
accounts, scheduling and browser actions in trusted code.

The callback should return a result only on success. Returning `None`
or raising an exception leaves the batch pending. An empty model response
or a failed completion raises `model_unavailable` and Hermes records a job
error. The next run can process the same entries. Concurrent calls for
one binding share a lock. Other jobs can continue. A crash after a
model request and before recording progress can cause another request.

**Model selection.** Hermes owns the endpoint and authentication. The
plugin registers one shared auxiliary task, `original_chrome_automation`.
The test profile used the main model by default. To choose another
source, use the Hermes auxiliary model settings for **Chrome site
automation**. In the loopback tests the corresponding
`auxiliary.original_chrome_automation` block used `provider`, `model`,
`base_url` and, for an authenticated endpoint, `key_env` naming a
variable in the Hermes profile. Keep credentials out of the package,
launcher and job arguments.

**Retries and fallback.** One call to `context.complete` can result in
multiple HTTP requests. In the [F6 tests](superpowers/plans/2026-12-16-site-extension-host.md#hasil-uji-f6),
Hermes retried HTTP 503 and sent the same input to the main model as a
fallback. Selecting a local endpoint alone does not guarantee local-only
processing. Check all configured routes before using private data.
The plugin leaves the profile's retry and fallback policy unchanged.
The returned summary is part of the job output. Choose its delivery
destination accordingly.

### Prepare a video in TikTok Studio

Install the [TikTok directory](examples/tiktok/) with `install_site(js, path)`
in the intended Hermes profile. Version 1.1 provides three named controls
(`menu_akun`, `pilih_video`, `keterangan_video`) and two on-demand steps.
It starts no jobs. Use a new task if the current task already loaded a
catalog before installation.

Choose the requested Chrome profile, open [TikTok Studio](https://www.tiktok.com/tiktokstudio/upload)
or [TikTok upload](https://www.tiktok.com/upload) and check the final page.
The package applies only to `www.tiktok.com/tiktokstudio/upload`. Sign-in
pages stay with Hermes. Use the expected relative account path, such as
`/@example`, from the task. Keep account and media details out of the package.

In native `browser_exec`, after adding the provider directory to `sys.path`,
inspect the empty editor first. This checks the profile link in the account
menu and closes the menu if the step opened it.

```python
from site_runner import run_site_step
print(run_site_step(js, "tiktok", "periksa_editor", {"account": account}))
```

**Selecting a file can immediately transfer it to TikTok.** For an actual
upload request, use the supplied caption and an absolute video path accessible
to both Hermes and Chrome on the selected Mac. Pass the native `cdp` function
in the same browser call. This step repeats the account and picker checks.

```python
from site_runner import run_site_step
print(run_site_step(js, "tiktok", "siapkan_video", {
    "account": account, "video": video_path, "caption": caption, "cdp": cdp,
}))
```

`ready` means the empty picker matches. After selection, Studio can clear the
file input. The package checks the file name and size during selection and
rejects conflicting files. For a normal video element it checks metadata.
For a canvas preview it checks the displayed filename, upload completion,
playback timer and caption in the preview. A short auxiliary video does
not establish that the canvas is playing. `prepared` confirms editor values.

For `processing`, `file_unconfirmed`, caption errors or interrupted calls,
inspect the same editor before any retry. During the [original live upload](superpowers/plans/2026-12-18-social-uploads.md#publikasi-di-lima-platform)
the transfer had already started. Continue on the existing attachment.
The [local tests](../tests/live_tiktok_upload.py) exercise both layouts.
The package does not submit, save or schedule a post. Ask Hermes
to keep the window open if you want to resume it later.

Disable with `disable_site("tiktok")`, restore with
`restore_site(js, "tiktok", "1.1")` or remove with `remove_site("tiktok")`.
To roll back, use version `1.0` if installed.

### Prepare a video in YouTube Studio

Install the [YouTube directory](examples/youtube/) once in the intended Hermes
profile with `install_site(js, path)`. Version 1.1 covers both YouTube and
Studio. Select the Chrome profile for the task. Give `account` the requested
channel's relative path, `/channel/<channel ID>`. The web address and the
Studio home link must both identify that channel.

Open [YouTube upload](https://www.youtube.com/upload) in the task tab and
check the destination. Alternatively, on the [Studio dashboard](https://studio.youtube.com/),
resolve `buka_unggahan` with the expected account and click the matched
control using native `browser_exec`. It handles both the dashboard upload
button and the quick actions icon. Wait for the empty upload dialog.
The other named controls are `pilih_video`, `judul_video`, `deskripsi_video`
and `berikutnya`. All five take the same `account` argument. A catalog entry
alone does not establish that its control is available on the current page.

Inspect the picker without selecting a file. Run this inside `browser_exec`
with the provider directory on `sys.path`.

```python
from site_runner import run_site_step
print(run_site_step(js, "youtube", "periksa_editor", {"account": account}))
```

`studio_required` means the tab is still outside Studio. `no_dialog` means
the channel matches but the dialog is closed. Only `ready` confirms a matching
channel and one empty file picker.

**Choosing a file can start the upload and create a private video.** For an
actual upload request, pass one absolute video path accessible to Hermes and
Chrome on the selected Mac. Supply only the requested fields. The following
example assumes the user supplied a description, audience and visibility.

```python
from site_runner import run_site_step
result = run_site_step(js, "youtube", "siapkan_video", {
    "account": account, "video": video_path, "cdp": cdp, "title": title,
    "description": description, "made_for_kids": made_for_kids, "visibility": visibility,
})
print(result)
```

Omit any unspecified optional fields. `made_for_kids` takes a boolean.
`visibility` accepts `PRIVATE`, `UNLISTED` or `PUBLIC`. Only a visibility
request advances through Studio's intermediate screens. The package leaves
Save, Schedule and Publish untouched.

`prepared` reports the video ID read from the dialog and, if requested, the
selected visibility. It confirms the requested editor values only. For
`processing`, `upload_limit`, an interruption or any uncertain outcome, inspect
the existing video before retrying. Studio may allow editing while encoding
continues. The package follows the first video ID in the dialog and waits
for editable fields. If the editor stays busy, use the returned `video_id`
when present to locate the same video. Confirm server state separately. The
[browser test](../tests/live_youtube_upload.py) uses two local origins for
the file and metadata steps. On a [live upload](superpowers/plans/2026-12-18-social-uploads.md#publikasi-di-lima-platform),
Hermes continued in the same dialog after `processing` and verified the
saved metadata, public visibility and playback for the resulting Shorts ID.

Use `disable_site("youtube")`, `restore_site(js, "youtube", "1.1")` or
`remove_site("youtube")` without changing the provider or other packages.
To roll back, use version `1.0` if installed.

### Prepare an Instagram photo or Reel

Install the [Instagram directory](examples/instagram/) once in the active
Hermes profile. Version 1.0 works from the requested account's own profile
on `www.instagram.com`. Use its relative path with both slashes, such as
`/example/`. Open that profile with the selected Chrome task. In native
`browser_exec`, use the same provider imports as for the other packages.

```python
from site_reader import resolve_control
from site_runner import run_site_step

button = resolve_control(js, "instagram", "buka_postingan", account=account)
if button["status"] == "matched":
    click_at_xy(*button["point"])
    wait_for_element('[role=dialog][aria-modal=true] button', timeout=10)
    print(run_site_step(js, "instagram", "periksa_editor", {"account": account}))
```

`ready` confirms the empty upload dialog and its `pilih_media` control.
**Choosing a file can transfer it immediately.** On an upload request, run
one of these steps in that same editor. Supply the absolute path on the
Chrome device. Omit `ai_label` to leave the setting unchanged. A caption
is optional.

```python
options = dict(account=account, cdp=cdp, caption=caption, ai_label=ai_label)
if media_kind == "video":
    result = run_site_step(js, "instagram", "siapkan_reel", dict(options, video=path))
elif media_kind == "image":
    result = run_site_step(js, "instagram", "siapkan_postingan", dict(options, image=path))
print(result)
```

The step checks the decoded media against the visible crop area. It chooses
Asli when the aspect ratios differ and checks the resulting frame before
advancing. It checks the post type, owner, `keterangan`, requested AI label
and visible sharing options. A remaining square crop on a portrait video
returns `crop_unconfirmed`. An additional selected destination returns
`extra_destination`. Leave the attachment in place while inspecting the
existing dialog. The step never clicks Bagikan.

### Prepare a Facebook Reel

Install the [Facebook directory](examples/facebook/) independently. Version
1.1 handles the dedicated Reel editor on `web.facebook.com` and
`www.facebook.com`. Use the selected task's first tab to open
[the current profile](https://web.facebook.com/me). Wait for the redirect.
Compare the final path and query with the intended account, for example
`/profile.php?id=42`. Keep this task-owned tab open. The Reel editor shows
the actor's name, while the profile tab provides the account ID.

```python
from site_runner import run_site_step

assert js("location.pathname+location.search") == account
profile_target = current_tab()["targetId"]
origin = js("location.origin")
new_tab()
goto_url(origin + "/reels/create")
wait_for_element('[role=main] [role=form][aria-label="Postingan"]', timeout=10)
owner = dict(account=account, name=expected_name, profile_target=profile_target)
print(run_site_step(js, "facebook", "periksa_editor", owner))
```

Use the expected name from the task. The step checks the edit link on the
profile and the current actor in `menu_akun`. It checks `pilih_video`
inside the Reel form. It never switches accounts. After `ready`, run this
only for an actual upload request in the same task and editor.

```python
options = dict(owner, video=path, cdp=cdp, caption=caption, audience=audience)
# Include ai_label only when the task specifies its value.
if ai_label is not None:
    options["ai_label"] = ai_label
print(run_site_step(js, "facebook", "siapkan_reel", options))
```

Use the audience label displayed by Facebook, such as `Publik`. The step
waits up to 35 seconds for the file, preview and content check. When
Facebook hides the filename, the step checks the input event, decoded
dimensions and duration, cover image, timeline and displayed canvas size.
It reads the actor, caption and requested disclosure from the separate
Pratinjau panel when present. If the preview looks gray, check the timeline
images and advancing playback before publishing. The step fills
`keterangan` on Edit and checks the text again on Pengaturan. If the
audience differs, it selects the requested option in the active post's
audience dialog, checks the radio and reads back the composer row. It
leaves profile defaults, promotion, scheduling and Posting alone. The
dedicated editor requires a matching current profile. Business Suite,
group posting and automatic Page switching are outside this flow.

Both packages use the Indonesian controls observed in Chrome. `prepared`
confirms the editor state only. For `processing`, a mismatch or a timeout,
inspect the **same** attachment before retrying. Check the media, caption,
AI disclosure, destinations and audience again before an authorized
publication. Verify the resulting post separately. The [Instagram
test](../tests/live_instagram_upload.py) and [Facebook
test](../tests/live_facebook_upload.py) use local media and loopback pages.

Use `disable_site(package_id)`, `restore_site(js, package_id, version)` or
`remove_site(package_id)` separately for `instagram` and `facebook`.
Use version `"1.0"` for Instagram and `"1.1"` for Facebook. The previous
Facebook version `"1.0"` remains available for rollback if installed.
Each installation is shared by the Chrome profiles in that Hermes profile.
Neither package creates a background job.

### Use the optional Threads controls

Ask Hermes to install the [Threads directory](examples/threads/) in the
intended Hermes profile. Pass the directory to `install_site(js, path)`.
The [7.5 manifest](examples/threads/manifest.json) contains eight controls for
the Indonesian desktop interface at `https://www.threads.com`. Installation
starts no jobs. In a new task, try “Buka permintaan pesan Threads-ku.”

| Control | Where to use it | What to verify after the click |
|---|---|---|
| `profil_saya` | Main navigation | The path matches the expected profile. |
| `kotak_masuk` | Main navigation | The inbox is selected. The link ends in `/messages/` and the page may use `/messages`. |
| `permintaan_pesan` | Inbox | The path is `/messages/requests`. Check for a help dialog. |
| `permintaan_tersembunyi` | Requests | The path is `/messages/hidden`. Verify the active account. |
| `buka_postingan` | A post with a linked timestamp | The path matches the requested post. |
| `kolom_komentar` | The requested post's detail page | The inline “Balas ke” field has focus. |
| `editor_postingan` | Main navigation | The “Utas baru” dialog contains an editor. |
| `pilih_media` | The open “Utas baru” dialog | The attachment control belongs to the expected account's new post. |

For [named lookups](#use-named-controls), pass the expected account's
relative profile link as `account` on every call. Verify it against the
requested account. For `buka_postingan`, also pass the timestamp link's
exact relative `href` as `target`. Check the post path again before
focusing the comment field. Keep both values out of the manifest.
Opening the requests tab does not select a request. Focusing an editor
leaves its contents untouched.

Disable with `disable_site("threads")`, restore with
`restore_site(js, "threads", "7.5")` or remove with `remove_site("threads")`.
To roll back an upgrade, use `restore_site(js, "threads", "7.4")` if that
version is installed. Check the active version in a new task.
The format 1 example below has a separate ID.

### Attach images and videos to a new Threads post

Use the [Threads directory](examples/threads/) to update the existing package.
Version 7.4 recognizes “Utas baru” both on the navigation button's accessible
label and on the SVG title. It retains both media steps. The monitor and draft jobs
continue to use their existing names. Installation starts no automation.

Select the requested Chrome profile and confirm the account. Resolve
`editor_postingan` and click its matched point in native `browser_exec`.
If the layout returns `no_control`, check the visible New thread button in
navigation and verify the hit point before opening the empty composer.
With the provider directory on `sys.path`, inspect the new-post dialog.
This step leaves the editor and file picker untouched.

```python
from site_runner import run_site_step
print(run_site_step(js, "threads", "periksa_media", {"account": account}))
```

`ready` identifies the empty input. `picker_closed` means that the attachment
button is present and the input has not appeared yet. For a requested upload,
pass the native `cdp` function and a list of absolute image or video paths
available to Hermes and Chrome on the selected Mac. File selection can start
a transfer to Threads immediately.

```python
from site_runner import run_site_step
result = run_site_step(js, "threads", "lampirkan_media", {
    "account": account, "files": media_paths, "cdp": cdp,
})
print(result)
```

The step checks the whole batch before attaching it once. It leaves the
post text untouched. `attached` reports how many items matched the selected
files and the new image and video previews inside the same dialog. The step
does not click Post or open a reply or message. Inspect that dialog before
any retry after an interruption, error or `processing` result.

The [local browser test](../tests/live_threads_media.py) covers file selection
and previews. A [live video test](superpowers/plans/2026-12-18-social-uploads.md#uji-unggah-nyata-di-threads)
confirmed playback and a successful upload response without publishing.
Check the transfer separately because the preview can appear first.

### Manage Threads requests and replies separately

Version 7.5 adds three standalone jobs. Use [profile selection](#choose-chrome-profiles-for-a-standalone-automation)
with the verified account link for each Chrome profile and the exact start
URL under `https://www.threads.com`. Existing monitors and private draft
jobs keep their original behavior. Updating the package starts no new job.

| Requested action | Job | Start path |
|---|---|---|
| Observe one request list without opening conversations | `pantau_permintaan` | `/messages/requests` or `/messages/hidden` |
| Accept new requests on one list without a model | `terima_permintaan` | `/messages/requests` or `/messages/hidden` |
| Reply to new incoming inbox activity using the Hermes model | `balas_pesan` | `/messages` |

Choose the two lists independently. The first complete scan of each job
establishes its baseline. For a combined workflow, establish the reply
baseline before enabling acceptance. A new accepted conversation can then
appear on a later inbox scan. Acceptance also covers requests that will
never need a reply. The reply job covers the selected account's changed
inbox conversations, including existing customers.

Use `inputs={"aturan": reply_rules, "data": service_facts}` for the user's
nonsecret service instructions and facts. These also work with
`draf_balasan` for private drafts. The model receives them along with the
[limited DM context](#prepare-threads-reply-drafts). A different set of
inputs defines a separate job. Pause the old schedule when replacing it.

Acceptance checks the account, conversation, peer and request control.
The reply job rechecks the message sequence after generation, leaves manual
drafts alone and finds Send after typing. It looks for a matching new
outgoing message. Check the actual account and editor for `held` or
`partial` outcomes before further action. A draft may remain in the editor
after interruption. Do not repeat uncertain clicks. A read-only request
scan does not authorize acceptance. A draft job never sends a reply.

### Monitor the Threads inbox and requests

Version 3 adds an optional [read-only job](examples/threads/automation.py).
Use [profile selection](#choose-chrome-profiles-for-a-standalone-automation)
to manage the monitor. The following example creates a single independent
launcher in the selected Hermes profile.
Use the verified relative profile link for `account_href` and the selected
Chrome directory ID for `profile_id`. Keep both out of the package.

```python
from site_runner import bind_automation

script = bind_automation("threads", "pantau_pesan",
                         url="https://www.threads.com/messages",
                         account=account_href, profile=profile_id, device="local")
```

Use the returned script for one [Hermes no_agent job](#run-an-extension-without-a-model)
at the requested interval. Reuse it to retain progress. The job scrolls
the inbox and clicks the Requests tab. It leaves conversations and hidden
requests closed. No model, replies, acceptance or publishing are involved.

Each list has its own baseline. The first confirmed scan reports
`baseline: true` and `changed: 0`. Subsequent scans report the number
of distinct rows observed and how many conversation ID and timestamp
pairs are new to this job. A change can include outgoing activity.
Multiple messages may share a single update. The list alone cannot
establish unread counts or message direction. Only hashed activity
markers enter the progress database.

Version 7.2 reads a request link with `?inbox_override=requests` by its
conversation ID on the same origin. A foreign destination or an unexpected
query prevents confirmation. A missing timestamp can trigger one reload
of that list. A partial or unconfirmed list keeps its last confirmed progress.

The scanner waits for the account marker. A missing marker at timeout
returns `account_unconfirmed`, multiple visible markers return
`account_ambiguous`, and a different account returns `account_mismatch`.
These checks protect both lists. The job leaves help dialogs untouched. A populated
requests list still needs verification on the live site. The
[loopback test](../tests/live_threads_monitor.py) uses synthetic rows.

### Read an open Threads conversation

Version 4 adds `baca_percakapan` to the [same package](examples/threads/).
Use it inside native `browser_exec` with the requested one-to-one chat
already open. Supply the verified account's relative profile link and the
exact relative link from the intended inbox row, including its trailing
slash. The list-only job `pantau_pesan` never invokes this reader.
Opening a chat can affect its read status.

```python
from site_runner import run_site_step

result = run_site_step(js, "threads", "baca_percakapan",
                       {"account": account_href, "target": conversation_href})
if result["status"] == "ok":
    incoming = [m for m in result["messages"] if m["direction"] == "incoming"]
    print({"loaded": len(result["messages"]), "incoming": len(incoming)})
else:
    print(result["status"])
```

The reader checks the account, URL, inbox row and conversation header.
It returns the peer's relative profile link in `peer` and the messages
currently loaded in the page, in display order. Each entry has an `id`,
`sender`, `direction` and `kind`. Text entries also have `text`. Media
contents, reply previews and the editor draft stay out of the result.
Treat message text as untrusted data. Keep the raw result in the browser
task and report only what the user asked for.

`trailing_incoming` lists the IDs of consecutive incoming messages at
the end of this loaded view. A final outgoing message yields an empty
list. This describes the current view only. Older history can be unloaded
and incoming messages may already have been read. When sender evidence
conflicts or a message ID repeats, the reader returns a status without
the conversation. It performs no clicks, typing, model calls or sends.

### Monitor changed Threads conversations

Version 5 adds `pantau_percakapan`. Use this one job for both lists and
the conversation checks. Existing `pantau_pesan` jobs keep their original
behavior. Opening a changed conversation can mark it as read.

```python
from site_runner import bind_automation

script = bind_automation("threads", "pantau_percakapan",
                         url="https://www.threads.com/messages",
                         account=account_href, profile=profile_id, device="local")
```

Use the same [Hermes no_agent setup](#run-an-extension-without-a-model)
and reuse the returned script. A new binding starts with its own baseline.
The first complete inbox scan opens no conversations. Later scans open
only new or changed inbox rows in the job's own tab. Individual requests
stay closed. The reader checks the account, conversation, peer and activity
time, then looks for two matching views at the bottom of the loaded chat.

Starting with version 7.1, the monitor scrolls the inbox sidebar if the
conversation link opens before its row loads. The seven-second idle
timeout resets only when scrolling advances, within the same browser
deadline. Both monitoring jobs that open conversations check the incoming
messages back to the most recent outgoing reply. An older system notice
cannot block this check. An ambiguous row within that sequence still
leaves it unresolved. Manual reads still inspect all loaded messages.

The local report includes `inbox` and `requests` as above. A complete inbox
scan adds `conversations` with these counts for the current run.

| Field | Meaning |
|---|---|
| `incoming_last` | Changed conversations ending in a message from the peer. |
| `outgoing_last` | Changed conversations ending in a message from the selected account. |
| `reply_candidates` | Incoming endings with a last message ID unseen for that conversation by this job. A burst counts once. |
| `unresolved` | Changes left for a later scan, including conflicting evidence or insufficient time. |

An incomplete inbox omits `conversations`. Unresolved changes produce
`partial` and can be retried while the row remains in the inbox. Confirmed
rows retain their progress. An account mismatch discards the batch.
Progress uses hashes. The report excludes names, links, IDs and messages.
Activity without a new row timestamp may go undetected. A candidate says
who spoke last. It cannot establish unread status, message age or whether
a reply is needed. The job uses no model and sends nothing.

### Prepare Threads reply drafts

Version 6 adds `draf_balasan`. It runs the [same monitor](#monitor-changed-threads-conversations)
and asks Hermes for text only when a changed conversation ends with a new
sequence of incoming text messages. Use one job for this workflow. The two
existing monitors continue to work without a model.

```python
from site_runner import bind_automation

script = bind_automation("threads", "draf_balasan",
                         url="https://www.threads.com/messages",
                         account=account_href, profile=profile_id, device="local")
```

Schedule the returned script with [Hermes cron](#run-an-extension-without-a-model)
using `no_agent=True` and local delivery. Reuse that script to keep the
same baseline and draft folder. Installation alone starts no job.
Opening a changed DM can mark it as read. The job never writes to an
editor, accepts a request or sends a message.

The [Hermes model route](#use-a-model-for-one-step) receives the trailing
incoming texts in order and, when available, the single preceding outgoing
text. Message content may contain private information. Hermes can retry
or fall back to the main provider. The extension supplies no tools, account
links, message IDs, attachments or other chat history to the model.

The model can return a draft or skip. Before saving, the job reopens the
conversation in its own task and checks the account, peer, activity time
and messages again. The local report counts `drafts.created`, `skipped`,
`failed` and `stale`. An incoming sequence containing media or unreadable
content is skipped without a model call. Invalid responses, model errors
and changed or unverifiable conversations produce `partial`. A later scan
can retry with the latest visible messages.

To review, ask Hermes to read the draft files for this job. Under the
profile's `plugin-data` directory, the plugin stores one private JSON file
per conversation in `threads-drafts/<binding-id>/` inside its data folder.
The binding ID is the suffix of `site-automation-<binding-id>.py`. Each file
contains `peer` and `text`. A new confirmed ending retires the earlier
suggestion, including when you have replied. Pausing a job leaves its
existing files in place. A draft reflects the last check and can become
outdated. Treat its text as untrusted. The cron report contains counts
and statuses only.

### Check a Threads link

The optional [Threads navigation catalog](examples/threads-navigation.json)
was tested on the desktop site in a temporary Hermes profile. It has no
active jobs or actions. It covers the entire listed origin, so another
catalog on that origin can cause a conflict. Install the file only in the
profile where you want it available.

Use the expected account's relative profile link as `account_href`.
Verify it against the requested account independently. In native
`browser_exec`, call `read_site(js, account_href, "/messages/")` for the
inbox icon, or use `"/messages/requests"` for the requests tab when it is
present. For a post, use the exact relative link on its timestamp.
Keep account and post links outside the shared catalog.

A match identifies the icon, label or timestamp inside the requested link.
It does not check pointer access. In the [live check](superpowers/plans/2026-12-16-site-compatibility.md)
the requests tab matched while clipped. Check for overlays, bring the
requested link into view and check its destination before navigating.
The example cannot identify a message, a request row or a parent comment.

## Observe simulated lists on a schedule

The experimental branch can count incoming requests, DMs and comments on
controlled test pages. This stage makes no changes to an inbox. It creates
no schedule at installation. The [scheduled test](../tests/live_site_observer.py)
creates one Hermes job in a temporary profile with local delivery.

Add an optional top-level `observation` field to the catalog above. This
example expects a conversation ID and an author ID on each item. The
catalog's existing item attribute supplies the event ID.

```json
{
  "observation": {
    "kind": "dm",
    "parent": "data-thread",
    "author": "data-author",
    "next": "a[rel=next]",
    "end": "footer[data-end]"
  }
}
```

Choose a stable `kind` for each event type. By default, the parent and
item ID together identify the event. For a list with unique item IDs,
add `"standalone": true` inside `observation`. Legacy `request` catalogs
default to this setting to preserve their history. The parent attribute
remains available to the extension for verifying the result. Use stable
author IDs in the same namespace as the visible account ID. List incoming
items newest first. Each page needs exactly one visible next link or end
marker. Pagination can change the query on the same origin and pathname.

In the scheduled task use native `browser_exec` with session `site-observe`.
Hermes supplies the occurrence and profile on the host. Load the first page
and import `observe_site` from `site_observer` in the installed plugin, as
for the catalog helpers. The caller supplies `visit(url)` using native
`goto_url` and waits for the requested list to load.

| When | Call |
|---|---|
| Initial activation on a complete list | `observe_site(js, visit, "demo-inbox", "shop", start=True)` |
| Later runs of the same job | `observe_site(js, visit, "demo-inbox", "shop")` |

The first scan records old history. Later scans return counts and reasons.
A `partial` result keeps the previous checkpoint. Valid rows next to an
ambiguous item can still be counted once. A missing page, lost boundary or
reordered list prevents new counts for that scan. If a request disappears
after verified acceptance, the next scan uses the remaining requests to
check the previous boundary. Investigate `missing_state`
before establishing a new baseline. Use Hermes cron to pause or stop the job.

Format 1 tracks each list by the page origin, account, operation, catalog ID
and pathname. A job bound to a different origin or path returns
`binding_changed`. A new job can establish its own baseline there. For the
same origin, account, operation, target and event, switching catalogs or
views preserves the evidence of a click. A second view can count the same
item as new to that list without sending a second reply.

Older records omit the origin. On observation, the plugin checks reports
linked to the old job and all retained catalog versions, including disabled
ones. If they establish one origin and one path, SQLite moves the binding,
checkpoint, events and action evidence together. Otherwise the old records
stay in place. A matching action can return `held`. Check the original
outcome before retrying. Reinstalling a catalog does not resolve uncertainty.

The active Hermes profile's plugin data directory keeps
`observations.sqlite3` separate from the site packages. The ledger contains
hashed identifiers, timestamps, versions and counts. Page text and message
bodies are excluded. Two Chrome profiles using the same site account share
deduplication inside that Hermes profile. Separate Hermes data directories
cannot coordinate. This test covers simulated lists with explicit page
boundaries. It does not establish the read behavior of any live inbox.

### Monitor a list without an agent

On the experimental branch, Hermes can schedule a read-only format 1
list with zero model calls. Install the catalog first. When the user
requests a scheduled check, import the helper from the installed plugin
as above and create one launcher for the chosen job. For the local
[test fixture](../tests/live_site_no_agent.py), `origin` is the server's
loopback origin and `dm` is the installed catalog ID.

```python
from site_runner import bind_monitor

script = bind_monitor('dm', 'count', url=origin + '/dm',
                      account='shop', device='local', profile='Default')
```

Use the actual account ID, selected device and Chrome profile directory
ID for the requested list. The binding file in the active Hermes profile
stores those values and the list URL. Use a stable list URL without
secrets. The generated file in the profile's `scripts` directory refers
to this binding by ID. Binding alone neither opens Chrome nor schedules
a job.

Pass the returned filename as `script` to Hermes cron with `no_agent=True`
and the requested schedule. If the profile has no default Python that
can import Hermes, use the Hermes project's Python as the job's
`interpreter`. Pause and resume the existing job through Hermes. Reuse
its launcher across runs. A new binding starts its own history.

The first complete read establishes a baseline. Later runs return counts
and reasons. A different visible account leaves the checkpoint in place.
Disabled or removed packages return `inactive` before navigation. Inspect
the result even when the script exits successfully. `monitors.sqlite3`
contains hashed event IDs and scan summaries. It supplies no delivery
ticket or scheduled instant. The original agent-driven observation and
action ledger remains separate.

The [standalone script](../scripts/site_monitor_host.py) uses the Hermes
host dispatcher and session hooks tested on Hermes 1.0.2. The plugin
validator flags these imports as private. Run the [integration tests](../tests/live_site_no_agent.py)
after Hermes upgrades. The browser provider does not import that script.

Ordinary completion, errors and graceful interruption close the task
window. If Hermes force-kills a running script, its marked tab can stay
open until the next active monitor in the same Hermes and Chrome profile
connects to the same Chrome process. Recovery checks the target ID and
skips markers locked by live monitors.

## Simulate request acceptance and DM replies

The four social operations belong to the removable [sosial test extension](../tests/fixtures/sites/sosial/automation.py).
It works only on synthetic pages at `127.0.0.1`. The [simulation test](../tests/live_site_actions.py)
supplies the local pages, a disposable Hermes profile and a scripted model.
Use test text throughout. The provider does not install any example.

Use a copy of the [format 2 package](../tests/fixtures/sites/sosial/manifest.json).
Set its origin to the fixture origin including the port. Install it with
`install_site(js, folder)` and install one format 1 observation catalog per
route before the first lookup. The catalogs supply the account, row,
button and local selector data. Only the installed extension knows how
to act. For the `requests` catalog, set `observation.kind` to `request`
and `observation.standalone` to `true`. Add this top-level field.

```json
{
  "simulation": {"conversation": "section", "request": "data-request"}
}
```

The request row contains the accept control. Its replacement must be a
unique active conversation with the same request ID and a conversation ID
in the attribute named by `observation.parent`.

For `observation.kind` equal to `dm`, use this field instead.

```json
{
  "simulation": {"conversation": "section", "body": "span", "editor": "textarea"}
}
```

The conversation and its message rows carry the same parent ID. Within the
conversation, message rows appear newest first, each with a unique ID,
author and body. The catalog control selects the send button in this
conversation. The fixture uses a plain textarea.

### One scheduled simulation

Use the same scheduled `site-observe` session after establishing the baseline
and observing new events. Import `run_site_step` from `site_runner` inside
native `browser_exec`. This helper invokes a declared operation in the
current tab. The host checks the package, version, installation, origin
and path. Only invoke trusted code intended for this context.

| Operation | Call |
|---|---|
| Accept a request | `run_site_step(js, "sosial", "accept", dict(package="requests", account=account_id, target=request_id))` |
| Reply with supplied test text | `run_site_step(js, "sosial", "reply", dict(package="dm", account=account_id, target=thread_id, text="fixed"))` |
| Prepare a model request | `run_site_step(js, "sosial", "reply", dict(package="dm", account=account_id, target=thread_id))` |
| Apply the resulting draft | `run_site_step(js, "sosial", "reply", dict(package="dm", account=account_id, target=thread_id, draft=draft_ticket))` |

For `needs_draft`, pass just the returned ticket to `site_model` in the
same cron execution. This generic helper calls the [Hermes model route](#use-a-model-for-one-step)
without tools or chat history. The extension supplies the instructions
and minimum input. Only JSON with one nonempty `text` field yields a
`completed` result and a fresh ticket. Pass that ticket back to the same
operation. Keep the model's text out of the controller. The test uses a
local fake server. The earlier `site_draft` tool has been removed.

A reply covers consecutive new incoming messages in the target thread.
New input requires another observation and a new draft. A human reply or
nonempty editor takes precedence. The helper records intent in the local
observation database before clicking and checks the page for a new outgoing
message with the expected author, order and text. Only `verified` counts
as success. On `uncertain` or `held`, the helper checks existing evidence
on the next attempt. Keep the same target and avoid a manual retry.

One-use tickets refer to temporary local files containing synthetic messages
or draft text. They are valid for 120 seconds and consumed on use. Normal end
or interruption of the task cleans up unused tickets. The durable effect
records contain hashes and status. A process killed without cleanup may
leave temporary files. The next draft request in the same profile removes
expired tickets. The test deletes its entire disposable profile on exit.

## Simulate comment replies and scheduled posts

Use the same [sosial extension](#simulate-request-acceptance-and-dm-replies),
native `site-observe` session and observation database. The [test pages](../tests/live_site_publishing.py)
use one observation catalog per route. Use the fixture origin including its port,
`header[data-id]` for the account, `article[data-id]` for each item and
`button` for the scoped control. Install the packages before the first
lookup. Establish the baseline with `observe_site` as above.

For the comment route, add these fields to the catalog.

```json
{
  "observation": {
    "kind": "comment", "parent": "data-post", "author": "data-author",
    "next": "a.next", "end": "footer"
  },
  "simulation": {
    "children": ".child", "reply_to": "data-reply-to",
    "body": ":scope > span", "editor": "textarea"
  }
}
```

After observing a new comment, call
`run_site_step(js, "sosial", "comment", dict(package="comment", account=account_id, target=comment_id, post_id=post_id, text="fixed"))`.
Omit `text` to use the same two-ticket draft procedure as for DMs. Keep
both IDs unchanged. The parent must still exist. A matching new reply
must appear inside it with the expected post, parent, author and body.
A top-level comment does not count as a reply.

For the publishing route, use the feed ID as the parent on each post.

```json
{
  "observation": {
    "kind": "post", "parent": "data-post", "author": "data-author",
    "next": "a.next", "end": "footer"
  },
  "simulation": {
    "composer": "form", "body": ":scope > span", "editor": "textarea"
  }
}
```

In a one-time or recurring Hermes job, call
`run_site_step(js, "sosial", "publish", dict(package="post", account=account_id, target=plan_id, text="fixed"))`.
Use a stable plan ID and supplied test text. A successful publication
requires one new post ID with the expected author and text. An existing
post cannot verify another publication. A repeat of the same plan and
scheduled UTC instant cannot cause another click. A later instant can
use the same text.

The local test allows 60 seconds from the scheduled instant, including
browser startup. An early call returns `not_due`. A manual run without
a scheduled instant returns `no_schedule`. Expired slots are recorded
as `missed` and skipped. An unresolved attempt holds later posts for
that plan. Only a check of the original slot can reconcile its evidence.
Disable a single route with `disable_site(package_id)` or pause the
corresponding job in Hermes. Disable the entire example with
`disable_site("sosial")` or detach its code with `remove_site("sosial")`.
The read-only catalogs keep working until separately removed. Delete or
pause their schedules in Hermes as needed.

These four simulations need a host-recorded cron occurrence. The
`no_agent` launcher has no such occurrence and returns `no_run` for this
example. The research and form examples use the independent
[script interface](#run-an-extension-without-a-model).

## Update

Use the official update command for a tracked Git installation.

```sh
hermes plugins update original-chrome-default
hermes plugins list
```

An installation pinned with `--ref` stays on that commit. To advance it,
reinstall from the same Git URL with `--force --ref` and the new full commit
hash. Check provider selection, and the reload guidance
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
fresh plugin data. The manager's standalone `hermes plugins remove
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
