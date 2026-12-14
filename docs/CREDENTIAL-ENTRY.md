# Credential entry in Original Chrome

## Stage 1

Hermes should finish sign-in in the task's Chrome tab whenever it has the
requested login and a usable second factor. Judge success by the account
shown on the destination page. A successful tool call can still leave the
browser on a login form.

The plugin supplies the existing `chrome-profiles` skill. Hermes owns
`browser_exec`, `browser_vault`, their schemas and all credential prompts.
The plugin adds no credential store, page handler or global prompt section.

## What the agent uses

| State in the task tab | Next action |
| --- | --- |
| The expected account is already signed in | Continue the task. |
| The user chose Chrome or Apple Passwords | Follow the requested manager and account in the [native picker](../README.md#native-sign-in-prompts-on-macos). |
| Matching login in Hermes | Match the exact origin and identifier from `browser_vault` → `list`. Use `fill` with its handle. |
| No match and the user wants to save the login | Open the intended form. `save_login` prompts through Hermes, saves the login and tries to fill it. Check the nested `fill.success`. If only saving succeeded, reuse the returned handle when the form is ready. |
| Code field | Use `enter_code` with the matching handle, even after a Chrome fill. Hermes uses a stored authenticator key or requests the code. Without a matching login, omit the handle for a code prompt. |
| The user declines saving | Stop on `save_declined`. |
| A required prompt is unavailable | Report which step remains. A session with no saved login and no interactive prompt cannot complete this path from a chat password alone. |

On an email-only step, a successful fill can mean that only the identifier
was entered. If the next page asks for the password on the same origin,
use the saved handle again. Check for automatic submission, redirects or
verification after each action. When a later turn is needed, keep the owned
window and resume the original target. Do not repeat passwords or codes in
replies.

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
for the login regression tests. These use the native dispatcher in original
Chrome with a temporary Hermes home and a loopback site. One test verifies
two different receipts across logout and a new task. The other checks
the two missing-prompt cases. Neither test calls a model.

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
