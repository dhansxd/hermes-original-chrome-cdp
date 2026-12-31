# Credential entry in Original Chrome

## Independent mode · PRD 1.3.1

Use the [mode contract](prd-1.3/CONTRACT.md) and the capabilities available in this session. A credential can be any secret, not just a site login. If the account, operation, source or destination is ambiguous, ask before acting. Do not switch providers on failure.

| Request | Expected behavior |
|---|---|
| Save or view an item | Use the selected store and private surface. No browser, site or login is required. Viewing does not save or fill. |
| Use a stored credential | Use the requested manager directly when sufficient. Login, sign-up and form filling do not automatically require a Mini App. |
| Enter values via chat | Offer the requested private input. Match the current fields and stage, requesting only the missing values. Recheck the target on return. A filled field does not prove login. |
| Receive a site result | Show it privately or save to the selected destination as requested. Return status, not the value. |

On Telegram the Kredensial button opens the matching request. Live Browser is a separate optional Mini App, not a way to transmit or display a secret. Each has its own HTTPS provider and network choice. Keep values out of messages, tool arguments, model context, logs and previews. T25/V35 require marker checks before real private input during verification.

## Native compatibility and historical host support

The remaining examples describe the named host builds, not requirements for Hermes Main. Native vault operations depend on the actual schema. The custom gateway's temporary DM handle is not the Kredensial Mini App.

Identify the requested form before choosing a credential source. One page
can offer registration and sign-in side by side. A vault login is bound
to a site and has no form selector. A fill on that page can populate the
sign-in form while leaving registration untouched.

The plugin supplies the existing `chrome-profiles` skill. Hermes owns
`browser_exec`, `browser_vault`, their schemas and its vault prompts.
Chrome and macOS present their own account and device prompts.
The plugin adds no credential store, page handler or global prompt section.

## Credentials supplied in a previous Telegram message

The custom gateway can receive credentials first and act on the next message
in the same Home DM and topic. When it provides a temporary `dm_` handle,
use the identifier and the target site given for this turn. Pass the handle
alone to `browser_vault` with `fill` for login or `fill_registration` for sign-up.
Use `enter_code` with the same handle for the associated authenticator challenge.
The handle is absent from saved Vault listings and expires after this task.
The user can request a local note or a Vault save separately.

## What the agent uses

| State in the task tab | Next action |
| --- | --- |
| The expected account is already signed in | Continue the task. |
| The user supplies ordinary details | Use `fill_input` for the name, username or email in the requested form. Keep correct entries. Follow the requested credential source and save only on request. |
| The user supplied a site password for this task | When supported, use `fill` for sign-in or `fill_registration` for sign-up with `password` and the exact intended `origin` (scheme, host and port). Omit `handle`. Keep the password out of page scripts and replies. |
| The site asks for an email or username before offering a saved password | If the exact identifier is known, fill the empty field with `fill_input`. Inspect Chrome's picker at the empty password field. If an earlier row selection left no suggestions after focus and click, use the site's edit option once to re-enter the same known identifier before submitting a password. |
| Chrome offers an account | Follow the requested manager and account in the [native picker](../README.md#native-sign-in-prompts-on-macos). Match the source shown on that row and recheck it on confirmation. Omit the manager filter if the user has no preference. |
| Signing in with a login available to Hermes | Match the exact origin and identifier from `browser_vault` → `list`. Use `fill` with the matching handle. |
| No match and the user wants to save the login in Hermes | Open the intended form. `save_login` prompts through Hermes, saves the login and tries to fill it. Check the nested `fill.success`. If only saving succeeded, reuse the returned handle when the form is ready. |
| Registration form | Complete ordinary fields first. Use `fill_registration` for both password fields when supported. Reuse a saved handle only on request, after matching the origin and account. For browser autofill, open the requested manager's suggestions at the empty new password field. Verify both fields and the site's registration result. |
| `ambiguous_password_form` or `fill_reverted` | Check the requested form and missing fields. A partial fill is a failure. Never fall back to login `fill` or `save_login` on a sign-up form. |
| Sign-out | Use the site's sign-out control and check the resulting account state. |
| Email or SMS code | Use `enter_code` without a handle. This requests the sent code through Hermes even when the account also has a saved authenticator key. |
| Authenticator or generic code field | Use `enter_code` with the matching handle, even after a Chrome fill. Hermes uses a stored authenticator key or requests the code. Without a matching login, omit the handle for a code prompt. |
| Chrome requests device verification on a Mac | The agent completes the macOS dialog itself: use the stored Keychain service name for a matching request, or the Mac password the user entered through the Kredensial Mini App when no stored secret exists. Continue in the same turn; `user_action_required` is an observation, not a handoff. Use `wait_for_verification=true` only while [verification](../README.md#native-sign-in-prompts-on-macos) is in progress and no other step is available. Include the original target for a passkey sheet. Omit it for a separate system dialog. Reassess after each wait and verify the original page. A timeout gives no evidence that the prompt closed. Never replay a press. |
| A CAPTCHA or Mac prompt may be opening | [Inspect in the original session](TUTORIAL.md#check-a-captcha-or-mac-prompt). Use `captcha_status` on the page and `auth_prompt` with `wait_for_prompt=true` for native UI. Keep credentials out of both checks. A CAPTCHA challenge is solved by the agent itself in the task tab through native `browser_exec`, challenge frame and response field included; never hand the puzzle to the user. |
| SecurityAgent reports `request=password_autofill` | Match Chrome’s autofill request to the active login task. A shared signal cannot establish the source tab. Check the original page after confirmation. |
| SecurityAgent reports `request=password_display` | The agent resolves the dialog itself with the Mac password: the stored Keychain service name when given, otherwise the password entered through the Kredensial Mini App. Do not wait for the user. |
| The Mac password is not stored | Ask the user to enter it in the Kredensial Mini App, then use it for the dialog. The agent still performs the dialog itself. Keep the original target and requested manager for a tab verification. A late sheet is reported without applying the earlier credential. After `verification_pending` or `verification_submitted`, check the original page without repeating the press. Never repeat the value in a reply. |
| The user declines saving or code entry | Respect `save_declined` or `code_declined`. Do not repeat the prompt. |
| A required prompt is unavailable | Continue the available steps for the requested credential source. If the installed tool lacks the required inputs and the manager cannot fill the field, report what remains. |

The standard login action excludes `new-password` fields. If a required
field is still empty and the manager offers no matching option, report the
missing field. A successful login fill does not establish registration.

On an email-only sign-in step, `identifier_filled` confirms the email was
entered. If the next step on the same origin has an empty
`current-password` field, reuse the saved handle. After a redirect to a
different origin, match the site and account again. Check for automatic
submission, redirects or verification after each action. Recheck in the same turn and
continue in the original tab when it clears. Only use `keep_window` for
requested window retention. Do not repeat passwords or codes in replies.

## What a new session can reuse

A saved Vault login remains available to the same Hermes profile. A saved
authenticator key enables TOTP for that site. A single code cannot generate
a later code. Temporary DM data lasts for the current conversation in the
running gateway. The plugin does not maintain a second credential store.

## Why the skill is the right place

Hermes 1.0.2 can expose `browser_exec` directly while listing
`chrome_profiles` and `browser_vault` in tool search. The skills index
checks directly visible tool names. Requiring `chrome_profiles` hid the
skill in that configuration. The registration now requires `browser_exec`
and keeps the description within the default 60-character limit. A session
without browser tools gets no Chrome skill entry. The model decides whether
to read the skill. The exact name for `skill_view` is
`original-chrome-default:chrome-profiles`.

The initial proposal assumed that Hermes' password guidance applied only
to one input helper. In the tested build, Hermes attaches that guidance to
the entire `browser_exec` description when the vault is available. A text
insertion also follows the focused field, which can change during sign-in.
A plugin-wide prompt would affect unrelated sessions and could persist in
cached prompts after unloading. The user's acceptance of credentials in
Hermes history, including tool arguments, does not change those behaviors.

## Verification

Run `hermes --run-module unittest discover -s tests -p 'live_native_auth.py' -k SignInSkill -v`
on the Mac. The test renders the Hermes skills index with direct and deferred
profile controls, without browsing and after unloading the plugin.
`ORIGINAL_CHROME_TEST_SOURCE` can point to an archived comparison revision.

Run `hermes --run-module unittest discover -s tests -p 'live_saved_login.py' -v`
for the form regression tests. These use the native dispatcher in original
Chrome with a temporary Hermes home and a loopback site. They cover a split
login with a saved account or a simulated first-time save prompt, logout
and a second login, missing prompts, and registration alongside sign-in.
One fixture asks for an emailed code despite a saved TOTP key. A simulated
Hermes prompt supplies six digits beginning with zero. The form submits
automatically on the last digit. The registration fixture simulates a
manager filling both password fields on focus. It checks the adjacent
form, the registration receipt and the vault inventory. These tests call
no model.

For the model comparison, use fresh temporary Hermes homes and generated
logins on a loopback site. Ask Hermes to sign in and report the active
account and a random receipt shown only after both submissions succeed.
Leave tool selection to the model. Run saved TOTP, first-time interactive
entry, chat with and without prompt support, cancellation, plain chat and a
file read without browser tools. Record which prompts the test supplied.
Keep the test values and raw transcripts out of Git.

See [the plan](../PLAN.md#unattended-sign-in) for results and remaining
work. Native passkey selection and macOS device approval are separate from these
web credential checks. CAPTCHA challenges are part of the browser task and are
solved by the agent itself in the task tab.
