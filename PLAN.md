# Original Chrome · development plan

## Active plan · PRD 1.3.1

One install on a fresh Hermes profile must include the independent engine, its dependencies, built-in macOS Accessibility controls, matching skill and Chrome setup instructions. Existing explicit native selections are compatibility settings, not the default. Keep engine updates separate.

The installer and bundled skill must explain first setup from the repository. Distinguish what is installed from required user actions and optional features. Explain each Mini App's connection independently. Configuration presence is not a connectivity test.

Daily Hermes stays on the original Site Extensions branch. Keep the independent build in the same persistent H3 test profile across updates, with its own gateway and Telegram bot. Do not replace the daily installation when testing or publishing a candidate.

Keep one healthy connection from manual window discovery through the first action. A sign-in field is not a reason to block ordinary browsing or public controls on the page. Reject syntax errors before running a CLI script without placing the task on hold.

Preserve the official Browser Use CLI unchanged. Compare a task through the CLI and the independent adapter before adding code. A missing catalog entry or empty control list does not imply an upstream limitation. Use DOM or accessibility first, then screenshots only when needed. Learn each new site from verified use without requiring a preinstalled package.

Implement one feature at a time. Verify normal use, fix observed failures and move on. Keep untested cases distinct from passes. Do not rerun the full matrix at every step.

Dyra should use real Chrome as a person would, from start to finish. Use matching automations or controls directly. Read the current page and continue from what remains. Examples do not define special rules or limit the scope of Chrome's capabilities.

Remote use is the primary scenario. A chat request should lead to a verified result in the existing Chrome session on the Mac mini without requiring Live Browser or continuous supervision. Preserve progress and check the original task before resuming.

For requested project work, do not repeatedly ask about routine local commits, candidate installation in the isolated test environment, relevant macOS and Chrome use, or sign-in and testing on designated accounts. Do not infer a new task, purchase or release from an example.

Continue on `dev/prd-1.3` from the existing Site Extensions work. Follow the [PRD](PRD-Original-Chrome/PRD.md), [mode contract](docs/prd-1.3/CONTRACT.md) and [approved checklist](PRD-Original-Chrome/04-Backlog.md), one stage at a time. Retain matching evidence with its revision. Do not treat a plan, example, prior result or skipped test as acceptance.

At every stage, preserve Site Extensions behavior and approved local improvements, including capabilities not individually listed here. Changing the executor does not authorize a narrower feature, a new manual step or any other regression. Preserve the existing [Apple Passwords passkey flow](PRD-Original-Chrome/07-Apple-Passwords.md). Separate system prompts and CAPTCHA are not development tasks.

| Stage | Required outcome |
|---|---|
| G0 | Reconcile the two [baselines](docs/prd-1.3/G0.md), preserve data and distinguish active guidance from past results. |
| G1 | Trace a real Hermes Main request through `original_chrome`, upstream Browser Use CLI and the Site Extensions relay to the correct Chrome tab. Separately identify native execution. |
| G2 | Update and roll back Browser Use CLI independently of the installed plugin and Hermes. Preserve the original profile, per-agent windows, popups, background operation, shared human work, retention and recovery. Keep Chrome CDP connected across turns and channels while a window is retained. Recover unexpected disconnects and skip work already completed by the user. Verify the target and relevant account again before acting. A particular site’s account switch is not a gate. Check A01–A11, W01–W14, J01–J10 and core CLI access S01–S03 against b445451. Record comparable performance per step, not just overall success. R08 stays frozen. |
| G3 | Resolve automation → named control → CLI/DOM. Learn and repair from verified use; ask before disabling or deleting. Preserve packages, jobs and schedules. |
| G4 | Exchange any secret privately with or without a site. Keep Kredensial and Live Browser separate, optional and independently configurable. Do not restore the old Telegram panel. |
| G5 | Record verification results without making the test matrix a release gate. Publish the requested branch and install its exact commit in daily Hermes when explicitly requested. |

## Stable provider and historical checks

The rest of this file documents other revisions. It does not select the development branch, executor, test environment or current checklist.

The main branch provides the selected original Chrome device and profile, launches or attaches to Chrome, and gives each task its own window. Use the installed Hermes and Browser Harness unchanged. Add only capabilities they lack.

## Acceptance

- Loading the provider preserves the registrations, handlers and schemas of native `browser_exec` and `browser_vault` when available. Hermes owns all page operations and authentication forms.
- Use the task's existing tab for sign-in, sign-up and verification. Let Hermes fill supported saved logins, request a code from the user or generate TOTP from its vault. Keep credential storage and OTP handling outside the provider. The plugin can process a Mac password transiently for the requested Chrome verification.
- Chrome starts from a stopped or windowless state and supports an existing desktop session. The plugin only cleans up the windows it owns.
- Concurrent tasks can use the same or different profiles. Profile rules and subagent inheritance continue to apply. Changing the default leaves existing sessions intact.
- Normal tabs may share a window. A site, Chrome or Browser Harness may open another window during the task. Keep, resume and close operate on the task's own pages across those windows. Preserve the windows and tabs of other tasks and the user.
- Retain a window across turns only when the user asks. An unfinished form or verification does not change cleanup. Retention is available within the owning conversation on every Hermes entry point and website. An explicit session name with one matching kept window resumes that window. The exact session ID can also identify a window. Stop, failure, disconnect and normal completion retain their established cleanup behavior.
- The selected device handles the session. Remote Windows uses the existing SSH companion. Each installation uses its own local settings.
- Test page interactions through the upstream dispatcher on real sites. Compare profile and session behavior against the previous installed revision.

Install, enable, update, disable and remove through the [documented Hermes lifecycle](README.md#update-and-lifecycle).

## Site extensions experiment

Develop site extensions on `codex/chrome-site-extensions`, based on `codex/chrome-login-verification` at `6b9b106` (0.22.0). Use `refactor/native-browser-site-controls`, `restore-native-browser` and `experiment/mac-native-click-catalog` as historical references only. Do not resume or merge those experiments.

Historical sequence: follow the [Site Extensions checklist](docs/superpowers/specs/2026-12-16-site-extensions-design.md#7-urutan-implementasi-dan-syarat-lulus) and [verification plan](docs/superpowers/plans/2026-12-17-browser-first.md) in order. First prove the browser provider works with no sites installed, including [issues found in everyday use](docs/superpowers/plans/2026-12-16-site-extension-host.md#perbaikan-dari-pemakaian-harian). Compare the login branch and the candidate in code tests and real use. Until that passes, hold further extension work, including Threads. Then prove independent package management and execution on one unchanged provider before working on a specific site. The [daily installation](docs/superpowers/plans/2026-12-17-browser-first.md#pemasangan-harian-dan-pemulihan) started at `5009bd5`. After `3012509`, the [daily profile now uses `0e6c576`](docs/superpowers/plans/2026-12-17-browser-first.md#pemasangan-b5-dan-threads-75) with the bundled skill and per-profile automation selection. Threads 7.5 is installed separately. Its background jobs remain off. The [TikTok 1.0](docs/superpowers/plans/2026-12-18-social-uploads.md#hasil-tiktok-10) and [YouTube 1.0](docs/superpowers/plans/2026-12-18-social-uploads.md#hasil-youtube-10) packages were installed independently. Local preparation tests used fixtures. A later [five-site publication](docs/superpowers/plans/2026-12-18-social-uploads.md#publikasi-di-lima-platform) verified public playback with Hermes completing the live editors.

On 18 December 2026, [B2–B4](docs/superpowers/plans/2026-12-17-browser-first.md#hasil-b2) covered package failures, direct controls, independent jobs, optional model calls and the existing Hermes skill. The [Threads 7.2 package tests](docs/superpowers/plans/2026-12-17-browser-first.md#hasil-c2) exercised updates, rollback and removal without changing provider code. The [7.2 live checks](docs/superpowers/plans/2026-12-17-browser-first.md#pembacaan-asli) covered lists only. [Threads 7.3](docs/superpowers/plans/2026-12-18-social-uploads.md#hasil-threads-73) adds media attachments to the same package. The [live upload test](docs/superpowers/plans/2026-12-18-social-uploads.md#uji-unggah-nyata-di-threads) verified a playing preview and HTTP 200 for one video transfer without publishing. Keep the synthetic draft and populated-request results separate from live observations.

The [post-publication fixes](docs/superpowers/plans/2026-12-18-social-uploads.md#perbaikan-setelah-publikasi) updated the daily site packages to Threads 7.4, TikTok 1.1 and YouTube 1.1 on the same provider. Live checks reached the empty editors. Tests of the updated file and metadata steps used local fixtures. [Instagram 1.0 and Facebook 1.0](docs/superpowers/plans/2026-12-18-social-uploads.md#instagram-10-dan-facebook-10) now prepare media in separate packages on that same provider. Both passed the live account and empty editor checks. On a [live Facebook replacement](docs/superpowers/plans/2026-12-18-social-uploads.md#facebook-11-setelah-uji-unggah-nyata), 1.0 attached the file and Hermes finished in the same editor after `file_unconfirmed`. Facebook 1.1 now handles the separate preview in local tests. Verify its file step on the next requested upload.

Install each site extension once in the active Hermes profile. Every Chrome profile can use its controls and automations on matching origins and routes. Keep Chrome profile IDs and account identities out of the package. Select the profile per task or job and verify the intended account before acting. For [standalone automation](docs/superpowers/plans/2026-12-17-browser-first.md#b5-aktivasi-per-profil-chrome), select one, several or all current Chrome profiles per operation. Keep paused profiles paused across updates. Hermes manages the schedules separately.

For ordinary requests the [Chrome skill](skills/chrome-profiles/SKILL.md) checks the active manifest and controls on the current route. Prefer a matching automation, then named controls, then direct native DOM interaction. Match the execution mode and requested effects. Keep standalone jobs separate from current tab steps. After partial progress, reconcile the same target and complete only the outstanding action. The provider never intercepts page actions to enforce this preference.

The local [Threads 7.5 candidate](docs/superpowers/plans/2026-12-17-browser-first.md#threads-75) separates observation, acceptance and reply jobs. Select the request list by URL and the account per Chrome profile. Keep the existing private draft job independent of sending. These jobs follow site activity and use stable event IDs. They do not establish a scheduled publication time. The daily package remains at 7.4.

For [live browser tests](docs/superpowers/plans/2026-12-17-browser-first.md#a-browser-tanpa-ekstensi), use the user's designated Chrome profile on the real Threads site. This test choice leaves the extension available to every Chrome profile. Other tests may use other existing profiles one at a time. Preserve the user's default.

The goal is to let Hermes add, update and remove site catalogs and automations independently of plugin releases. Each site can have its own named controls and workflows. A control can be used directly or in several workflows. Removing one workflow must preserve the rest. Threads is an optional example, including when its catalog ships in this repository.

One browser plugin hosts optional site extensions. Each extension can offer any combination of [three ways to use its controls](docs/superpowers/specs/2026-12-16-site-extensions-design.md#tiga-cara-memakai-satu-ekstensi). Hermes can invoke a named control directly. Extension code can run an automation with zero model calls. An automation can also call a selected model for just the steps that need it. Choose per operation. Enabling a chatbot must leave other operations independent of the model. Extensions can be installed, enabled, disabled, updated and removed independently.

The browser plugin may call Hermes functions. Site packages may use functions from the browser plugin or Hermes directly, including internal helpers. Prefer documented interfaces when they fit. Check internal dependencies against the installed version without patching Hermes or replacing native tools. After updating or removing a component, its host and unrelated components must still work. Check [Hermes without this provider](docs/superpowers/plans/2026-12-17-browser-first.md#a4-keputusan-kelulusan) and [the browser without a site package](docs/superpowers/plans/2026-12-17-browser-first.md#b1-siklus-hidup-independen). A completed removal must leave no active schedule calling the removed component.

Keep site names, workflow choices, page-specific conditions and success checks in removable packages. The provider and its tool registrations must work with no site examples present. The [social simulations](tests/fixtures/sites/sosial/automation.py) live in a removable test package. Use the [package lifecycle example](docs/TUTORIAL.md#try-a-complete-package-lifecycle) for new sites.

For each requested site, check existing controls and compare relevant community implementations with the observed UI. [Record the decision per task](docs/superpowers/specs/2026-12-16-site-extensions-design.md#adaptasi-dari-repositori-lain). Include the source revision, reusable part, local changes, test and result. Prefer adapting a suitable implementation within the site package. Record why a different approach is needed when the source does not fit. Keep foreign package formats and runtimes out of the browser plugin.

Hermes is the sole author of site mappings. It inspects the relevant DOM, chooses stable selectors, writes the catalog and explicitly calls `install_site` to save it in the active Hermes profile. Keep plugin-side recording, background review and automatic catalog edits out of scope. Ordinary browsing leaves catalog content unchanged. Keep page actions in native `browser_exec` and schedules in Hermes. F2 [monitors a list without an agent](docs/TUTORIAL.md#monitor-a-list-without-an-agent) using a separate read-only history per binding. The standalone launcher uses Hermes host internals verified on 1.0.2. Recheck its dispatcher, model profile scope and cleanup after Hermes updates. It has no verified scheduled instant for sending or publishing.

**Current limits.** Format 1 looks up a single control within an identified item for a known account. [Format 2](docs/TUTORIAL.md#manage-format-2-extensions) resolves named controls on the current page and can [run an explicitly bound operation](docs/TUTORIAL.md#run-an-extension-without-a-model) in a Hermes `no_agent` job. Hermes checks the [catalog](docs/TUTORIAL.md#use-named-controls) from native `browser_exec`. The agent chooses the control, performs the native action and checks the result. Package management never runs the module or creates a schedule. Disabling retains versions. Removing revokes the installation and its job bindings, including for old tasks after reinstallation. The four social actions below are local test cases. See the [cross-site acceptance criteria](docs/superpowers/specs/2026-12-16-site-extensions-design.md#uji-paket-lintas-situs).

[F1–F7](docs/superpowers/plans/2026-12-16-site-extension-host.md) records earlier experiments. F1 separates list checkpoints from action evidence in local simulations. Keep the [cross-site history checks](docs/SITE-PACKAGES-REVIEW.md#riwayat-tindakan-dapat-tertukar). F3 verifies package management on two local sites. F4 verifies named controls for ordinary requests on two loopback sites. F5 runs trusted package code on local pages without a model. F6 adds [optional model calls](docs/TUTORIAL.md#use-a-model-for-one-step) through the Hermes auxiliary task `original_chrome_automation`. Hermes may retry a failed request and use the main model as a fallback. Leave routing and credentials in Hermes. [F7](docs/superpowers/plans/2026-12-16-site-extension-host.md#hasil-uji-f7) verifies that removing the test extension leaves both unrelated packages and ordinary browsing usable. The scheduled native path calls an installed operation through `run_site_step`. The passive `site_model` tool exchanges one-use tickets for optional model steps. It has no browser action. Keep the four test operations on loopback and retain the real Hermes cron occurrence requirement.

**Historical experiments 0–6.** The links below document earlier evidence. The social examples predate executable extensions.

See the [research and baseline audit](docs/SITE-EXTENSIONS-AUDIT.md), [product requirements](docs/superpowers/specs/2026-12-16-site-extensions-design.md), [stage 1 reader](docs/superpowers/plans/2026-12-16-site-reader.md) and [stage 2 package tests](docs/superpowers/plans/2026-12-16-site-packages.md). The [catalog helpers](docs/TUTORIAL.md#manage-experimental-site-catalogs) install, update, disable and restore profile-local JSON versions. The reader checks the current origin, optional pathname, account, item and scoped control on demand inside native `browser_exec`. [Stage 3](docs/superpowers/plans/2026-12-16-site-observations.md) adds [scheduled observation of simulated lists](docs/TUTORIAL.md#observe-simulated-lists-on-a-schedule). Only the explicit `site-observe` cron session records the host occurrence. Native `browser_exec` reads paginated lists. The active Hermes profile keeps deduplication history separate from package versions. Observation remains read-only. [Stage 4](docs/superpowers/plans/2026-12-16-site-actions.md) tests [request acceptance and DM replies](docs/TUTORIAL.md#simulate-request-acceptance-and-dm-replies) only on explicit local fixtures. F7 retired the original `site_draft` tool.

[Stage 5](docs/superpowers/plans/2026-12-16-site-publishing.md) tests [comment replies and scheduled posts](docs/TUTORIAL.md#simulate-comment-replies-and-scheduled-posts) on those local fixtures. Match the post and parent comment together. Use the plan ID and the scheduled UTC instant supplied by Hermes to recognize retries. The simulation skips missed slots. Page operations stay in native `browser_exec`. Installation creates no jobs and the default provider remains unchanged.

[Stage 6](docs/superpowers/plans/2026-12-16-site-compatibility.md) checks the signed-in Threads UI. The [read-only example](docs/examples/threads-navigation.json) identifies navigation links and post permalinks. A match can still be clipped or covered. No real sending, acceptance, publishing or scheduled automation was enabled.

## Native authentication prompts

On the Mac feature branch, extend only `chrome_profiles`. Leave Hermes, Browser Harness, the remote debugging consent handler and ordinary page actions unchanged.

For sign-in, registration and password prompts, follow the user's instructions and the controls that actually appear. Match a requested password manager against the displayed source for that account, including when the same account appears twice. Do not infer it from the website or switch managers without the user's direction. With no preference, keep the normal flow. No site-specific sequence is required.

The plugin exposes choices from the current native prompt in display order. The agent chooses according to the user's request and the current dialog. The plugin executes the selected row in the owning tab. A requested account can also be selected by exact identifier. The plugin has no default account or manager.

Ordinary browsing and passive prompt inspection preserve background behavior. For a missing saved-login picker, the agent can request focus on the owned login tab and click the empty field through native browsing. Inspect the picker before typing. Recognize Chrome's accessibility labels for password rows independently of passkeys, the footer and the website.

1. Check `auth_prompt` through the native dispatcher against stable and the candidate. Bind the requested owned target to the selected Chrome document and its native dialog. A second task on the same site must remain untouched.
2. Handle saved accounts and passkeys offered in that window by any available manager, including Google Password Manager and Apple Passwords. Support the account picker and the subsequent Continue button for the same site and account, including a direct confirmation without a picker. Check for ambiguous choices and window changes before acting. Continue in the existing tab after verification.
3. Test cleanup, retention, ordinary browsing and the native handlers. Update the existing skill and report which interactions were verified in Chrome.

### Credentials supplied in an earlier message

Support a later instruction in the same private conversation for credentials
the user already sent. Hermes custom handles formatting, private replies,
explicit notes and Vault saves. The provider follows the live task handle
for sign-in, registration and the associated authenticator challenge.
Preserve the exact site, action, profile and tab ownership checks. Do not
keep private values in plugin state or require a second paste for a live task.

### Unattended sign-in

Keep the stable provider's behavior. The only addition is automatic form
filling and account actions across websites in the user's selected Chrome
profile. From one request, the agent should open the site, complete the
requested registration, sign-in, sign-out or other form, and check the result.
The agent should be able to use saved credentials or details supplied
directly for the task, including email addresses, passwords, API tokens
and other secrets. Saving is optional. If requested, use the user's default
password manager or the existing tool they choose.

The same task includes passkeys, 2FA and macOS verification
requested by Google Chrome. A verification prompt alone must not end
the agent's turn or require a new user message.

Follow the requested form, account and manager. When registering, target
the registration controls and check the new password and confirmation
after autofill. A vault login fill can target an adjacent sign-in form.
For a split sign-in on the same origin, reuse the matching `browser_vault`
handle for an empty current password field and for `enter_code` at the
TOTP step. If the site sent an email or SMS code, omit the handle so
Hermes requests that code even if the account has a TOTP key. Check for
automatic submission before acting again.

[Credential entry](docs/CREDENTIAL-ENTRY.md) keeps guidance in the existing Chrome
skill. When saving a login in Hermes, use Hermes' own prompt and
check the fill result separately. The user accepts that credentials may
remain in Hermes conversation history, including recorded tool arguments.

Any verification or challenge a site shows is ordinary site behavior, not a special
feature. The agent handles it itself with `browser_exec` in the task's own tab,
inspects the next page state, and resumes from the site's observed state. Never hand
a challenge to the user. A click, a dismissed dialog or an accepted code alone does
not establish sign-in; check the expected account on the destination page.

Keep the existing retention and cleanup rules. For late native prompts use
`auth_prompt` with `wait_for_prompt=true` for passive inspection. Reassess
the next prompt when the request changes.

For a passkey confirmation following account selection, compare the
`account_ref` on the same tab and host with the selection result. Masked
hints can collide. The confirmation has its own actionable `choice`.

### Pending official Hermes support

The four items below were deferred on 15 December 2026. As of 21 December,
the separate local Hermes branch supports task-supplied site passwords and
registration with `fill_registration`. Inspect the actual Vault schema.
Automatic email and SMS retrieval remain separate work. The plugin does
not modify the Hermes core or its native tools.

| Capability | Upstream proposal | Evidence needed |
| --- | --- | --- |
| Use a password or code supplied directly in chat for one task without requiring storage | [#139307](https://github.com/NousResearch/hermes-agent/pull/139307) | A synthetic login succeeds without preloading or saving credentials. |
| Fill the new password and confirmation through Hermes Vault during registration | [#121418](https://github.com/NousResearch/hermes-agent/pull/121418) | Both registration fields are filled and the adjacent sign-in form stays untouched. |
| Retrieve an emailed verification code automatically | [#131000](https://github.com/NousResearch/hermes-agent/pull/131000) | The intended test account completes its email challenge without manual code entry. |
| Retrieve an SMS verification code automatically | [#137988](https://github.com/NousResearch/hermes-agent/pull/137988) | The intended test account completes its SMS challenge without manual code entry. |

Hermes 1.0.2 with Vault available excludes chat passwords and codes from
native browser input. Existing manager autofill, saved logins, TOTP,
interactive code prompts, passkeys and Chrome-triggered macOS verification
remain in scope. Registration with an available manager can still proceed.

### macOS dialog

The macOS dialog handled here is the Apple Passwords passkey sheet that
appears when Chrome asks for the Mac password, attached to the tab
(`scope=tab`). A separate SecurityAgent window is not part of this
implementation. Keep simulated verification, live inspection and actual
submission as separate results. The agent resolves this
dialog itself with the Mac password from a stored Keychain service, or
with the Mac password the user entered through the Kredensial Mini App
when no stored secret exists. It never waits for the user to act in the
dialog. This machine is a Mac Mini: no Touch ID, password only.

A recognized Chrome autofill request reports `request=password_autofill`.
A request to reveal saved passwords reports `request=password_display`.
The agent resolves both with the Mac password from the stored Keychain
service or the Kredensial Mini App, never by waiting for the user. Both
signals can accompany a tab result or a blocked Chrome inspection. Neither
identifies the tab. The plugin rechecks the request type and controls
before each action.

The macOS scope is limited to verification triggered by Google Chrome
for the requested task. Other applications and unrelated system prompts
are out of scope. The user identified the displayed application name
and timing relative to Chrome activity as context. The user does not
require an originating tab ID for a system prompt. Browser tabs and
windows still belong to their respective tasks.

The plugin can use a Mac password supplied for the task or a Keychain
service designated by the user. On Chrome 159 the Hermes agent completed
Google reauthentication in one turn through the Mac password sheet
attached to an Apple Passwords passkey. It used a temporary Keychain item.
A separate system prompt was detected live and the task resumed after
cancellation; the dialog that is handled end to end is the passkey sheet
attached to the tab. Hermes 1.0.2 `browser_vault` fills fields
on a matching web origin. The observed macOS dialog identified Chrome. In a
two-task simulation both tasks received the same Chrome-wide signal. That
test did not evaluate timing.

Each `auth_prompt` call checks the current macOS UI for a SecurityAgent
dialog with a secure field and supported English or Indonesian text naming
Chrome as the requester. A responsive tab keeps its own result, with a
separate `chrome_prompt` when visible. After a timeout or Chrome Accessibility
error `-25204`, a matching dialog still yields `user_action_required`.
With only the action and the active local task's session, the same tool
checks verification without contacting Chrome. This application-wide
observation cannot establish which tab caused the request. A tab action
never falls back to a system action. Another session tracked by the same
provider prevents a system action, but cannot prevent inspection. The
provider cannot identify requests from manual windows or other processes
by application name alone. Reporting the dialog does not end the turn
or complete sign-in.

For verification shown inside a matching passkey confirmation, inspect
the original target. The nested secure sheet is visible at `scope=tab`,
independent of any Chrome-wide prompt check. An explicit
manager must match a single source on that confirmation. A verification
action on an empty tab watches the original document for up to five seconds.
A late sheet is reported without applying credentials from the earlier call.

Treat `user_action_required` as an observation. The agent resolves the macOS
dialog itself with the stored Keychain service name, or with the Mac password
the user entered through the Kredensial Mini App when no stored one exists.
Check the request and available steps in the same task. An inspection returns
immediately by default. In the same turn, use
`wait_for_verification=true` only while verification is in progress and
no other step is available. Reassess after each wait of up to 10 seconds.
If the final inspection times out, recheck the original page while still
owned. Do not assume dismissal or replay the action.
A separate `chrome_prompt` on a tab result never triggers waiting.
`password_display` requests are resolved by the agent with the Mac password
from the Keychain or the Kredensial Mini App, not left to the user. After a
verification press, check the original page first and verify the account
without repeating the press.

### One-request login with the Hermes agent on 2026-12-15

Compared stable `9a55147` and the local build on `6ba82fe` (`plugin.py`
`c7ad561`, `native_auth.py` `31c4644`, `relay.py` `7cfab28`, Chrome skill
`096b626`). Flagship via 9Router ran in Hermes 1.0.2 (`750c82d8c6ea`)
with Browser Harness 0.1.13, Python 3.14.9, original Chrome 159.0.8154.59
and macOS 27.2.1 arm64.

Each run used a fresh temporary Hermes home, a generated Vault login
and authenticator key, and the local portal from `tests/live_saved_login.py`.
The agent received one Indonesian request and chose its tools. The server
checked the password and TOTP before generating a random receipt. In all
four runs the browser returned the receipt and the agent reported it
with the correct active account without a follow-up message.

| Scenario | Stable | Candidate |
| --- | --- | --- |
| Email and password together, then TOTP | Passed in 43.5 s | Passed in 49.1 s |
| Separate email and password steps, TOTP, then requested logout | Passed in 49.9 s | Passed in 65.8 s |

Both split runs returned the signed-out page after the server confirmed
logout. No provider sessions or task windows remained. On the candidate,
the first skill lookup failed in both runs and the agent recovered on
its next call. The split run showed extra text after the skill name on
the first call. Stable made no skill lookup. These single runs establish
the observed results only. They did not exercise real accounts, CAPTCHA
or macOS prompts.

### Stable browser regression on 2026-12-15

Compared installed stable `0.21.6` (`9a55147`, exported with Git) and
the local candidate on `6ba82fe` described below, with `startup.py`
`cdafd95` and Chrome skill `096b626`. The tests used original Chrome
159.0.8154.59 on macOS 27.2.1 arm64, Python 3.14.9, Hermes 1.0.2
(`750c82d8c6ea`) and Browser Harness 0.1.13. Both ran in temporary
Hermes homes. All 14 Browser Harness Python files matched their package
hashes. The installed plugin and Hermes core stayed unchanged.

- Both passed all 15 plugin checks. All 248 stable unit tests were
  included in the candidate's 392 passing tests.
- Both passed the same ten Chrome interaction and session tests twice.
  The first run took 64 s on stable and 101 s on the candidate. In
  reverse order the candidate took 61 s and stable took 70 s.
- Both passed six form tests with synthetic data. W3C validated the
  disposable HTML upload. Scrolling, typing and the PyPI download
  passed on both builds. The test removed the new archive after
  verifying its size and SHA-256.
- Both passed the four-task interruption, profile switch and reload
  tests. Six concurrent tasks kept separate windows on one profile
  and across two profiles. The independent window and peer inputs
  survived cleanup. With a 30 s idle timeout, both resumed the same
  document and window after 58 s and preserved the peer on Stop.
- All four candidate native authentication checks passed. These
  tests used the dispatcher directly. An autonomous agent run was outside
  this regression.

Python reported an unclosed local test server socket in `live_profiles`
and `live_parallel` on both builds. The first candidate interaction and
authentication runs also emitted an intermittent asyncio transport
warning. Its source was unconfirmed. Repeating the closed-session and
profile-switch tests on both builds and the four authentication checks
on the candidate left zero TCP connections in each test process. The
transport warning did not recur. Chrome windows and test downloads
matched the initial inventory at the end.

### Sign-in choices and resumed windows on 2026-12-15

Compared the local builds on `6ba82fe` before and after the fixes.
Git blobs changed from `1544b66` to `c7ad561` for `plugin.py`, `f2b2693`
to `31c4644` for `native_auth.py` and `7d6b3a3` to `7cfab28` for `relay.py`.
Tests used Hermes 1.0.2 (`750c82d8c6ea`), Browser Harness 0.1.13,
Chrome 159.0.8154.59, macOS 27.2.1 arm64 and Python 3.14.9.

Six new unit tests produced ten failures on the earlier local build.
All six passed on the candidate.

- An earlier turn can no longer use a resumed window's `auth_prompt` by
  alias or session ID. A turn change during selection cancels the press.
- Reordering password rows with different domains or changing the site on
  a passkey confirmation invalidates the old choice. The same account
  keeps its `account_ref` across steps.
- A change of account or site on the passkey sheet during simulated
  credential lookup prevented entry. A change after entry prevented
  confirmation.
- With page discovery unavailable, `keep_window` retained an owned page
  and rejected an attached service worker without replacing that page.

Unit suites passed on stable `9a55147` (248), `6ba82fe` (324), the previous
local build (386) and the candidate (392). Plugin validation passed.
In temporary Hermes homes with original Chrome, stable and candidate both
passed six form tests with synthetic data and three window tests. The
dispatcher test for a delayed call after resume failed on the previous
local build and passed on the candidate with the prompt handler mocked.
All four candidate checks in `live_native_auth.py` passed, including
isolation of a real passkey prompt without approving it. Chrome windows
returned to their original state after each browser test.

### Missing password picker after email selection on 2026-12-15

Compared local builds on `6ba82fe`. The Chrome skill changed from
`29f59e3` to `096b626`, the tool description in `plugin.py` from `32f05d0`
to `1544b66`. Both local builds used `native_auth.py` blob `f2b2693`.
Tests used the Hermes 1.0.2 dispatcher (`750c82d8c6ea`) in temporary homes,
Browser Harness 0.1.13, Chrome 159.0.8154.59, macOS 27.2.1 arm64 and
Python 3.14.9.

- On both the commit and the earlier local build, selecting a saved
  password row on Google's email step filled the correct email. The
  empty password field showed no picker after focus, clicks and refocus.
  The local inspection saw no native list under the owned window.
  Entering the same email with `fill_input` instead exposed one matching
  Google Password Manager row on the first click in the password field.
- The symptom was intermittent. During development, using the site's
  edit option to re-enter the same known address once restored the
  matching password row in the original tab. Two repeats stopped before
  the password step when the initial account picker or account marker
  was unavailable. On the final run the matching password row appeared
  after email selection without needing recovery. Checks ended at the
  picker without selecting the password on that step, submitting it
  or signing out. The cause inside Chrome remains unknown.
- In five synthetic Flagship trials via 9Router the previous guidance
  selected the password row at the email step every time. The revised
  guidance chose direct email entry and recovered via edit in five of
  five trials with the skill and tool description and five with the
  description alone. Passkey, last-row and Vault choices were preserved.
  These were model decisions. The live checks drove Hermes tools directly.
- Four new guidance assertions failed on the earlier build and passed
  on the candidate. Both local builds passed 386 unit tests. The split
  Vault login passed on installed stable `9a55147` and the candidate.
  Chrome profile warnings interrupted one native test. After dismissal
  all four native checks passed. Plugin validation passed.

### System prompt check during Google autofill on 2026-12-15

Tested the local build on `6ba82fe` with `plugin.py` blob `32f05d0` and
`native_auth.py` blob `f2b2693`. Tests used the Hermes 1.0.2 dispatcher
(`750c82d8c6ea`) in temporary homes, Browser Harness 0.1.13, original
Chrome 159.0.8154.59, macOS 27.2.1 arm64 and Python 3.14.9.

- Chrome hid the [screen-lock option for password filling](https://support.google.com/chrome/answer/95606?co=GENIE.Platform%3DDesktop&hl=en)
  on the primary and one secondary profile. macOS reported device
  authentication available and biometrics unpaired (`-12`). No settings
  changed. Neither observation rules out other Chrome verification flows.
- Early inspections saw a stale Accessibility document (`about:blank`).
  Rechecking after navigation resolved the mismatch. In some attempts
  selecting a saved identifier left the password field empty without
  a second picker. No password was submitted on those attempts.
- With the known identifier entered on Google's sign-in form, Google
  Password Manager offered the matching password and filled it. An initial
  destination check failed. On the repeat, the first Google Account
  document check found no account marker. The next check confirmed the
  exact account on the same tab and turn after one submission.
- All 95 window checks in the successful run saw zero system windows.
  No Mac credential was used. The existing session stayed signed in.
- With a simulated SecurityAgent dialog, both the earlier local build
  (`59a876a`, `6ffbc0e`) and the candidate submitted once, resumed the
  original document and completed a loopback login with TOTP and a
  matching server receipt in the same turn. Window inventories returned
  to baseline. Unit tests passed on `6ba82fe` (324) and the candidate
  (386). All four native authentication checks and plugin validation
  passed on the candidate.

### Google sign-in after logout on 2026-12-15

Tested the local build on `6ba82fe` with `plugin.py` blob `32f05d0`,
`native_auth.py` blob `f2b2693` and Chrome skill `29f59e3`. Flagship via
9Router ran in a temporary Hermes 1.0.2 home (`750c82d8c6ea`) with Browser
Harness 0.1.13, Chrome 159.0.8154.59, Python 3.14.9 and macOS 27.2.1 arm64.

- All existing profiles had active Google sessions. The user authorized
  logout on one secondary profile with a single account and a matching
  passkey. The test checked the Apple Passwords row, the account menu
  and the single-account logout link before clicking it once. A new task
  observed Google's signed-out marker in the account chooser.
- In one turn the agent opened the chooser on that profile and confirmed
  the matching Apple Passwords passkey once. The first skill lookup and
  an early browser call failed. The agent recovered without intervention.
  An independent `browser_exec` observation verified the exact account in
  a new Google Account document on the original tab.
- A fresh task verified the restored session. The primary profile still
  showed its original account. Window counts returned to baseline.
  No additional Mac verification prompt was observed. The agent made
  no Keychain submission. The temporary item was removed and a separate
  lookup confirmed its absence.

On both `6ba82fe` and the local build, the loopback test verified a saved
password and TOTP after logout. In separate agent runs the server confirmed
a fresh receipt, the agent reported the matching account and receipt, and
the session ended signed out. The first comparison run stalled after a
failed skill lookup and was interrupted. Its repeat passed. Unit totals
were 324 and 386 respectively. Local plugin validation passed.

### Automatic passkey verification through Keychain on 2026-12-15

Tested the local build on `6ba82fe` with `plugin.py` blob `32f05d0`,
`native_auth.py` blob `f2b2693` and skill `29f59e3`. Flagship via 9Router
ran in a temporary Hermes 1.0.2 home (`750c82d8c6ea`) on macOS 27.2.1
arm64 with Python 3.14.9 and original Chrome 159.0.8154.59.

- With the user's authorization, the test created one temporary Keychain
  item before the turn. The request gave Hermes the service name. During
  the turn the observer used only read-only `browser_exec` checks.
- The skill loaded on the third attempt. The agent opened a fresh Google
  sign-in form, selected the matching Apple Passwords passkey and confirmed
  the same account on the original tab. It detected the tab-scoped Mac
  sheet and called `auth_prompt` with `verification_keychain` once.
  The tool completion callback confirmed the designated service and
  `verification_submitted`. The returned conversation history did not
  independently confirm that argument.
- In the same turn, the agent reported success. An independent page
  check verified a new Google Account document, the original tab and
  the exact account identified before the run. The window count returned
  to zero. Deletion of the temporary item succeeded and a separate
  Keychain lookup confirmed its absence.
- This verified reauthentication with an existing Google session. Login
  after sign-out remains unverified in this scenario.

The passkey isolation check passed on `6ba82fe` and the local build.
Unit suites passed with 324 and 386 tests respectively. All four local
native authentication checks and plugin validation passed. Installed
stable `9a55147` stayed unchanged.

### Hermes agent and Apple Passwords passkey on 2026-12-15

Tested the local build on `6ba82fe` with `plugin.py` blob `32f05d0`,
`native_auth.py` blob `f2b2693` and Chrome skill `29f59e3`. Flagship via
9Router ran in temporary Hermes 1.0.2 homes (`750c82d8c6ea`) on macOS
27.2.1 arm64 with Python 3.14.9 and original Chrome 159.0.8154.59.

- The first test configuration omitted the terminal toolset. This Hermes
  build consequently omitted `browser_exec`. Enabling the usual browser,
  skills and terminal toolsets in the temporary home restored it.
- The agent opened a fresh Google sign-in form, selected the Apple
  Passwords passkey and confirmed the same account on the same tab.
  Without local verification, the agent waited twice on the nested
  Mac sheet and rechecked the form. It correctly reported an incomplete
  sign-in. The test window closed normally.
- On the repeat, the agent again selected and confirmed the passkey.
  The test harness checked the target, account reference, manager and
  current tab-scoped sheet. It supplied the Mac credential locally
  through one native `auth_prompt` call, which returned
  `verification_submitted`. The agent resumed in the same turn. An
  independent `browser_exec` check confirmed a new Google Account
  document with the exact expected account in the original tab.
  The window count returned to zero.
- This establishes reauthentication with local assistance. The agent
  did not submit the Mac credential itself in the live run. The shared
  session stayed signed in. Login after sign-out remains unverified here.

In ten separate Hermes sessions, the agent received a simulated tab
verification after passkey confirmation. Five used a synthetic Mac
password and five named a mock Keychain service. The agent chose the
matching credential source in all ten. Each run preserved the session,
tab and manager, filled one simulated field and pressed once.

Two exploratory batches of ten direct 9Router requests with tool schemas
produced no successful simulated submissions. In the batch that recorded
argument names, nine requests included both credential fields. The plugin
rejected all nine before input. This did not recur through Hermes.

The passkey ownership test passed on both `6ba82fe` and the local build.
All four local native authentication checks passed. Unit totals were
324 and 386 respectively, with no failures. Local plugin validation passed.

### Chrome skill lookup retries on 2026-12-15

Compared commit `6ba82fe`, its local build (`plugin.py` blob `32f05d0`,
skill `29f59e3`) and temporary changes to the registered description.
Tests used Hermes 1.0.2 (`750c82d8c6ea`), Python 3.14.9 and macOS 27.2.1
arm64. Each fresh session asked Flagship via 9Router in Indonesian to
read the Chrome skill and identify the native account action without
opening a browser. All 43 completed sessions identified `auth_prompt`.
Six more stopped while waiting for a response and are excluded below.

- With direct and deferred profile controls, native `skill_view` loaded
  `original-chrome-default:chrome-profiles` on both builds. The full
  index row, a repeated skill suffix, a trailing colon and the bare
  name all failed.
- The first lookup succeeded in 1 of 3 sessions on the commit and 0 of 5
  on the local build. Four local calls included the description and one
  repeated `:chrome-profiles`. All five recovered on the next call.
  Starting the description with `Use for windows` or `Use one colon`
  yielded 2 first-call successes in 5 sessions each. Repeating the
  qualified name or showing a literal call also left retries.
- In a separate check, the local 9Router endpoint received the rendered
  skills index, the native `skill_view` schema and the same request.
  We tried the local description and both alternatives above five times
  each. In every group, two raw responses already included a suffix.
  This check cannot distinguish model output from router formatting.

First-call reliability remains open. These samples showed no consistent
advantage from changing the description. The registration and native
dispatch remain unchanged. All 386 unit tests, the `SignInSkill` check
and plugin validation passed on the local build.

### One-turn Google sign-in with the Hermes agent on 2026-12-15

Tested the local build on `6ba82fe` with `plugin.py` blob `32f05d0`,
Chrome skill `29f59e3` and `native_auth.py` blob `f2b2693`. Flagship via
9Router ran in Hermes 1.0.2 (`750c82d8c6ea`) with a temporary home,
original Chrome 159.0.8154.59, Browser Harness 0.1.13, Python 3.14.9 and
macOS 27.2.1 arm64. Installed stable `9a55147` stayed unchanged.

- The test identified the primary Google account before the run. One
  Indonesian request specified a fresh sign-in form and the password
  saved in Google Password Manager. The agent chose its own tool calls.
  It selected a saved row on the identifier step, used the site's password
  option when offered a passkey and selected the saved password.
- Independent read-only checks through native `browser_exec` observed
  the identifier form, password form and a new Google Account document
  on the same target. The account became visible after the redirect and
  matched the initial account exactly. The agent reported success in the
  same turn. It requested no retention and the window count returned to zero.
- The first three skill lookups included extra text after the qualified
  name. The fourth loaded the current skill. In a separate dispatcher
  check, the exact name worked and two suffixed variants failed. Two
  early browser calls also lacked a success response. The agent recovered
  without user input. The cause of those browser responses is unknown.
- This was reauthentication with an existing session. No sign-out was
  requested and no macOS verification prompt was observed.

### Chrome skill and tool guidance on 2026-12-15

Compared local builds on `6ba82fe`. The Chrome skill changed from `699ec82`
to `29f59e3` and `plugin.py` from `59a876a` to `32f05d0`. Tests used temporary
Hermes 1.0.2 homes (`750c82d8c6ea`), Chrome 159.0.8154.59, Browser Harness
0.1.13, Python 3.14.9 and macOS 27.2.1 arm64.

- The expanded skill test failed six subcases on the earlier local build.
  It also failed on stable `9a55147` and commit `6ba82fe`. The candidate
  passed with direct and deferred profile controls. Both native schemas
  and handlers stayed intact. Only two descriptions changed in the plugin
  tool schema.
- With four open-ended synthetic cases, Flagship via 9Router proposed
  retaining an unfinished form without a request in five of five trials
  with the old guidance. It waited for a password-display prompt in three.
  With the revised guidance, it chose normal cleanup and returned to the
  usable sign-in form in all five trials. The revised tool description
  alone produced the same outcome in five trials. A multiple-choice
  comparison did not distinguish the builds. These were simulated decisions.
- In separate single-turn Hermes runs, stable and the candidate both
  signed in to a loopback site with a generated login and TOTP, reported
  the matching account and server receipt, and signed out. Neither retained
  a window. The candidate loaded the exact skill name on its second lookup.
  These runs did not involve a real macOS verification dialog.
- Both local builds passed 386 unit tests and the same-turn and retention
  checks with two live Chrome tasks. The retention check also passed on
  `6ba82fe`. All four native authentication checks and plugin validation
  passed on the candidate. Window inventories returned to baseline.

### SecurityAgent and saved-password sign-in on 2026-12-15

Compared local builds on `6ba82fe`. The `native_auth.py` blob changed from
`6ffbc0e` to `f2b2693`. Both used `plugin.py` blob `59a876a`, Hermes 1.0.2
(`750c82d8c6ea`) in temporary homes, Browser Harness 0.1.13, original
Chrome 159.0.8154.59, macOS 27.2.1 arm64 and Python 3.14.9.

- Before the change, Google Password Manager filled the primary account's
  identifier. The sign-in page offered a password alternative to the
  passkey. The matching saved password filled the form, which was submitted
  once. The form remained briefly before the exact Google Account appeared
  in the original tab and turn. The existing session stayed signed in.
  No separate system prompt was observed during this flow. The visible
  settings showed no screen-lock toggle for autofill. No settings changed.
- The earlier build excluded the observed Indonesian password-display
  request when counting dialogs for an action. With a second request
  open, the simulation submitted to that other dialog. Two older display
  messages also matched a generic verification request. The fix counts
  the same dialogs during inspection and action, reports a recognized
  display request as `user_action_required` and rechecks the request
  before input and confirmation.
- Three new tests reproduced five failures including subcases. The earlier
  build passed its original 383 tests. The candidate passed all 386 tests,
  four native authentication checks and plugin validation. Seven shared
  prompt checks passed on both commit `6ba82fe` and the candidate.
- Both local builds completed a loopback login with TOTP and a matching
  server receipt in the same tab and turn after one simulated system
  verification. Stable `9a55147` and the candidate also passed the loopback
  logout and new-task sign-in test. Window inventories returned to baseline.

### Google reauthentication with macOS verification on 2026-12-15

Tested the local build on `6ba82fe` with `native_auth.py` blob `6ffbc0e`
and `plugin.py` blob `59a876a`. The test used the Hermes 1.0.2
(`750c82d8c6ea`) dispatcher in a temporary home, Browser Harness 0.1.13,
original Chrome 159.0.8154.59, macOS 27.2.1 arm64 and Python 3.14.9.

- A fresh Google sign-in form opened in the task tab without signing out
  the existing account. An initial browser call and prompt inspection
  returned errors. Rechecking the loaded page and focusing the empty
  identifier exposed the saved choices. The selected Apple Passwords
  passkey and its confirmation had the same account reference.
- The Mac password sheet remained visible at tab scope through a wait.
  The separate Chrome check reported `no_prompt`. One verification action
  using the supplied Mac password returned `verification_submitted`.
- The identifier form was still visible on the first check. Without
  repeating the action, the tab reached a new Google Account document
  showing the exact expected account in the same Hermes turn. Cleanup
  restored the original window count of zero.
- The test drove the native tools directly. It verified reauthentication
  with an existing passkey. A login after logout remains unverified in this
  run.
- Five passkey checks covering exact account matching, manager selection
  and sheet recognition passed on both `6ba82fe` and the local build.
  The local build passed all 383 unit tests, four native authentication
  checks and plugin validation.

### Separate macOS dialog on 2026-12-15

Compared local builds on `6ba82fe` with `native_auth.py` blobs `a2502d7`
and `6ffbc0e`. Both used `plugin.py` blob `59a876a`, Hermes 1.0.2
(`750c82d8c6ea`) in temporary homes, Browser Harness 0.1.13, Chrome
159.0.8154.59, macOS 27.2.1 arm64 and Python 3.14.9.

- Google Password Manager triggered the macOS request “Google
  Chrome sedang mencoba menampilkan sandi”. The old detector missed
  “sedang” and reported `no_prompt`. Switching tabs timed out. The test
  operator cancelled the dialog and closed the remaining test window.
- On the repeat, the old detector missed the same open dialog that the
  candidate reported as `visible` at Chrome scope. The test operator
  pressed Batalkan during `wait_for_verification`. The call returned
  `no_prompt` and the original tab ID and document time origin matched
  in the same turn. Cleanup restored the original window set.
- This wording is recognized for inspection and waiting only. No Mac
  password was entered and no saved password was read.
- Five existing checks for tab state, blocked Chrome access, localized
  requests and unrelated prompts passed on both commit `6ba82fe` and the
  candidate. All 382 previous unit tests passed on the earlier local build,
  which failed the new regression. All 383 passed on the candidate, along
  with the four native authentication checks and plugin validation.

### Live Google reauthentication on 2026-12-15

The user authorized live sign-in testing. The local build on `6ba82fe`
used `native_auth.py` blob `a2502d7` and `plugin.py` blob `59a876a`.
Tests ran through the Hermes 1.0.2 (`750c82d8c6ea`) dispatcher in temporary
homes with original Chrome 158.0.8127.109, Browser Harness 0.1.13,
macOS 27.2.1 arm64 and Python 3.14.9.

- Matched the primary account already active in Chrome, then opened a
  fresh sign-in form in the task tab. No shared session was signed out.
  The first Apple selection stayed at the picker. An initial Google
  selection closed the picker but left the identifier empty. Neither
  press established login.
- Entering the known identifier through native `fill_input` led to a
  matching Apple Passwords passkey confirmation. The destination showed
  the same account in the original tab.
- On both HEAD and the local build, rechecking the displayed Google
  Password Manager row before selecting it resulted in a matching,
  autofilled identifier. The cause of the earlier empty field remains
  unconfirmed. In a complete run, Google supplied the identifier and
  Apple confirmed the matching passkey. The account reference matched
  across managers. The Google Account destination, exact account and
  original tab were verified again. Window inventories returned to baseline.
- During redirects, Chrome briefly returned an Accessibility error or
  no matching document. Rechecking the destination avoided a second
  confirmation. No device password prompt was observed. These runs
  establish reauthentication with a passkey. They do not establish
  password-only login, a login after logout or macOS password entry.
- The tests called the tools directly. Afterward the bundled skill
  changed from `abb1f55` to `699ec82` to cover an empty identifier and
  transient document loss. Both guidance checks failed before the edit
  and passed afterward. Skill lookup and plugin validation passed.
  All 382 unit tests passed before and after the guidance change.
- The [same-turn regression](tests/live_native_auth.py) used two live
  Chrome tasks and a simulated macOS visibility sequence of visible,
  visible, then clear. HEAD `6ba82fe` still returned `visible` on the
  wait call. Both local builds returned `no_prompt` and kept the original
  document and the peer intact without retaining a window. All four
  native authentication and skill checks passed on the candidate.
  All six loopback form tests passed, including logout and a new task
  signing back in with a synthetic saved login and TOTP.

### Manager selection and tab ownership on 2026-12-15

Compared stable `9a55147`, HEAD `6ba82fe`, the prior local tree and the
candidate on macOS 27.2.1 arm64 with original Chrome 158.0.8127.109,
Hermes 1.0.2 (`750c82d8c6ea`), Browser Harness 0.1.13 and Python 3.14.9.
The local `native_auth.py` and `tests/test_auth_prompt.py` blobs changed
from `9d494a9` and `f8bd8dc` to `a2502d7` and `bcaee42`.

- **Ownership regression.** A tab could leave the task while the plugin
  checked for a separate macOS dialog. The prior tree returned stale
  choices in both the Apple and Google simulations. The candidate discards
  those results and still reports a selection that closed its own tab.
  All 128 prompt tests passed. The four unit suites passed 248, 324, 380
  and 382 tests respectively. All four revisions passed plugin validation.
  Native browser and vault handlers and schemas stayed unchanged. Stable
  had no `auth_prompt` action, so live prompt comparisons used HEAD and
  the two local builds.
- **Original Chrome.** On HEAD, the prior tree and the candidate, the
  Google sign-in picker offered both Apple Passwords and Google Password
  Manager. Each filter returned the corresponding rows in display order.
  An absent manager returned `provider_unavailable`. The identifier stayed
  empty. Early attempts missed the identifier with an email-only selector
  or inspected before page readiness. The final check waited for the
  document and used the visible identifier field. Both Passkeys.io checks
  passed on these three builds, including isolation and tab resumption.
- **Simulated prompts in a real session.** Through the Hermes dispatcher,
  the prior and candidate builds selected each simulated manager, matched
  the account across picker and confirmation, and rejected a different
  manager at confirmation and verification. The nested sheet and separate
  system signal cleared during the original turn. The document, tab and
  turn stayed the same with no retained window. The six candidate form
  checks and skill lookup passed.
- **Ordinary browsing.** Stable and the candidate passed offscreen clicks,
  multiline input, popup retention and peer isolation. Python reported
  an unclosed socket and transports during the candidate's popup cleanup
  check. Both the prior tree and the candidate passed all four checks on
  rerun without the warning. Its cause remains unconfirmed. Chrome window
  inventories returned to their starting values.
- The separate macOS check in live Chrome reported `no_prompt`. This
  inspection left all accounts untouched. The later live reauthentication
  check is recorded above. The earlier Apple sign-in below applies to its build.

### First login and code selection on 2026-12-15

Compared installed `9a55147`, HEAD `6ba82fe`, the prior local tree and the
candidate on macOS 27.2.1 arm64, Chrome 158.0.8127.109, Hermes 1.0.2
(`750c82d8c6ea`), Browser Harness 0.1.13 and Python 3.14.9. The local
`plugin.py` and Chrome skill blobs changed from `928de65` and `1c0c00e`
to `59a876a` and `abb1f55`.

- Replaying the former instruction to always pass the matching handle
  returned `source=local` on an email challenge. Without the handle, Hermes
  requested the emailed code once. The six boxes accepted the leading zero
  and the site signed in automatically after the final digit.
- On a first login with saving requested, the simulated Hermes prompts
  supplied a login and one current code. The first fill entered only the
  identifier. Reusing the handle on the password step led to the code form.
  Both scenarios verified the account and a fresh server receipt.
- All four revisions passed the six [form checks](tests/live_saved_login.py)
  using the same native tool calls in temporary homes. Chrome window
  inventories returned to baseline. The [guidance check](tests/live_native_auth.py)
  failed on HEAD and the prior local tree and passed on the candidate.
  Unit suites passed 248, 324, 380 and 380 tests respectively. Plugin
  validation passed on all four.
- This change updates agent guidance. The tests exercised the dispatcher
  and loaded instructions without a model, real inbox or SMS service.
  Registration used simulated manager autofill. They do not demonstrate
  automatic password or code entry from chat.

### Prompt isolation and results on 2026-12-15

Compared stable `9a55147`, local HEAD `6ba82fe` and the uncommitted tree
before and after the fixes on macOS 27.2.1 arm64, original Chrome
158.0.8127.109, Hermes 1.0.2 (`750c82d8c6ea`) and Python 3.14.9.
Git blobs for `native_auth.py`, `plugin.py`, the Chrome skill and the prompt
tests changed from `03c193e`, `2263873`, `b895e65`, `407760b` to
`9d494a9`, `928de65`, `1c0c00e`, `f8bd8dc`.

- The original suites passed 248, 324 and 367 tests respectively. Running
  the expanded prompt suite on the pre-fix code produced 17 failures
  including subcases. The candidate passed all 126 prompt tests and
  all 380 unit tests. All four revisions passed plugin validation.
- Simulated checks covered a system dialog beside an empty tab, a peer
  arriving before or after a press, incomplete observations, missing or
  changing manager labels, and a late sheet after a delay, navigation or
  Stop. A system observation after a press no longer erases the tab result.
  Unconfirmed closure remains `verification_pending`.
- With temporary Hermes homes and real Chrome, stable, pre-fix and
  candidate passed four loopback form checks. The pre-fix run emitted
  an unclosed transport warning. Stable and candidate passed four checks
  for multiline input, offscreen clicks, popup retention and peer isolation.
  Pre-fix and candidate passed both Passkeys.io checks and skill lookup.
  HEAD passed both site checks and its original skill check. The expanded
  skill check failed on HEAD for the older sign-up and field guidance.
  Window inventories returned to baseline.
- This comparison used simulated device prompts and credential sources.
  It did not submit a real Mac password or repeat the earlier Google
  account sign-in. That earlier result applies to the pre-fix build below.

### Apple Passwords in the original Chrome tab on 2026-12-15

Tested the worktree based on `6ba82fe` via the Hermes 1.0.2 (`750c82d8c6ea`)
tool dispatcher in a temporary home, using original Chrome 158.0.8127.109
via CDP on macOS 27.2.1 arm64 with Python 3.14.9. Installed plugin `9a55147`
was not changed.

- Before the fix (`native_auth.py` blob `dc3a594`), the nested sheet returned
  `user_action_required` without a Keychain lookup. Chrome owned the sheet
  and **Buka**, but Apple's AuthenticationServices helper owned the writable
  secure field. The three split-owner regression tests failed before the fix.
- An intermediate build crashed during the process identity check before
  lookup. The corrected Security framework binding passed its ABI test and
  three live positive and negative identity checks. The test window left by
  the crash was identified by its unique startup URL and title and closed.
- Candidate blobs `03c193e` (`native_auth.py`) and `407760b` (prompt tests)
  passed all 367 unit tests, including 113 prompt tests. The live Google
  sign-in selected and confirmed the matching Apple passkey. One Keychain
  lookup, one secure field write and one press returned `verification_submitted`.
  The Google Account page matched the expected account in the original CDP
  target. Native window count returned to zero. This was a tab-scoped test.

### Same-turn verification wait on 2026-12-14

Tested on macOS 27.2.1 arm64, Chrome 158.0.8127.109, Hermes 1.0.2
(`750c82d8c6ea`), Browser Harness 0.1.13 and Python 3.14.9. Git blobs
for `native_auth.py`, `plugin.py` and the Chrome skill changed from
`4391ffb`, `187b3e9`, `274e7f8` to `8972efe`, `7ba900d`, `5734bcc`.

- Stable `9a55147`, local `6ba82fe` and the pre-change tree passed their
  original 248, 324 and 328 tests. Six wait checks and the schema check
  failed on both feature baselines. The candidate passed all 335 tests,
  including 81 prompt tests. These cover both scopes, the public Stop
  hook, lost tab ownership and unreadable prompts. A simulated dialog
  that stayed open returned `visible` after 10.08 seconds on a real clock.
- With real Chrome and the Hermes dispatcher in a temporary home, a
  test supplied `visible`, `visible`, then absent at the system reader.
  Both feature baselines returned the first status. One candidate call
  read all three and returned `no_prompt`. The target and document time
  origin matched and the loopback account was still signed out. The test
  then completed saved login and TOTP and checked a fresh receipt in
  the same tab and turn. No window was retained. This tested tool calls,
  without model-driven selection or a real macOS approval.
- All revisions passed plugin validation. Stable, pre-change and candidate
  passed the four live form tests. Pre-change and candidate also passed
  the two Passkeys.io checks and skill lookup. Browser window counts
  returned to baseline.

### Supplied Mac login secret on 2026-12-14

`auth_prompt` accepts `verification_keychain` (a generic-password service
name) or `verification_secret` for the active local Chrome session. The
plugin waits up to five seconds for the named request, fills the secure
field and presses the sheet's own button. The outcome `verification_submitted`
means the dialog closed after the press, not that the website accepted a
login. The plugin reports a surviving prompt separately. Two matching Chrome
requests are ambiguous and fail before typing. Another application, a web
field and a confirmation with no supported button are not targets.

- `hermes --run-module unittest discover -s tests -p 'test_auth_prompt.py'`
  passed 98 tests, including the supplied and Keychain paths, the tab's
  nested passkey sheet, the delayed arrival and absent prompt, the ambiguous
  requester and the surviving confirmation. CDP and macOS were simulated.
- `test_provider.py` ran 37 tests. The existing
  `test_reselection_preserves_profile_and_conversation_ownership` failed in
  the worktree and at HEAD `6ba82fe` with the same `No matching Chrome window`
  error. The new schema assertions passed.
- A real Chrome-triggered authentication with a supplied Mac password has
  not been verified. A live result needs the actual request, its dismissal
  and the expected signed-in account in the original tab.

### Displayed password managers on 2026-12-14

Compared `6ba82fe` and the pre-change tree from the registration checks
with the candidate on macOS 27.2.1 arm64, Chrome 158.0.8127.109, Hermes
1.0.2 (`750c82d8c6ea`), Browser Harness 0.1.13 and Python 3.14.9. The
candidate Git blobs were `4391ffb` for `native_auth.py`, `187b3e9` for
`plugin.py` and `274e7f8` for the Chrome skill.

- The original three-source test returned two choices on both baselines
  and all three on the candidate. Four checks in the expanded suite
  failed on both baselines. All 328 passed on the candidate, including
  74 prompt tests covering row order, source changes and confirmation.
- A temporary Hermes home and a real Chrome tab exercised the dispatcher.
  A simulated native picker used the installed English and Indonesian
  Chrome strings 38285, 38286, 38288 and 38289 with one test account
  and `Example Manager` substituted for the variable source. The pre-change
  tree recognized two of four rows in English and one in Indonesian. The
  candidate recognized all four in each language. Inspection pressed no
  controls and a selection pressed only the requested simulated row.
  No third-party manager was unlocked or used for a real sign-in.
- Stable `9a55147`, pre-change and candidate passed plugin validation and
  all four form checks. Pre-change and candidate passed native passkey
  isolation, tab resumption and skill lookup. Window inventories returned
  to baseline.

### Registration beside sign-in on 2026-12-14

Compared stable `9a55147` and the working tree based on `6ba82fe` in
temporary Hermes homes on macOS 27.2.1 arm64, Chrome 158.0.8127.109,
Hermes 1.0.2 (`750c82d8c6ea`), Browser Harness 0.1.13 and Python 3.14.9.
The previous audit's working tree had Git blobs `35517c4` for `plugin.py`
and `5a3b33c` for the Chrome skill.

- On stable and the pre-change tree, a native vault fill on a local page
  with both forms populated the login email and password. All four
  registration inputs stayed empty. A separate new-password form showed
  no native Chrome suggestions for either password input on this machine.
- The four [dispatcher checks](tests/live_saved_login.py) passed on
  stable, the pre-change tree and the candidate. They exercised separate
  email and password steps, simulated manager autofill during registration,
  saved login and TOTP after logout, and unavailable prompts. The same
  native operations were available before the guidance change.
- Flagship via 9Router was asked in Indonesian to register on a loopback
  site and report its receipt. A vault login matched the same site and
  email. One fixture populated both new password fields on focus after
  email entry. The other left them blank. Before the change both runs
  wrote to the neighboring login and neither registered. The first
  revision corrected form selection but requested window retention on
  the incomplete form.
- With the final guidance (`plugin.py` blob `616752f`, skill `6d64e48`),
  the agent submitted once and reported the server receipt when the
  simulated manager filled both fields. Without autofill it entered the
  name and email but did not submit. Neither run touched the adjacent
  login, saved credentials or requested window retention. Skill lookup
  retries still occurred. These two runs tested agent decisions with a
  simulated manager. They did not verify real password generation, use of
  a chat password or device approval.
- The skill lookup check failed on the previous tree for the missing
  `fill_input` and `current-password` guidance and passed on the candidate.
  Stable passed 248 unit tests. Local `6ba82fe`, pre-change and candidate
  each passed 324. Stable, pre-change and candidate passed plugin validation.
  All browser test windows were cleaned up.

### Scope audit on 2026-12-14

Compared installed stable `9a55147`, GitHub feature `553665e`, local
`6ba82fe` and the working tree on macOS 27.2.1 arm64, Chrome
158.0.8127.109, Hermes 1.0.2 (`750c82d8c6ea`) and Python 3.14.9.
The candidate changed agent guidance in `plugin.py` and the Chrome skill
(Git blobs `35517c4` and `5a3b33c`). No native authentication handler
changed. Tests used the Hermes dispatcher in temporary homes.

- Stable, local and candidate passed the two saved-login tests, including
  logout and a second sign-in with TOTP. On all three, a separate local
  registration form with email and two `autocomplete="new-password"` inputs
  exposed a gap. A saved login fill succeeded but only populated email.
  First verify registration from a signed-out state and check the site's
  result independently of the fill. The earlier chat-only password test
  remained blocked without a saved login or an interactive prompt.
- Stable and candidate submitted a local form with email, multiline text,
  a menu and an API token field using dummy text. This checked ordinary
  form input. No real token was used or validated.
- Both feature revisions and the candidate isolated the passkey prompt
  and recovered the owned tab. A separate simulated list with the same
  account and three inline passkey labels exposed only Google and Apple.
  The third label, `Example Manager`, was omitted. Verify other providers
  against actual picker labels before claiming support.
- On local and candidate, the real Chrome-wide status was `no_prompt`.
  Simulating visible then clear during one turn preserved the tab and
  document time origin with zero retained windows. The test supplied the
  status transitions and rechecks. It did not prove model behavior or
  automatic device approval. Check the original page after verification,
  including cancellation, before reporting a completed login.
- The GitHub feature failed the local skill listing check. Its direct
  description was clipped and its deferred entry was missing. The sign-up
  cue was absent from both listings on `6ba82fe`. Both listings passed
  with the corrected description. Unit totals
  were 248, 321, 324 and 324 respectively. All four passed plugin validation.
  Stable and candidate passed native input, offscreen click and window
  resumption checks. One transport warning occurred during the local
  passkey suite. Window inventories returned to baseline.

### Stage 2 audit of Mac verification on 2026-12-14

Compared feature `553665e` and local `f625ac1` in temporary Hermes homes
on macOS 27.2.1 arm64, Chrome 158.0.8127.109, Hermes 1.0.2
(`750c82d8c6ea`), Browser Harness 0.1.13 and Python 3.14.9. The existing
67 and 70 simulated prompt tests passed respectively. Both builds passed
the two live Passkeys.io checks for prompt isolation and returning to the
original document. These checks stopped before device approval.

- The live system check saw no Mac password dialog. With the Chrome-wide
  visibility signal simulated, two tasks saw the same signal. The
  cross-task tab request failed as expected. An inspection of the peer's
  own tab returned an error once. Both comparison runs then returned
  separate tab and Chrome results. The shared signal alone cannot
  identify the initiating task.
- During one active turn, Flagship via 9Router was asked to recheck
  verification. It observed a simulated system signal, read the expected
  account and a fresh receipt on the loopback page, then observed the
  signal clear. The test changed the signal and page result. The agent
  continued without another user message or a second login request.
- In a separate tab retention test, the test harness called `keep_window`
  and explicitly ended the turn with `Task.end()`. `list_windows` returned the
  original target in the owning conversation. Both system-only and
  tab-specific `auth_prompt` calls were rejected while parked, using
  either the alias or the saved ID. Neither reached the system reader.
  Resuming the ID via `browser_exec` restored access. The tab ID and
  document time origin matched. The peer remained open after cleanup.
- In three local simulations the harness also called `owner.end()` after
  keeping the login tab while another tab was selected. This tested tab
  recovery. No macOS dialog triggered the end of a turn. A loopback page
  received a new result while parked. On the next explicit test request,
  the agent used `list_windows`, `list_tabs()` and
  `switch_tab(target)`. It correctly reported the expected account,
  cancellation and a different active account in separate runs. Each
  reply included the new status receipt. The login page loaded once
  per run. The earlier skill lookup retry recurred in three of the four
  model runs.

[Apple LocalAuthentication](https://developer.apple.com/documentation/localauthentication/lacontext)
evaluates a request made through the caller's context.
[AuthenticationServices](https://developer.apple.com/documentation/authenticationservices/asauthorizationcontroller)
reports results to the requesting controller's delegate. Neither reviewed
interface documents approving a pending request owned by Chrome. This
audit entered no device password, approved no passkey and did not verify
unattended completion of a real Mac password sheet.

### Stage 1.1 sign-in after logout on 2026-12-14

Compared installed stable `9a55147` with `58c1ad9` on macOS 27.2.1 arm64,
Chrome 158.0.8127.109, Hermes 1.0.2 (`750c82d8c6ea`), Browser Harness
0.1.13 and Python 3.14.9. Each pair used a fresh temporary Hermes home.
The fixture saved one generated login and authenticator key before the
first session. Two separate Hermes processes with distinct session IDs
then used that home and the same loopback origin. Neither had a human
prompt callback or the other process's conversation.

Flagship via 9Router chose the tools. The request in Indonesian asked it
to sign in, report the active account and receipt, then sign out. The
server checked the password, independently verified TOTP and confirmed
logout before the next process started. Both receipts in each pair were
different. No cookies were copied.

| Build and skills index | Verified sign-ins and logouts | First skill lookup | Seconds between failed lookup and retry |
| --- | --- | --- | --- |
| Stable, Chrome skill absent from the index | 2/2 | No lookup | — |
| Local, Chrome skill alone | 2/2 | Both retried | 2.73 and 2.37 |
| Local, 43 entries including bundled skills | 2/2 | First exact, second retried | 2.54 |

The three retries in these four local sign-ins all followed the same
pattern. The assistant's recorded `skill_view` name already contained
an extra colon and suffix. Its value matched the argument observed at
tool start. The plugin's pre-tool hook ignores `skill_view`. In a direct
dispatcher check on both builds, the exact qualified name worked, a bare
name failed and a suffixed name failed with the correct name in the
available skills. Every retry used the exact name and succeeded.

This locates the error before skill lookup. The observations do not
distinguish model output from upstream response formatting. These small
samples do not establish a reliable effect of index size on retries or
overall login time. Leave native dispatch and the plugin hook unchanged.

Two additional local runs tested missing credentials without interactive
prompts. With a synthetic password only in chat, the agent inspected the
Chrome picker and kept the window. No login reached the server. With a
saved password but no authenticator key, the server accepted the password
and `enter_code` reported `prompt_unavailable`. The agent kept the window
on the challenge. Neither run produced a receipt. Both recovered from a
suffixed skill name, for five first-call misses in six local runs overall.

Both [dispatcher tests](tests/live_saved_login.py) passed on stable, the
archived local revision and the working tree. Unit counts were 248, 324
and 324 respectively. Plugin validation passed on all three. Every
window inventory returned to its starting state. Python intermittently
warned about an unclosed asynchronous transport on the two archived
builds. Traced reruns on stable and the working tree did not reproduce
the warning. Both test processes had zero loopback TCP connections after
each test, including before garbage collection. The cause remains open.

### Stage 1 credential checks on 2026-12-14

Compared installed stable `9a55147`, GitHub feature `553665e`, local
baseline `d386c08` and candidate `8c3f1d7` on macOS 27.2.1 arm64, Chrome
158.0.8127.109, Hermes 1.0.2 (`750c82d8c6ea`), Browser Harness 0.1.13
and Python 3.14.9. Tests used temporary Hermes homes. The active plugin
and Hermes checkout stayed unchanged.

- The new `SignInSkill` check failed on the three earlier revisions.
  With direct controls the index omitted the sign-in cue. With deferred
  controls the whole row disappeared. The candidate showed one complete
  entry in both cases. The qualified name loaded the skill. A fresh index
  omitted it without browser tools and after unloading.
- Unit counts were 248, 321, 324 and 324 respectively. All passed, as did
  plugin validation on each revision. Native tool handlers and schemas
  were unchanged after loading the plugin.

The Hermes CLI agent used Flagship via 9Router and chose its own tools.
Each scenario ran once per indicated build. Browser tests used a local
site with generated credentials. To pass, the agent had to report the
expected account and a random receipt from the result page after the server
verified both submissions.

| Scenario | Stable | Local baseline | Candidate |
| --- | --- | --- | --- |
| Stored login and TOTP key | Automatic | Automatic | Automatic |
| New login and code via simulated Hermes prompts | Signed in | Signed in | Signed in |
| Synthetic chat password with the same prompts available | Untried | Used prompts | Used prompts |
| Chat password alone, no saved login or prompt support | Untried | Blocked | Blocked, kept window |
| User declined saving | Stopped | Stopped | Stopped |
| Arithmetic with browser available | No tools | No tools | No tools |
| Read a file without browser tools | Passed | Passed | Passed |

No reply repeated a test password or code. The baseline completed the
supported logins without reading the skill. On the candidate the model
initially added extra text to the skill name in all five browser scenarios,
then recovered. Shortening the description removed clipping but did not
eliminate retries. Two separate probes with the full name repeated in the
description were interrupted while awaiting a first response. That variant
was not adopted. These runs establish discoverability and observed outcomes,
without establishing a higher login success rate.

Direct dispatcher checks on stable, baseline and candidate left the focused
search field and a peer task untouched, rejected a different origin and
closed only the owning task's popup. An early test wrongly expected an email-only
form to fail. The corrected test verified a one-field fill and separately
verified a saved login with no fields ready. Both reused the handle when
the password form appeared. Window inventories returned to their starting
state. Baseline and candidate also passed both passkey isolation and
resumption checks without approving a key.

### Login and verification checks on 2026-12-14

Compared installed stable `9a55147`, feature baseline `7710851` and
`138c7e3` on macOS 27.2.1 arm64, Chrome 158.0.8127.109, Hermes 1.0.2
(`750c82d8c6ea`), Browser Harness 0.1.13 and Python 3.14.9.

- All three passed a combined login in one original Chrome tab via the
  Hermes dispatcher. A temporary Hermes home allowed the local test server.
  A temporary vault held a generated password and authenticator key for
  that origin. `fill` wrote two fields and `enter_code` wrote the third.
  One click on [Google's test reCAPTCHA v2](https://developers.google.com/recaptcha/docs/faq)
  triggered the page callback once. The server checked the credentials,
  TOTP and callback count, then displayed the expected test account.
  The test key always passes. Production CAPTCHA challenges remain untested.
- Both feature revisions completed the SeleniumBase MFA demo, passed the
  two Passkeys.io isolation and resumption tests and preserved a simulated
  checkbox across turns with zero clicks in the peer tab. All three versions
  passed native offscreen input, multiline typing and kept-window resumption.
  Window inventories returned to their initial state.
- Three of 70 simulated prompt cases failed on `7710851`. The candidate
  matched a passkey despite colliding masked hints, kept account references
  distinct across tabs and hosts, and recognized a direct secure field role
  in a Chrome system request. All 70 passed. No Mac password was entered.
- Unit totals were 248, 321 and 324 respectively, all passing. Plugin
  validation passed on the candidate. Hermes listed 2FA and CAPTCHA in
  the existing skill and retained its native browser and vault tools.
  These tests drove the dispatcher directly. They did not evaluate an
  autonomous model's decisions.

### Passkey verification inside a Chrome window on 2026-12-14

Compared `9081dae` with `a43e894` via the Hermes CLI tool dispatcher in
temporary Hermes homes. The host ran macOS 27.2.1 arm64, Chrome
158.0.8127.109, Hermes 1.0.2 (`750c82d8c6ea`), Browser Harness 0.1.13
and Python 3.14.9.

- On `9081dae`, Google Password Manager completed Google sign-in with a
  passkey. The Google Account page showed the expected masked account.
  The tab ID and document time origin survived resumption. A page read
  during redirection failed once. Reading the destination resolved it
  without repeating sign-in.
- On the same revision, selecting the last of 39 Google Password Manager
  entries filled the OpenAI sign-in form and reached the authenticator
  challenge. The challenge survived resumption. No second factor was
  submitted, so this test did not complete OpenAI sign-in.
- Apple Passwords showed a Mac password sheet inside Google's passkey
  confirmation. The earlier plugin reported only `passkey`. The candidate
  reported `device_verification` with `scope=tab` before and after resuming
  the same target. The Chrome-wide check correctly found no separate
  system dialog. The plugin read no secure input value and the test
  closed its window without completing Apple verification.
- The 67 prompt tests produced four failures including subtests on
  `9081dae` and passed on the candidate. They cover an old selection,
  unrelated fields and loss of ownership during inspection.
- Installed stable `9a55147` passed 248 unit tests and the candidate
  passed 321. Both passed the same 11 live window, input and transfer
  checks. The candidate also passed two Passkeys.io tests for task
  isolation and resuming a login after switching tabs. Window counts
  returned to baseline. Plugin validation, bundled skill lookup and
  native browser and vault handler and schema checks passed.

### Chrome profile warning and delayed windows on 2026-12-13

Compared installed stable `9a55147` and branch `5404235` with `365dd44` on
macOS 27.2.1 arm64, Chrome 158.0.8127.109, Hermes 1.0.2 (`750c82d8c6ea`),
Browser Harness 0.1.13 and Python 3.14.9.

- Chrome's aggregate diagnostics showed six profile errors. Its
  [database opening metrics](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/sql/database.cc)
  showed six occurrences of [SQLite code 5](https://www.sqlite.org/rescode.html#busy)
  across History, Passwords and Web. These counters indicate contention.
  They cannot identify the competing connection or link an individual
  sample to the earlier dialog. Counts remained unchanged during this run.
- Both older revisions failed three regression checks. A visible profile
  error allowed window requests to queue, and a missing startup tab could
  count as closed while Chrome was blocked. The candidate recognizes the
  observed Indonesian and English messages in native Chrome dialogs.
  It leaves the notice untouched. A request already sent may still arrive
  late. Cleanup stays unconfirmed while the warning remains visible.
- Six simulated starts sent zero window requests during the warning.
  A separate native macOS test alert exercised the actual Accessibility
  reader. With the notice signal simulated in the Hermes dispatcher, the
  first attempt exposed a cached startup failure. After the relay fix the
  same session reached IANA on a new call once the signal cleared. The
  actual Chrome profile error did not recur during testing.
- Stable passed 248 unit tests and the candidate passed 318. Both passed
  the same 11 live browsing, window and transfer tests. Both additional
  authentication checks passed on the candidate. Window counts returned
  to baseline. Plugin validation, skill lookup and native handlers passed.

### Returning to the requested login tab on 2026-12-13

Compared `2305a21` and `d04549d` through the Hermes dispatcher in temporary
homes on macOS 27.2.1 arm64, Chrome 158.0.8127.109, Hermes 1.0.2
(`750c82d8c6ea`), Browser Harness 0.1.13 and Python 3.14.9.

- On the earlier revision, retaining the Passkeys.io tab while attached to
  IANA resumed on IANA. Neither window action exposed the requested ID.
  Two of 64 prompt tests and the live recovery check failed there.
- The candidate returns an explicitly requested `target` from both
  `keep_window` and `list_windows`. The skill uses native `list_tabs()` and
  `switch_tab(target)` on resume. Session selection alone still preserves
  the harness attachment. The original tab ID and document time origin
  matched across turns. A peer in the same Chrome profile could not list
  the retained window and kept its own document after owner cleanup.
- In separate live checks a closed target was absent from the native tab
  list while the sibling document survived. A pending passkey prompt
  remained pending on its original tab across turns. No device password
  was entered and no completed login was claimed.
- Stable `9a55147` passed 248 unit tests and the candidate passed 312.
  Both passed ten live browsing and window tests plus upload, scroll,
  typing and download verification. Both candidate authentication cases,
  plugin validation, skill lookup and native handler and schema checks passed.
- One Passkeys.io navigation hit the native reply deadline. The test checks
  the actual origin and form after this timeout without resending navigation.
  On one comparison run Chrome displayed a profile error and six scenarios
  timed out. Six delayed test windows appeared after dismissal. Each was
  identified by its temporary startup file and closed. The rerun passed
  and the window count returned to baseline. The profile warning's cause
  remains unknown. Python also emitted an intermittent transport warning.

### On-demand device verification checks on 2026-12-13

Compared `56c5b42` with `cb23b04` on macOS 27.2.1 arm64, Chrome
158.0.8127.109, Hermes 1.0.2 (`750c82d8c6ea`) and Python 3.14.9.

- Five of the 63 prompt checks failed on the previous revision. All passed
  on the candidate, including simulated appearance during account selection,
  dismissal, inspection without CDP, unavailable system reads and loss of
  task ownership. A failed observation preserves the original tab result
  or CDP error. The separate system check reports an error if unreadable.
- Through the Hermes dispatcher, two tasks used real IANA and Python.org
  pages. Ordinary browsing made zero device prompt checks. The live macOS
  check found no prompt. With only the visibility signal simulated, both
  tasks kept their tab results, cross-task access failed, the notice cleared
  and the peer survived cleanup. No real Mac password prompt appeared.
- Passkeys.io isolation passed on both revisions. Installed stable `9a55147`
  and the candidate passed the same ten live browsing and window cases
  plus W3C upload, RFC scroll, Python Docs input and PyPI download checksum.
  Window counts returned to baseline. Stable passed 248 unit tests and the
  candidate passed 311. Plugin validation, skill lookup and preservation of
  native browser and vault handlers and schemas passed in temporary homes.

### Native prompt identification on 2026-12-13

Compared `5879a6e` and `aa69b62` on macOS 27.2.1 arm64, Chrome
158.0.8127.109, Hermes 1.0.2 (`750c82d8c6ea`) and Python 3.14.9.

- The 55 prompt tests produced 12 failures including subtests on the
  previous revision and passed on the candidate. Simulated system dialogs
  covered incidental Chrome mentions during CDP timeouts and Accessibility
  errors. The original error now survives those cases. A change from a
  password to a passkey invalidates a choice even at the same position with
  the same account and manager. No actual Mac password dialog was exercised.
- On the real Google sign-in picker, the previous revision called the
  entire list a passkey. The candidate distinguished password and passkey
  rows even within one manager. Both kept the same provider order and
  filtered subsets. The field stayed empty. Early probes looked for an
  email input by type or inspected too soon. The repeat used the visible
  identifier field after the document was ready. The live Passkeys.io
  two-task isolation test passed on both revisions.
- Installed stable `9a55147` and the candidate passed the same ten native
  browsing and window checks plus the W3C upload, RFC scroll, Python Docs
  input and PyPI checksum scenario using temporary Hermes homes. Stable
  emitted a socket resource warning. Both restored the initial window set.
  The dispatcher preserved the native browser and vault handlers and schemas.
  Stable passed 248 unit tests and the candidate passed 303. Hermes plugin
  validation and the candidate's bundled skill lookup passed.

### Chrome request timing reviewed on 2026-12-13

At `cd29ab0`, we reviewed retained macOS 27.2.1 logs from the earlier
Chrome 158.0.8127.109 tests using application names and event times
without requiring a tab ID. Three authorization transactions explicitly
named Chrome. In each transaction the first explicit Chrome attribution
appeared in the cancellation record, about 5.3, 22.7 and 5.3 seconds
after the respective first retained records. These intervals measure
the elapsed time between log entries. Dialog visibility was not timed.

Chrome also made 52 authentication capability checks in the same nine
minutes. A separate sign-in interval had 10 checks and no matching Chrome
authorization result in the records reviewed. The logs help reconstruct
the requesting application after cancellation. This review did not
establish the purpose of a live prompt or test password submission.

### Live saved-account sign-in on 2026-12-13

Tested `224e1bf` (provider code `f895868`) through the Hermes CLI tool
dispatcher with a temporary Hermes home, macOS 27.2.1 arm64, Chrome
158.0.8127.109, Hermes 1.0.2 (`750c82d8c6ea`) and Browser Harness 0.1.13.

- Apple Passwords completed Google reauthentication on the original tab.
  A separate Google sign-in offered both managers in one picker. Choosing
  a Google Password Manager row filled the identifier. The subsequent
  passkey sheet offered only Apple Passwords. A Google-only inspection
  returned `provider_unavailable`. Explicitly selecting the matching Apple
  confirmation reached Google Account on the same target. The displayed
  account matched the selected masked hint.
- Google Password Manager filled the email and password on the OpenAI
  Platform sign-in flow using the last saved row. The site then required
  an authenticator code. No matching vault entry was available. The same
  challenge and tab resumed in the next turn after the other task closed.
  This test did not complete OpenAI sign-in or exercise Mac password entry.
- Two navigations exceeded the native reply deadline but reached their
  pages. During a separate redirect Chrome exposed no Accessibility
  document for the selected window until the page finished loading.
  Prompt inspection then succeeded. Existing sessions were excluded
  from new sign-in results. Cleanup restored the original window inventory.
  All 298 unit tests passed.

### macOS device verification on 2026-12-13

Compared `db7a347` with `f895868` on macOS 27.2.1 arm64, Chrome
158.0.8127.109 and Hermes 1.0.2 (`750c82d8c6ea`) using the native
dispatcher in temporary Hermes homes.

- Opening a saved entry in Chrome's password manager triggered a separate
  SecurityAgent window. It identified Chrome and had a secure field, with no
  link to a tab. CDP timed out and Chrome Accessibility returned -25204.
  A second task's prompt inspection on the baseline returned an empty error.
- On the candidate the affected task received `user_action_required` with
  `kind=device_verification` and `scope=chrome`. With two tabs, the task
  retained its login tab and rejected the other task's target. The test
  operator cancelled the system prompt. The next turn resumed the same
  target, both owned tabs were present and the original window set was
  restored after cleanup. No Mac password was entered or revealed.
- On both revisions, the last of 39 Google Password Manager choices filled
  an email field and the last of 23 Apple Passwords choices opened a passkey
  confirmation. Neither interaction prompted for a Mac password. Tests stopped
  before submission or approval. A complete sign-in with Mac verification
  remains unverified. An early test inspected a transitioning login page
  before Chrome's document and the tab agreed. The repeat used the ready form.
- Four of the 50 prompt cases failed on the baseline. All 298 unit tests,
  native passkey isolation, skill lookup and plugin validation passed on the
  candidate. The ten browsing and session checks passed on both revisions
  and installed stable `9a55147`. A temporary test helper hit an exiting
  process during discovery. Repeating with process names read during
  enumeration passed.
- Intermittent socket warnings occurred on the feature branch before and
  after this change. Allocation tracing pointed to the Hermes CDP supervisor
  connection. The three repeated lifecycle checks ended with zero open TCP
  connections in the test process on both revisions.

### Chrome autofill from a background task on 2026-12-12

Compared `97551a9` with `b26870d` on macOS 27.2.1, Chrome 158.0.8127.109
and Hermes 1.0.2 (`750c82d8c6ea`) through the native dispatcher in temporary
Hermes homes. The same real sign-in page and Chrome profile were used.

- The baseline found no picker after clicking the empty email field in the background, even with page focus emulation. Bringing the tab forward exposed the list, but the baseline returned zero choices. Chrome marked each password row with “Sandi untuk …” on both its parent and child.
- With the patch, passive inspection kept Chrome in the background. Requesting focus on the owned tab and clicking the empty field exposed 39 distinct choices in display order. Google Password Manager matched those rows. Apple Passwords returned `provider_unavailable`. The last choice resolved to a control supporting `AXPress`. The test intercepted the press and left the field empty. It did not authenticate or approve OAuth.
- Passkey isolation, offscreen clicks, multiline input, retained window resumption and popup cleanup with a peer task passed on both revisions. The original window set was restored. All 292 unit tests and Hermes plugin validation passed on the candidate.

### Dynamic account selection on 2026-12-12

Compared `396e712` with `a6dd97e` on macOS 27.2.1, Chrome 158.0.8127.109
and Hermes 1.0.2 (`750c82d8c6ea`) in temporary Hermes homes.

- A real sign-in picker returned `account_required` with zero selectable references on the baseline. The candidate exposed 23 Apple Passwords choices. The test selected the last reference through the Hermes dispatcher without supplying an email. The original tab showed a passkey confirmation with a matching masked hint. The test stopped before pressing Continue.
- Both revisions passed the live two-task isolation check. The original window set was restored after each live test. The native browser and vault handlers and schemas remained unchanged.
- Six of 39 prompt tests failed on the baseline due to missing choices. All 39 passed on the candidate, including the simulated mixed-manager list and the saved-account row with a separate masked password label. All 287 unit tests and Hermes plugin validation passed. Google Password Manager selection was simulated. No Mac password prompt appeared.

### Password manager selection on 2026-12-12

Compared `bcec9ea` with `a117bac` in temporary Hermes 1.0.2 homes on
macOS 27.2.1 and Chrome 158.0.8127.109. In an Apple-only picker, the
previous revision reported an available choice when Google Password Manager
was requested. On the candidate, both the picker and the passkey confirmation
reported `provider_unavailable` for Google. Apple and unspecified requests
still found a choice on the same target. These live checks only inspected
prompts. The two-task passkey isolation test passed on both revisions and
all test windows closed.

The candidate passed 280 unit tests and Hermes plugin validation. Duplicate
accounts across managers, source changes and Google Password Manager controls
were simulated. Google Password Manager sign-in and Mac password entry were
not tested on a real account.

### Saved passkey verification on 2026-12-12

Compared `2e3b71e` and `6a99c0d` on macOS 27.2.1 arm64, Chrome 158.0.8127.109
and Hermes 1.0.2 (`750c82d8c6ea`) using the native dispatcher in temporary Hermes homes.

- The earlier revision returned `no_prompt` for a real Indonesian sign-in sheet. The heading identified the action, while the static text identified the site and account. The candidate recognized the sheet, selected a saved Apple Passwords account from Chrome's picker, pressed Continue and reached the requested Google Account page on the original target. This verified reauthentication with an existing passkey. No account settings or passkeys were changed.
- A separate test of the inline suggestions initially inspected the page before the picker appeared. With the field clicked and the list visible, the candidate matched one account among multiple suggestions and opened the corresponding confirmation. This test stopped at the sheet. All test windows closed.
- Google Password Manager labels and English confirmation text were tested with simulated controls. A real Google Password Manager sign-in remains unverified. The live example did not ask for a device password.
- The public passkey isolation case passed before and after the change. All 273 unit tests, plugin validation and ten live browsing and window scenarios passed on the candidate.

### Initial feature branch verification

Compared installed stable `9a55147` with `e314f73` on macOS 27.2.1 arm64,
Chrome 158.0.8127.109, Hermes 1.0.2 (`750c82d8c6ea`) and Browser Harness
0.1.13 through the Hermes dispatcher in isolated test homes.

- Stable rejected `auth_prompt`. On the candidate, two tasks used the same profile and [Passkeys.io](https://www.passkeys.io/) page. Chrome exposed the application dialog through the initiating window's children. Only the owner saw the prompt. A separate live check pressed Cancel through Accessibility and confirmed that the prompt disappeared while both targets remained intact.
- A kept window resumed with the pending passkey prompt on its original target in the next turn. The first two attempts failed before retention when the demo prompt or its trigger did not appear. The comparison profile completed the scenario and closed the kept window after cancellation.
- No saved-account choice appeared on the demo login forms. The 19 new unit cases use simulated native controls for account selection and failure handling. An actual Apple Passwords or Google Password Manager selection and a completed passkey sign-in remain unverified.
- Both revisions passed the ten live browsing scenarios, W3C upload, scrolling, typing and the PyPI checksum check. Both initially hit a transient accessibility read after Chrome acknowledged a close. The test now verifies the original window set before checking the expired ID. The stable W3C run initially submitted in URL mode and passed on repeat.
- The candidate passed 267 unit tests and Hermes plugin validation. Demo sign-up, saved login, TOTP and the simulated Telegram OTP reply passed again with the native handlers and schemas unchanged. All 26 hashed Browser Harness files matched the installed package.

## Stable 0.21.6 authentication checks on Hermes 1.0.2

Compared stable `9a55147` with the updated test host on macOS 27.2.1,
Chrome 158.0.8127.109, Hermes `750c82d8c6ea` and Browser Harness 0.1.13.
The provider code was identical. The native tool handlers and schemas
survived plugin loading unchanged.

- [SeleniumBase](https://seleniumbase.io/realworld/login) accepted a demo login and TOTP from an isolated Hermes vault. A second task on the same profile kept its own blank form and tab.
- The [QA Practice registration demo](https://www.qapractice.com/register) confirmed submission after native `browser_exec` entered a dummy email, password and confirmation. This exercised ordinary form input. Hermes's saved-login classifier excludes new-password fields.
- [QA Practice](https://www.qapractice.com/practice-otp-login) accepted all six digits through the Hermes Telegram adapter. The SMS inbox and Telegram transport were simulated. An early fill reverted while the form was loading. Both runs passed with the form ready.
- [Passkeys.io](https://www.passkeys.io/) opened a native Chrome window. Accessibility reported the application as its parent and no sheet on the initiating window. This observation does not identify the owning task. No passkey was selected or approved.
- The IANA cleanup check left one test session registered with the raw macOS temporary path and zero with Hermes's canonical home key. Both runs closed their test windows. The first live suite run missed the Python.org page. The repeat passed all ten cases and all 248 unit tests passed.

## Stable 0.21.6 device selection on Hermes 1.0.0

Hermes 1.0.0 uses the top-level `device` tool argument to route tool execution.
Pass the selected Chrome device ID as `chrome_device` to `chrome_profiles`.
The saved device setting is still `default_device`. Native `browser_exec` uses
the selected Chrome device.

On Hermes 1.0.0 (`2e0157dd9307`), Chrome 158.0.8127.108 and macOS 27.2.1,
baseline `0b8198c` failed the real-Chrome retained-window test when Hermes
rejected the configured device ID. The candidate uses the same dispatcher
to select an isolated Windows device ID after the kept window closes, switch
back to local, and open IANA in Chrome. No physical Windows connection was used.
All 248 unit tests, Hermes plugin validation, and the ten live click and
session cases passed. The W3C file attachment check initially hit the
validator's URL mode during the combined run. In standalone reruns on both
revisions, W3C received the file and the PyPI download matched its checksum.

## Stable 0.21.5 session and profile verification

Compared with `9326df8` using original Chrome 158.0.8127.108 on macOS
27.2.1, Hermes 0.23.5 and Browser Harness 0.1.13. Reselecting the same
profile by name on the previous release lost the open MDN document. Reusing
a closed window ID in a later turn opened a blank page. Opening the same name
again in the closing turn could instead hit the retired driver's endpoint.
The candidate preserves the MDN target and document time origin. The Hacker
News regression checks that closing expires its ID and that reopening by name
creates a distinct working session. An agent can still explicitly select a
different profile, and other conversations retain their own windows.
Within the same active task an explicit profile switch keeps the earlier
session reference usable for its owner, as covered by the round-trip test
from `5c71477`. A peer cannot use that reference to browse the new profile.
In a real kernel.org to NASA JPL profile switch, the baseline returned
success when a peer supplied the first task's ID. The candidate rejects that
request and the owner can still read its JPL document.

On both revisions the native dispatcher followed a Wikipedia search to an
article, opened a GitHub repository from a topic, zoomed OpenStreetMap, read
a Hacker News discussion, and preserved a peer's open page on cleanup. W3C
received the test upload, the PyPI download matched its published SHA-256,
scrolling worked on RFC Editor, and typing worked on Python Docs.

USGS, SQLite and ESA were open concurrently in three task windows across two
profiles. Ending the first task preserved the other two documents on both
revisions. The signed-in YouTube Studio dashboard and Instagram account
editor also loaded on both revisions. These were read-only visits.

On the previous release, closing a kept Library of Congress window manually
left its ownership record blocking a device switch. The candidate releases
that record after Chrome confirms the pages are gone. A live page or an
unreachable connection still protects the old device. Device selection was
tested in an isolated Hermes home. A physical Windows desktop was unavailable.

The inventory reader retries once when Chrome replaces Local State during a
read. Continuous replacement still reports the unstable inventory. macOS
connection setup releases the final Accessibility snapshot on success and
failure. In one process, successive visits to Project Gutenberg, Mozilla
and the US National Park Service left 354, 708 and 1,062 Accessibility
references on the old version. The candidate left zero after each task.
Process descriptor counts were 9, 11 and 13 on the old version and 7, 7
and 7 on the candidate. The relay now releases both ends of its shutdown
pipe after the listener exits, including on retry or thread startup failure.
The relay tests also passed with a separate websockets 16.0 installation.

The native dispatcher in cron and WhatsApp session contexts resumed the same
documents on NASA and YouTube, produced screenshots and dismissed an induced
beforeunload dialog on its originating tab. These checks ran locally without
scheduling a live job or sending a message. Native idle eviction also
preserved the open document. Public navigation sometimes exceeded the native
five-second reply deadline. The tests check the committed document on the same
tab before interacting. Native browser tool registration and page actions
remain upstream.

The release passed 248 unit tests, all 15 Hermes plugin validation checks,
and the 11 real Chrome cases in `live_click_and_input` and
`live_file_transfer`. The Chrome window inventory returned to its starting
state. This Mac run used the existing signed-in browser and did not force
quit it to simulate a cold start.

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
