# Original Chrome · branch contract 1.3.1

This is the development contract, not a claim of release readiness. It replaces the conflicting parts of AGENTS, PLAN, README, HANDOFF, the tutorial, credential guide and skill on this branch. Historical releases and their tests remain distinct.

**Live acceptance.** Only a real Hermes Main agent turn (9router → Flagship) may drive the installed candidate on real sites. Isolate the Hermes profile, not the user's already running, signed-in Chrome. Never launch another Chrome, copy browser data or replace the native CDP endpoint. Preserve the [confirmed macOS flow](G5.md#hermes-main-dan-chrome-asli) at 1443d01 and local CAPTCHA through 0132a8a and 9bca0dd, including callers. Neither change nor retest either flow. Historical evidence is scoped to its revision. Skip Windows. Stop before any daily installation or activation.

| Subject | Native compatibility (default during development) | Explicit independent mode |
|---|---|---|
| Writer | Existing provider and upstream browser_exec | Official Browser Use CLI via the Site Extensions relay, including for site jobs. Harness is the CLI's upstream dependency, not a replacement executor. Never switch tools, profiles or devices on error. |
| Integration | Existing provider, profile, tool and job contracts | Same plugin, public Hermes adapter; explicit runtime and workspace. No patching the host, native schema or handlers. |
| Sites | Existing optional, removable packages and automation contracts | Compatible automation, then verified controls, then general CLI/DOM if absent. Learn, repair and update from verified use only. Ask before disabling or deleting. No private data, passive recording, package overwrite, resurrecting jobs or replaying uncertain effects. |
| Private data | Host/provider features actually available at runtime | Any secret: local or external source, private input, view, save or use. No Chrome prerequisite for standalone operations. Follow Hermes identity; ask if ambiguous. Telegram Mini App is only for private exchange, never remote browser monitoring. Keep site monitors. No values in generic tools, transcripts, logs or model. T25/V35 precede real private input. |
| Verification | Keep existing integrations | R08 remains unchanged. Reconcile results before resuming; do not replay an action. |

Both modes preserve the original Chrome selection, consent, profile, other sessions, keep/resume ownership, window and cleanup guarantees. Do not install or activate this branch in a daily environment as part of development. Test with isolated state. Never commit runtime data or private logs. Revert by selecting the last verified build after draining its writer; preserve state, reconcile uncertain effects, do not restore a stale ledger.

Keep active agents in separate windows. A user may work alongside the agent. Recheck changes before acting. Only connect to an idle retained or a user-created window on request, across sessions or channels. Detach from a user-created window without closing unless asked. A retained window has no implicit expiry. Close only the timed window at its deadline. Recover interrupted active work, not cancelled or merely retained work. Restore a minimized window when needed.

The 1.3 STATUS, VERIFICATION and G0–G6 reports describe previous builds. The audited 1.3.1 checklist supersedes their gates: T44–T45 and V45–V47 are withdrawn, V35 still failed and G6 is not authorized.
