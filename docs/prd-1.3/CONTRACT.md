# Original Chrome · branch contract 1.3

This is the development contract, not a claim of release readiness. It replaces the conflicting parts of AGENTS, PLAN, README, HANDOFF, the tutorial, credential guide and skill on this branch. Historical releases and their tests remain distinct.

**Live acceptance, 27 December 2026.** Only a real Hermes Main agent turn (9router → Flagship) may drive the installed candidate on real sites. Isolate the Hermes profile, not the user's already running, signed-in Chrome. Never launch another Chrome, copy browser data or replace the native CDP endpoint. Preserve the [confirmed macOS flow](G5.md#hermes-main-dan-chrome-asli) at 1443d01 without changing or re-running it. CAPTCHA: preserve Site Extensions and the automation through 0132a8a; implement the research findings and run code tests only, not live challenges. Do not infer a production result from these tests. Skip Windows. Stop before any daily installation or activation.

| Subject | Native compatibility (default during development) | Explicit independent mode |
|---|---|---|
| Writer | Existing provider and upstream browser_exec | Plugin action router and pinned local engine via the same ownership relay. One writer for the life of a task. No fallback to a different tool, profile or device on error. |
| Integration | Existing provider, profile, tool and job contracts | Same plugin, public Hermes adapter; explicit runtime and workspace. No patching the host, native schema or handlers. |
| Sites | Existing optional, removable packages and automation contracts | Compatible packages first, then verified local controls, then DOM if no match. Only successful, requested, non-private interactions may inform candidates. No passive recording, automatic package rewrite, resurrecting disabled jobs or guessing effects. |
| Private data | Host/provider features actually available at runtime | Purpose-bound private input or reference, with optional separate storage even for non-login values. No raw read tool, transcript, recording, automatic provider change or assumption that a fork feature exists on Main. |
| Verification | Keep existing integrations separate from the new executor | Let the site, OS or user complete personal challenges, resume the same task on fresh evidence; no automatic replay. |

Both modes preserve the original Chrome selection, consent, profile, other sessions, keep/resume ownership, window and cleanup guarantees. Do not install or activate this branch in a daily environment as part of development. Test with isolated state. Never commit runtime data or private logs. Revert by selecting the last verified build after draining its writer; preserve state, reconcile uncertain effects, do not restore a stale ledger.
