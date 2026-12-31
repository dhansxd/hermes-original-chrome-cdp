# Contributor instructions

## Development on dev/prd-1.3

Follow the [PRD 1.3.1 contract](docs/prd-1.3/CONTRACT.md) and the approved checklist. Requirements are not evidence of runtime support. Work on the authorized stage only.

- Keep the official Browser Use CLI intact. Before adding an adapter or declaring a missing feature, compare the same operation directly in the installed CLI and through the plugin. A package, a learned control and `read_controls` are conveniences, not prerequisites or a list of supported actions. Prefer DOM or accessibility; screenshots last.
- Keep the existing provider. Independent tasks use `original_chrome` through the upstream Browser Use CLI and Site Extensions relay. Preserve the native tools without using them as a second writer or fallback.
- Preserve Chrome profiles, ownership and recovery. Active agents and subagents work in separate windows. Do not change or retest R08, including its callers.
- Learn and repair controls and automations from verified use, separately from package sources. Ask and wait before disabling or deleting. Preserve user data, scheduled jobs and pauses.
- Private exchange supports any secret, with or without a site. Use the requested source. The optional Kredensial and Live Browser Mini Apps are separate; neither is a prerequisite for the other. Keep private data out of the stream.

Read [PLAN.md](PLAN.md), [HANDOFF.md](HANDOFF.md), the README and the tutorial before changing the provider.

## Stable provider contract

The following describes the stable/native baseline, not the independent executor, catalog or storage contract. Its old test and deployment instructions are not active.

- Register original Chrome as a browser provider. Add only capabilities missing from the installed Hermes and Browser Harness. Never patch, replace or restrict their native tools, handlers, schemas or page actions. Keep clicks, typing, forms, DOM, screenshots, uploads and downloads in native `browser_exec`.
- Follow the user's sign-in or sign-up instructions and the form or prompt currently visible. Honor an explicit password manager at each step. Otherwise use the available choices without a preferred manager, site-specific rules or a fixed sequence. Use Hermes's existing `browser_vault` for supported fields when appropriate. Saving credentials is optional. Leave storage to the user's existing password manager or Hermes, and OTP prompts and TOTP generation to Hermes. Keep sign-up and other web forms in the native browser. Do not add a second credential store or login flow.
- For native account choices outside a page, keep `chrome_profiles` action `auth_prompt` on demand and bound to the initiating task's tab and window. Expose the current choices in display order. The agent chooses from the user's request and the current dialog. The plugin only executes that choice. Handle both saved-account selection and Continue on a matching passkey sign-in sheet for the requested site and account. Keep device verification separate from remote debugging consent. Do not add a separate skill or depend on `computer_use`.
- The goal is automatic form filling, registration, sign-in and sign-out with user-supplied or saved details. Passkeys, 2FA, any site verification and macOS verification belong to the same task. A verification prompt alone must not end the agent's turn. Any verification or challenge a site shows is ordinary site behavior, not a special feature: the agent handles it itself through native `browser_exec` in the task tab and continues the task. Never hand a challenge to the user. The agent resolves the macOS dialog itself too: it signs in with the Mac password from a stored Keychain service, or with the Mac password the user entered through the Kredensial Mini App when no stored secret exists — never waiting for the user to click or type in the dialog. Only macOS verification triggered by Google Chrome for the requested task is in scope. The user does not require a tab ID for a system prompt. Preserve browser ownership and keep credentials outside the plugin.
- The pre-tool hook selects the owned session. Keep device selection, default and individual profile selection, subagent rules, original Chrome startup and connection consent. Each task starts in its own window. Chrome or Browser Harness may open additional tabs or windows for that task. Track them by ownership throughout browsing, retention and cleanup. Agents may share a profile. Preserve manual and peer tabs and windows.
- Use one selected device. Report a failure on that device. Use the actual Chrome profile through CDP without copying cookies or starting a second Chrome application.
- Ordinary task windows close when the task ends. Keep a window when requested, resume its exact session in the same conversation, and close it when requested. The same ownership and resume rules apply to every website and Hermes entry point. Keep the existing stop, interruption, disconnect and cleanup behavior.
- Use Hermes’s official plugin manager. Document the manual browser-provider selection and switch-back steps. Keep Hermes chat, replies, tools, core, Browser Harness and 9Router upstream.
- Preserve native package management and its history. The stable branch uses explicit catalog edits. This does not prevent learning from verified actions in independent mode. Approval is required before disabling or deleting controls or automations.

## Working in this repository

- Read HANDOFF.md for the active documentation, and read the README and tutorial
  before changing the behavior they describe.
- Read and apply the user's coding guidelines before modifying code.
- When Dani corrects a rule, update the active plan and conflicting guidance
  in the same discussion, including during design and review.
  Record explicit prohibitions and behavior the user rejects as constraints.
  Apply those constraints when reading the plan, guides and Git history before
  planning or editing. Correct or remove conflicting guidance at its source.
  Keep suggestions and examples out of the contract unless the user adopts
  them. Label historical behavior as such.
- Make the smallest change that addresses an observed issue or requested feature.
- State material assumptions and concrete success criteria. Reuse existing code
  and keep planning and verification proportional to the change.
- Preserve native Hermes provider registration and execution for `browser_exec`.
- Keep changes within this plugin. Preserve Hermes core and managed dependencies.
- Protect other agents' and manual Chrome targets during every test and cleanup.
- Keep credentials, browser state, personal identities, private media, and runtime
  logs out of commits. Scan staged changes before committing.
- Complete regression checks before publishing a change. Verify the remote SHA
  after an authorized push.
- Report failed tests and pushes accurately. Do not force-push unless the user
  explicitly authorizes the history replacement for the task.
- Work alone for this project. Keep browser verification free of content generation.
