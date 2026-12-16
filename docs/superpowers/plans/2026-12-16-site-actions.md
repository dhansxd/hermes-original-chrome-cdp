# Stage 4 · Controlled inbox simulations

Execute [stage 4](../specs/2026-12-16-site-extensions-design.md#7-urutan-implementasi-dan-syarat-lulus) inline with `superpowers:executing-plans` on `codex/chrome-site-extensions`. Work alone. Baseline `ab89009`.

**Goal** — Verify acceptance, fixed DM replies and model-assisted DM replies on local simulations. Preserve native Chrome, Hermes and existing catalogs.

**Architecture** — Use the stage 3 run, account binding and event ledger. In native `browser_exec`, lock one destination, recheck the page, commit intent before clicking and require DOM evidence before marking events complete. Hold ambiguous outcomes across restarts. Pass only synthetic text to a separate tool-free `ctx.llm` call, using an opaque task-bound reference.

**Constraints** — Disposable Hermes profiles, loopback pages and a local scripted model. No real inboxes, external recipients, live model, comment or publishing actions. No changes to upstream code, login flow, native tool schema or default installation.

- [x] Add failing tests in `tests/test_site_actions.py` for observed-event eligibility, reservation, interrupted actions and proof. Run `hermes --run-module unittest discover -s tests -p test_site_actions.py`.
- [x] Add optional declarative simulation controls to `site_packages.py` and implement the native helper in `site_actions.py`. Exercise request, text and draft paths separately. Keep message bodies out of reports and the ledger.
- [x] Exercise isolated host drafting, changed account or target, intervening human drafts and messages, conflicting workers, prompt injection and disabled packages. Run the site suite.
- [x] Use `tests/live_site_actions.py` with the real Chrome dispatcher, scheduler and local model endpoint. Verify at least 20 normal trials per operation plus fault repetitions, effect counts, reconciliation, privacy and cleanup.
- [x] Run the previous three live suites, unit tests and plugin validation on comparison and candidate. Check the installed copy, staged privacy and documentation. Record evidence, versions and limitations.
