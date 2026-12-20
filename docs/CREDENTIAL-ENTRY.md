# Credential entry in Original Chrome

## Current support

Identify the requested form before choosing a credential source. One page
can offer registration and sign-in side by side. A vault login is bound
to a site and has no form selector. A fill on that page can populate the
sign-in form while leaving registration untouched.

The plugin supplies the existing `chrome-profiles` skill. Hermes owns
`browser_exec`, `browser_vault`, their schemas and its vault prompts.
Chrome and macOS present their own account and device prompts.
The plugin adds no credential store, page handler or global prompt section.

## What the agent uses

| State in the task tab | Next action |
| --- | --- |
| The expected account is already signed in | Continue the task. |
| The user supplies ordinary details | Use `fill_input` for the name, username or email in the requested form. Keep correct entries. Follow the requested credential source and save only on request. |
| The site asks for an email or username before offering a saved password | If the exact identifier is known, fill the empty field with `fill_input`. Inspect Chrome's picker at the empty password field. If an earlier row selection left no suggestions after focus and click, use the site's edit option once to re-enter the same known identifier before submitting a password. |
| Chrome offers an account | Follow the requested manager and account in the [native picker](../README.md#native-sign-in-prompts-on-macos). Match the source shown on that row and recheck it on confirmation. Omit the manager filter if the user has no preference. |
| Signing in with a login available to Hermes | Match the exact origin and identifier from `browser_vault` → `list`. Use `fill` with the matching handle. |
| No match and the user wants to save the login in Hermes | Open the intended form. `save_login` prompts through Hermes, saves the login and tries to fill it. Check the nested `fill.success`. If only saving succeeded, reuse the returned handle when the form is ready. |
| Registration form | Use `fill_input` in `browser_exec` for ordinary fields in that form. Activate the empty new password field for the requested manager. Check both password and confirmation after autofill. Verify registration on the site. |
| Sign-out | Use the site's sign-out control and check the resulting account state. |
| Email or SMS code | Use `enter_code` without a handle. This requests the sent code through Hermes even when the account also has a saved authenticator key. |
| Authenticator or generic code field | Use `enter_code` with the matching handle, even after a Chrome fill. Hermes uses a stored authenticator key or requests the code. Without a matching login, omit the handle for a code prompt. |
| Chrome requests device verification on a Mac | Continue in the same turn. On `user_action_required`, check the request, original page and available inputs before asking for help. Use an authorized Keychain reference for a matching request. History alone gives no authorization. Use `wait_for_verification=true` only while [verification](../README.md#native-sign-in-prompts-on-macos) is in progress and no other step is available. Include the original target for a passkey sheet. Omit it for a separate system dialog. Reassess after each wait and verify the original page. A timeout gives no evidence that the prompt closed. Never replay a press. |
| SecurityAgent reports `request=password_autofill` | Match Chrome’s autofill request to the active login task. A shared signal cannot establish the source tab. Check the original page after confirmation. |
| SecurityAgent reports `request=password_display` | Leave the saved password hidden and use the sign-in form when available. The state `user_action_required` alone does not identify the request. |
| The user supplied their Mac login secret for this task | Keep the original target and requested manager for a tab verification. A late sheet is reported without applying the earlier credential. Never switch to a shared system prompt. After `verification_pending` or `verification_submitted`, check the original page without repeating the press. Never repeat the value in a reply. |
| The user declines saving or code entry | Respect `save_declined` or `code_declined`. Do not repeat the prompt. |
| A required prompt is unavailable | Report which step remains. A session with no saved login and no interactive prompt cannot complete this path from a chat password alone. |

Hermes 1.0.2 excludes `new-password` from saved-login fills. If a required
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

For unattended sign-in on a site that accepts a password and TOTP, the
same Hermes profile needs a matching login and its authenticator key.
`hermes vault add --kind login` supports both through interactive prompts.
In Hermes 1.0.2, the browser's `save_login` prompt saves the identifier
and password. Entering one code during sign-in does not save a key that
can generate the next code.

The native `browser_vault` arguments are `action`, `handle`, `backend`,
`label` and `target`. There is no password or code argument. If interactive
prompts are unavailable, `save_login` can return `prompt_unavailable` on
the first form. A password-only login can instead reach the code field
and get that result from `enter_code`. A password supplied in chat does
not provision the vault.

The [pending items in the plan](../PLAN.md#pending-official-hermes-support)
track first-use credentials from chat, Vault registration confirmation
and automatic retrieval of email and SMS codes.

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
work. Native passkey selection, macOS device approval and CAPTCHA challenges
are separate from these web credential checks.
