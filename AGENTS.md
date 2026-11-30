# Contributor instructions

Read [PLAN.md](PLAN.md), [HANDOFF.md](HANDOFF.md), the README and the tutorial before changing the provider.

## Stable provider contract

- Register original Chrome as a browser provider. Hermes owns the native browser_exec handler, schema and page code, including clicks, typing, forms, DOM, screenshots, uploads and downloads.
- The pre-tool hook selects the owned session. Keep device selection, default and individual profile selection, subagent rules, original Chrome startup and connection consent, and one window per task. Agents may use the same profile concurrently. Preserve manual and peer windows during startup, browsing and cleanup.
- Use one selected device. Report a failure on that device. Use the actual Chrome profile through CDP without copying cookies or starting a second Chrome application.
- Ordinary task windows close when the task ends. Keep a window when requested, resume its exact session in the same conversation, and close it when requested. Keep the existing stop, interruption, disconnect and cleanup behavior.
- Use Hermes’s official plugin manager. Document the manual browser-provider selection and switch-back steps. Keep Hermes chat, replies, tools, core, Browser Harness and 9Router upstream.
- Reusable clicks, site extensions, catalog import and export, and learning belong on an experimental branch. Preserve its history and previous user data during stable upgrades.

## Local Mac catalog experiment

Keep catalog selection inside the provider. An ordinary native click on a known control must benefit from its saved locator without requiring the agent to opt in. Treat visible and accessible names as ways to identify the same control. Preserve the exact target, side effects and return value of native browser code, including when a saved locator is stale or the agent supplies a coordinate. Verify ordinary native code as well as named requests on real pages.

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
