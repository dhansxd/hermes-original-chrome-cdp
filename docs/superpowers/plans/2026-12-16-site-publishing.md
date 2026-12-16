# Stage 5 · Comment replies and scheduled publishing

Run [stage 5](../specs/2026-12-16-site-extensions-design.md#7-urutan-implementasi-dan-syarat-lulus) inline with `superpowers:executing-plans` on `codex/chrome-site-extensions`. Work alone. The comparison commit is `98f0a59`.

**Goal** — Prove correct child replies and one-time or recurring publication on controlled loopback fixtures. Retain independent activation of the existing actions.

**Architecture** — Reuse the native helper, observer, model ticket and SQLite intent protocol. Match both the post ID and parent comment. Key publication by stable plan ID and the scheduled instant from the Hermes host, normalized to UTC. Hermes owns one-shot and recurring schedules. The local test assumes a 60-second publication window from each scheduled instant. Mark missed slots and do not publish a backlog.

**Constraints** — Original Chrome through native `browser_exec`, disposable Hermes profiles, local scripted model and synthetic text. No public interaction, external recipients, new scheduler, default installation changes or upstream edits.

- [x] Add failing `tests/test_site_publishing.py` cases for parent identity, deleted comments, proofs, duplicate jobs, timezone offsets, missed occurrences, identical content, replay, unresolved effects and independent disablement. Run `hermes --run-module unittest discover -s tests -p test_site_publishing.py`.
- [x] Extend local catalog controls in `site_packages.py` and the existing `act_site` path in `site_actions.py`. Reuse action locks and draft binding. Repeat all site unit tests.
- [x] Run `tests/live_site_publishing.py` via Hermes and original Chrome with two profiles. Exercise 20 normal and fault trials per operation, check server-side destinations, real schedule identities, evidence, cleanup and privacy.
- [x] Update the existing skill, tutorial, README, PLAN and PRD. Run unit tests, validation and previous live suites on comparison and candidate. Check the default installation and staged privacy, then record SHA and evidence.
