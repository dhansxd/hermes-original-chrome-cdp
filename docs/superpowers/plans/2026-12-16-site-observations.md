# Stage 3 · Scheduled observation implementation plan

Use `superpowers:executing-plans` inline on `codex/chrome-site-extensions`. Work alone.

**Goal** — Prove [stage 3](../specs/2026-12-16-site-extensions-design.md#7-urutan-implementasi-dan-syarat-lulus) on synthetic pages, including concurrent and interrupted observations.

**Architecture** — Load an optional observation mapping from a stage 2 catalog. A requested observation session links Hermes's active cron occurrence to its selected Chrome device and profile. Native `browser_exec` reads ID attributes and pagination. SQLite stores hashes and aggregate results in profile-local plugin data. Activate with a complete baseline. Each later complete scan commits new identities and its checkpoint together.

**Stack** — Existing Hermes scheduler, fake model, original Chrome via CDP, Python standard library.

## Constraints

Keep native handlers, tool schemas and session routing. No sending, clicking, generated content, live accounts or persistent job in the default profile. Run scheduled tests only in disposable Hermes homes on loopback. Compare to `b96ccd7`.

- [x] Add failing `tests/test_site_observer.py` scenarios. Run `hermes --run-module unittest discover -s tests -p test_site_observer.py`. Cover history, own items, ambiguous rows, overlap across pages and jobs, changed account, partial or reordered results, interruptions, restart and loss of state.
- [x] Add `site_observer.py`, reuse the reader and installer in `site_reader.py` and `site_packages.py`, and record the host identity for explicit scheduled observations in `plugin.py`. Verify with the site unit suite.
- [x] Use `tests/live_site_observer.py` to run the native Hermes scheduler with two simulated sites. Measure 10 empty and 10 populated cycles, timing, dispatch delay, token usage, calls and window ownership. Check receipts, privacy, recovery and absence of effects.
- [x] Update the existing skill, tutorial, PLAN, README and PRD. Run the unit suite, plugin validation and both earlier live tests on the comparison commit and candidate. Check installed files and staged privacy before committing. Record environment, results and limits.
