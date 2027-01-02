# Credential entry in Original Chrome

## Independent mode

For first setup see the [bundled checklist and Telegram configuration](../skills/independent/references/setup.md). The Kredensial and Live Browser connections are independent and optional.

Use the capabilities available in this session. A credential can be any secret, not just a site login. If the account, operation, source or destination is ambiguous, ask before acting. Do not switch providers on failure.

| Request | Expected behavior |
|---|---|
| Save or view an item | Use the selected store and private surface. No browser, site or login is required. Viewing does not save or fill. |
| Use a stored credential | Use the requested manager directly when sufficient. Login, sign-up and form filling do not automatically require a Mini App. |
| Enter values via chat | Offer the requested private input. Match the current fields and stage, requesting only the missing values. Recheck the target on return. A filled field does not prove login. |
| Receive a site result | Show it privately or save to the selected destination as requested. Return status, not the value. |

On Telegram the Kredensial button opens the matching request. Live Browser is a separate optional Mini App, not a way to transmit or display a secret. Each has its own HTTPS provider and network choice. Keep values out of messages, tool arguments, model context, logs and previews.

## External credential providers

To use a trusted MCP server already configured in Hermes or a compatible local CLI, merge the relevant entries into your profile settings. Replace the example server, tool names and executable path with your own. Use a unique alias for each store, distinct from `keychain` and existing providers.

```yaml
plugins:
  entries:
    original-chrome-default:
      mcp_allowlist: [vault_tim]
      settings:
        private_connectors:
          hermes:
            kerja: {mcp: vault_tim, read: baca_privat, write: tambah_privat}
            lokal: {cli: /opt/tools/vault-helper, read: get, write: add}
```

Choose the store by alias, not by sending a secret in chat. Configure `read`, `write` or both. For a CLI, use an absolute path and one operation argument. Requests and results use MCP tool arguments and results or CLI standard input and output. Do not put secret values in command arguments or environment variables.

Requests include `kind`, `label` and, for a site, `origin`. A read returns `{"secret":"…"}` or `{"status":"not_found"}`. A write also receives `secret` and returns `{"status":"saved"}` or `{"status":"label_exists"}` without overwriting an item. Use a provider that does not record private values in logs or progress messages.

## Native compatibility

The following instructions apply only if the installed Hermes tools support these operations. A custom gateway's temporary DM handle is not the Kredensial Mini App.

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
| Apple Passwords asks for the Mac password inside the passkey confirmation | Keep the passkey flow on the original tab. The agent confirms once, then checks the account and result on the site. Never include a password in chat. |
| A separate system prompt is visible | It is not the Apple Passwords passkey sheet. Its presence is not evidence of a request by this tab or a successful login. |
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
