# Original Chrome · branch contract 1.3.1

On `dev/prd-1.3`, use the approved PRD 1.3.1 and this contract for development. These are requirements, not a list of verified features. Keep the Site Extensions provider `original-chrome-default`, its existing data and the local changes. Do not restart from an older branch. The stable instructions in AGENTS, PLAN, README, HANDOFF, the tutorial and credential guide describe native compatibility or specific past builds. They do not override the selected mode.

**Live acceptance.** Only a real Hermes Main agent turn (9router → Flagship) may drive the installed candidate on real sites. Isolate the Hermes profile, not the user's already running, signed-in Chrome. Never launch another Chrome, copy browser data or replace the native CDP endpoint. Preserve the [confirmed macOS flow](G5.md#hermes-main-dan-chrome-asli) at 1443d01 and local CAPTCHA through 0132a8a and 9bca0dd, including callers. Neither change nor retest either flow. Historical evidence is scoped to its revision. Skip Windows. Stop before any daily installation or activation.

| Subject | Native compatibility (default during development) | Explicit independent mode |
|---|---|---|
| Writer | Hermes `browser_exec` and the [native skill](../../skills/chrome-profiles/SKILL.md). | The [independent skill](../../skills/independent/chrome-profiles.md) uses `original_chrome` → official Browser Use CLI → Site Extensions relay → the task's Chrome tab, including site jobs. Keep the full upstream CLI; the Harness it ships is a dependency, not a second executor. |
| Integration | Preserve the existing provider, profiles, tools and job contracts. | Hermes Main supplies conversation, identity, reasoning, scheduling and public plugin APIs. The plugin owns its browser runtime and workspace. Do not patch host handlers or schemas. |
| Sites | Keep installed packages, controls and automations available. | Use a matching automation first, then a verified named control, then CLI/DOM for an uncovered step. No package is required. A conflict or uncertain result is not a missing control. |
| Private data | Use only host/provider operations actually exposed in this session. Custom gateway handles are not a Hermes Main prerequisite. | Accept any secret type from the requested source, for standalone storage or viewing, transfer or site use. No site, Chrome session or URL is required for standalone operations. |
| Verification | Keep existing integrations | R08 remains unchanged. Reconcile results before resuming; do not replay an action. |

**One writer.** Provider registration alone does not select an executor. Keep native compatibility available, but never share a target between executors or switch executors, accounts, profiles or devices to work around an error. Check the actual route before crediting a result. A native result is not independent evidence.

**Site Extensions.** Preserve catalog versions, bindings, pauses, monitors, chatbots, schedules and recorded effects. Code-only jobs do not need a model. A model step uses the authorized input for that step. Dyra may learn, add, repair and update controls and automations from verified use without a separate request. Keep local knowledge apart from package sources; do not record private browsing, form values or unused controls. Ask and wait for approval before disabling or deleting. Learning does not authorize running a job or repeating an effect.

**Compatibility.** Both modes preserve the original Chrome selection, consent, profile, other sessions, keep/resume ownership, window and cleanup guarantees. Do not install or activate this branch in a daily environment as part of development. Isolate the test Hermes profile, not Chrome or the user’s HOME. Never commit runtime data or private logs. Revert by selecting the last verified build after draining its writer; preserve state, reconcile uncertain effects, do not restore a stale ledger.

## Chrome ownership and continuity

- Keep one main work window per active agent, including subagents. Two agents never control the same window, even on different tabs. Keep popups with their task and handle blocking prompts before acting underneath. The user can work alongside Dyra. Recheck the target, account, draft and result after manual changes.
- Moving a task tab into a personal window grants no access to other tabs. Return a task tab moved into another active agent's window to its owner's main window. A manual tab remains personal. Reuse an idle retained window only on request. Attach to a user-created window or tab only on explicit request. Detach from borrowed windows without closing unless asked.
- Minimize is not cancellation. Work in the background where possible and restore the same window automatically when needed. Retain a window on request or while waiting for a manual step. Retention has no implicit deadline and survives Hermes restarts and updates. Resume across sessions or channels using Hermes identity and the recorded owner, not model memory.
- A countdown applies only to its window. At expiry close that window with all its tabs even if minimized or in use. For new work, extend the timer if needed or ask. If it expires first, recover unfinished work in a new window.
- During active work recover a needed tab, window or original Chrome after closure. Resume interrupted work when Hermes returns, checking uncertain effects first. Never reopen completed, cancelled or merely retained work automatically. This product requirement does not authorize launching Chrome for acceptance tests.

## Private exchange and Telegram

Use the requested local store, external tool or password manager directly when it suffices. Ask about ambiguous accounts, sources or destinations; do not silently substitute providers. Respect explicit manual input. Request only the missing fields for the current step. Recheck the destination after a reply, then continue the related task once. Viewing is not saving; filling is not proof of login. A website result can go to private display or the requested store. Keep private values out of chat, model context, generic tools, logs, catalogs and previews. A dedicated native OTP reply, where offered, is a distinct messaging path, not private form input. Use Hermes identity across channels, not a plugin account registry.

Two separate, optional Telegram Mini Apps open from their own DM buttons. Each has its own HTTPS provider and network selection: ordinary internet without a VPN, or an optional private network such as Tailscale. Neither opens or configures the other. Ordinary browser work requires neither.

- **Kredensial (R09–R11):** private input or display. Match the title, fields and action to the request or live form. Support standalone operations. Cloudflare or another HTTPS provider can be selected. No streaming infrastructure is required.
- **Live Browser (R15):** show moving previews, full screen, tab selection and direct input only for task tabs in agent-created, agent-owned windows. No desktop, borrowed windows, private tabs or secret content. Clear images during private steps. Check the target again before input. Closing the view does not stop the task. Prefer direct WebRTC; Cloudflare is the initial provider for HTTPS, signaling and TURN when relay is needed. The provider is replaceable.

## Evidence and limits

Use `04-Backlog.md` and `05-Verifikasi.md` in `PRD-Original-Chrome` for acceptance, not the archived check counts. [STATUS](STATUS.md), [VERIFICATION](VERIFICATION.md) and G0–G6 preserve scoped evidence by revision. The former Telegram panel (T44–T45, V45–V47) stays withdrawn. It does not prove Live Browser (T46–T47, V48–V50). T25/V35 require markers before real private input; V35 remains failed. G6 is not authorized.
