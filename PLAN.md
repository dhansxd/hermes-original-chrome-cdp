# Stable Chrome provider

The main branch provides the selected original Chrome device and profile, launches or attaches to Chrome, and gives each task its own window. Use the installed Hermes and Browser Harness unchanged. Add only capabilities they lack.

## Acceptance

- Loading the provider preserves the registrations, handlers and schemas of native `browser_exec` and `browser_vault` when available. Hermes owns all page operations and authentication forms.
- Use the task's existing tab for sign-in, sign-up and verification. Let Hermes fill supported saved logins, request a code from the user or generate TOTP from its vault. Keep secrets and code handling out of the provider.
- Chrome starts from a stopped or windowless state and supports an existing desktop session. The plugin only cleans up the windows it owns.
- Concurrent tasks can use the same or different profiles. Profile rules and subagent inheritance continue to apply. Changing the default leaves existing sessions intact.
- Normal tabs may share a window. A site, Chrome or Browser Harness may open another window during the task. Keep, resume and close operate on the task's own pages across those windows. Preserve the windows and tabs of other tasks and the user.
- Retention is available within the owning conversation on every Hermes entry point and website. An explicit session name with one matching kept window resumes that window. The exact session ID can also identify a window. Stop, failure, disconnect and normal completion retain their established cleanup behavior.
- The selected device handles the session. Remote Windows uses the existing SSH companion. Each installation uses its own local settings.
- Test page interactions through the upstream dispatcher on real sites. Compare profile and session behavior against the previous installed revision.

Install, enable, update, disable and remove through the [documented Hermes lifecycle](README.md#update-and-lifecycle). The [experimental branch](https://github.com/dhansxd/hermes-original-chrome-cdp/tree/restore-native-browser) retains the reusable-button catalog and its history.

## Native authentication prompts

On the Mac feature branch, extend only `chrome_profiles`. Leave Hermes, Browser Harness, the remote debugging consent handler and ordinary page actions unchanged.

For sign-in, registration and password prompts, follow the user's instructions and the controls that actually appear. Match a requested password manager against the displayed source for that account, including when the same account appears twice. Do not infer it from the website or switch managers without the user's direction. With no preference, keep the normal flow. No site-specific sequence is required.

The plugin exposes choices from the current native prompt in display order. The agent chooses according to the user's request and the current dialog. The plugin executes the selected row in the owning tab. A requested account can also be selected by exact identifier. The plugin has no default account or manager.

Ordinary browsing and passive prompt inspection preserve background behavior. For a missing saved-login picker, the agent can request focus on the owned login tab and click the empty field through native browsing. Inspect the picker before typing. Recognize Chrome's accessibility labels for password rows independently of passkeys, the footer and the website.

1. Check `auth_prompt` through the native dispatcher against stable and the candidate. Bind the requested owned target to the selected Chrome document and its native dialog. A second task on the same site must remain untouched.
2. Handle native saved-account choices from Google Password Manager, Apple Passwords and passkey pickers in that window. Support the account picker and the subsequent Continue button for the same site and account, including a direct confirmation without a picker. Check for ambiguous choices and window changes before acting. Continue in the existing tab after verification.
3. Test cleanup, retention, ordinary browsing and the native handlers. Update the existing skill and report which interactions were verified in Chrome.

### Unattended sign-in

The user wants the agent to complete sign-in automatically, including
credentials, passwords, passkeys, 2FA, macOS verification and CAPTCHA.
Follow the current form and the requested account and manager. Use
`browser_vault` for saved logins and `enter_code` with the matching handle
for TOTP. Check for automatic submission before acting again.

[Stage 1](docs/CREDENTIAL-ENTRY.md) keeps guidance in the existing Chrome
skill. If the user wants to save a new login, use Hermes' own prompt and
check the fill result separately. The user accepts that credentials may
remain in Hermes conversation history, including recorded tool arguments.

The agent clicks the visible CAPTCHA start button or checkbox with
`browser_exec` in the task's own tab. Inspect the next page state. Keep the
tab across turns if a challenge still needs a person. A click, a dismissed
dialog or an accepted code alone does not establish sign-in. Check the
expected account on the destination page.

For a passkey confirmation following account selection, compare the
`account_ref` on the same tab and host with the selection result. Masked
hints can collide. The confirmation has its own actionable `choice`.

### Current macOS limitation

The macOS scope is limited to verification triggered by Google Chrome
during sign-in. Other applications and unrelated system prompts
are out of scope. The user identified the displayed application name
and timing relative to Chrome activity as context. The user does not
require an originating tab ID for a system prompt. Browser tabs and
windows still belong to their respective tasks.

Automatic device verification remains unimplemented. Hermes 1.0.2
`browser_vault` fills fields on a matching web origin. The observed macOS
dialog identified Chrome. In a two-task simulation both tasks received
the same Chrome-wide signal. That test did not evaluate timing.

Each `auth_prompt` call checks the current macOS UI for a SecurityAgent
dialog with a secure field and supported English or Indonesian text naming
Chrome as the requester. A responsive tab keeps its own result, with a
separate `chrome_prompt` when visible. After a timeout or Chrome Accessibility
error `-25204`, a matching dialog still yields `user_action_required`.
With only the action and the active local task's session, the same tool
checks verification without contacting Chrome. This is a point-in-time
observation at application scope. It cannot establish which tab caused the
request. The agent can use `keep_window` to retain its login tab across turns.
Detection and resumption alone do not demonstrate unattended sign-in.

For verification shown inside a matching passkey confirmation, inspect
the original target. The nested secure sheet is visible at `scope=tab`
even when the separate SecurityAgent check reports `no_prompt`.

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
- After `keep_window` and a completed turn, `list_windows` returned the
  original target in the owning conversation. Both system-only and
  tab-specific `auth_prompt` calls were rejected while parked, using
  either the alias or the saved ID. Neither reached the system reader.
  Resuming the ID via `browser_exec` restored access. The tab ID and
  document time origin matched. The peer remained open after cleanup.
- In three local simulations a dispatcher task kept the login tab while
  another tab was selected. A loopback page received a new result while
  parked. No Mac check ran while parked. On the next explicit request,
  the agent used `list_windows`, `list_tabs()` and
  `switch_tab(target)`. It correctly reported the expected account,
  cancellation and a different active account in separate runs. Each
  reply included the new status receipt. The login page loaded once
  per run. A changed page alone did not start a new Hermes turn. The
  earlier skill lookup retry recurred in three of the four model runs.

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
