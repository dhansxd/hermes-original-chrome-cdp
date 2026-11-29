# Contributor instructions

Read the [active browser contract and checklist](PLAN.md#1-status-dan-langkah-berikutnya)
before planning, changing, or testing anything in this repo. Use that contract
to interpret older docs, commits, and reference repos. Check the actual diff
and verification evidence before calling a checklist item complete.

## Product scope

- The goal is general browsing in the user's installed Google Chrome over CDP
  through Hermes's native `browser_exec`. Reuse Hermes's CDP support. The plugin
  adds Chrome profile selection and task window ownership to that path. Preserve
  the native browser harness capabilities for the task's Chrome targets.
  Site controls extend the native tool and provide shortcuts for repeated UI work.
- A site extension consists solely of reusable UI button mappings. Use one
  catalog and one click resolver for every HTTP(S) origin. A site's name
  identifies its data. Keep site-specific executable workflows out of this design.
  Register the site on the first observed visit. A verified click adds or
  repairs its button. Reuse it when Hermes next names the target, including
  when the visible label differs from the requested name. Reuse verified
  identities across pages, projects, accounts and Chrome profiles on the same origin.
  Resolve link destinations and confirm effects in the current window. Lookup, repair and
  screenshot continuation all belong to the original named click in the
  agent's owned window. The agent supplies the target; the plugin resolves it.
- Expose one catalog entry for each visited origin with its initial and learned
  buttons together. Keep private page paths out of the directory. Clicking a
  named control may require checking the current composer or a previous
  submission. Preserve those checks when a site's markup changes.
- Publish the button catalog as a separate, downloadable data file. Export
  and import the same format for backup, migration and sharing. Preserve
  local mappings on import. Share verified controls between active tasks
  as soon as they are saved, with each task operating in its own window.
- Check general browsing on a site without an extension. Judge each mapped
  control by what it does in the site UI. A site's service behavior or the
  completion of one example task does not define general browser acceptance.

## Browser tasks

- Hermes upstream owns all chat behavior, including ordinary messages sent
  during an active turn, message priority, slash commands, steering,
  interruption, model responses, and non-browser tools. The plugin supplies
  explicit browser controls and progress readers. It must not rewrite replies,
  insert automatic tool calls, or reroute terminal or native browser scripts
  to check progress.
- Keep `browser_exec` as the single browsing tool. Use Hermes's native
  harness and documented helpers in the same Chrome session as site controls.
  Keep `browser_app` out of the manifest and registry. Verify both general
  browser capabilities and site controls in a fresh session.
- Manage plugin activation with the official Hermes commands. Select Original
  Chrome manually after enable, and restore the previous browser settings
  manually before disable or remove. The Git URL is the supported install
  source for this plugin.
- Install and update all plugin code, guides and bundled button data from
  one revision. Preserve verified mappings from earlier versions as ordinary
  catalog entries. Register newly visited sites through the same catalog.
- Verify install, update, disable, re-enable, remove, and clean reinstall in
  an isolated Hermes profile. Disable keeps the installed code and settings
  for re-enable. Remove must leave no active tools, provider, skill, or bundled
  package source. Treat full removal of plugin-owned data as an explicit
  uninstall step using the shipped cleanup command and the upstream manager.
  A full reinstall starts with an empty learned catalog. Update and disable keep
  the catalog. Keep all other Hermes data and Chrome profiles out of that
  step. Follow the active lifecycle checklist in PLAN.md.
- Keep one click implementation in `browser_exec`. Native `click(target)` and existing structured callers dispatch the same named click. General native helpers run in the owned task window without a required site command. The agent
  names the UI target. The plugin automatically tries the matching catalog
  button first, then uses the DOM and, if needed, a screenshot. This applies
  equally to supplied, imported and learned mappings. A screenshot position
  is accepted only to continue a click that returned a screenshot ID. Verify
  that restoring native helpers preserves this invariant, including JavaScript,
  native mouse input and CDP calls. Keep click dispatch behind the same action.
- Resolve catalog IDs internally. The plugin registers each visited site and
  saves verified button mappings automatically. Missing-control reports can
  describe an unresolved gap independently of this automatic learning.
- Reuse native helpers for browser actions such as choosing files, scrolling,
  keyboard input, waiting and inspecting frames. Scope the helpers to the task's
  tab or window. Keep Chrome-wide operations and other agents' targets isolated.
  Check helper access on real sites, including sites with an empty catalog.
- Use one owned window in the original Chrome for the entire task. Reuse its
  CDP session for clicks, typing, progress checks, result collection and any
  requested delivery. Keep the other agents' and manual windows independent.
- Use one selected Chrome device per Hermes profile. Select Chrome profiles
  within that device. If Chrome on the selected device is unavailable, report
  the failure without opening Chrome on another device.
- Make the browser and relevant installed controls discoverable in a fresh
  Hermes session through the normal tool and skill catalogs. A request that
  only names the task must suffice. Keep routing independent of conversation
  memory, personal prompts, and user instructions about which tool to call.
- Treat pending work as progress. Verify the requested outcome and complete
  every requested step before the final answer. Close the task's owned browser
  resources at completion unless the user request calls for keeping the
  window. Use the existing cleanup for Stop or failure.
- Use a mapped or learned control when it can be matched. If this fails
  before dispatch, the plugin checks the DOM and uses a screenshot if needed
  in the same window. Verify the outcome before repeating any dispatched click.
  Record confirmed UI gaps and reuse controls whose effects were verified.
- Keep Chrome in charge of profiles, login, and cookies. Drive the real UI
  through CDP and never copy or export cookies. Preserve the existing Chrome
  startup, profile selection, debugging consent, ownership and cleanup behavior.
- Follow the documented one-time Chrome Remote debugging setup. After that,
  exercise the plugin's native startup and consent path in tests for stopped
  Chrome, Chrome without windows, and Chrome with existing windows.
- Use OpenCLI only as a reference for mapped UI controls on relevant websites.
  Browser architecture, session ownership and tool selection follow this repo.
- Treat examples as examples. Add only behavior the user requests. Read the
  repository history and existing site integrations before changing their
  contracts. Keep Hermes and 9Router core on their upstream code.
- Keep an owned window across turns only through an explicit window-control
  call made for the user's request. Resume and close it by its exact session
  ID within the owning Hermes conversation.

## Working in this repository

- Read HANDOFF.md for the historical reset-recovery handoff. Read the relevant
  README, tutorial, and site guides before changing their behavior.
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
  Apply button-learning and reuse fixes to the common resolver across sites.
- Keep changes within this plugin. Preserve Hermes core and managed dependencies.
- Protect other agents' and manual Chrome targets during every test and cleanup.
- Keep credentials, browser state, personal identities, private media, and runtime
  logs out of commits. Scan staged changes before committing.
- Complete regression checks before publishing a change. Verify the remote SHA
  after an authorized push.
- Report failed tests and pushes accurately. Do not force-push unless the user
  explicitly authorizes the history replacement for the task.
- Work alone for this project. Keep browser verification free of content generation.
