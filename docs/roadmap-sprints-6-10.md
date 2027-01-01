# Sprints 6–10 · Reliable intake and delivery

Proposed sequence after [Sprints 3–5](mvp-stability-checkpoint.md) and
[PR #42](https://github.com/arman-megatron/iran-job-aggregator/pull/42).
The first question is whether a new, dated vacancy can reach a confirmed
send through the normal workflow. Queue changes cannot create that supply.

## What happened on December 30–31, 2026

- [Cloud #26](https://github.com/arman-megatron/iran-job-aggregator/actions/runs/52823141143)
  confirmed a send on December 30 at 19:26 UTC. On December 31, cycles
  [#27](https://github.com/arman-megatron/iran-job-aggregator/actions/runs/52872135449),
  [#28](https://github.com/arman-megatron/iran-job-aggregator/actions/runs/52926979551)
  and [#29](https://github.com/arman-megatron/iran-job-aggregator/actions/runs/52998187011)
  each skipped the same three prior-day reviews and reported zero eligible
  jobs and zero sends. The scheduled review encountered access barriers.
- Separately, health checks #5–8 recorded schedule ages of 325, 204, 186
  and 278 minutes. The first also failed Telegram preflight. Later checks
  passed preflight. The original failure stage and the cause of each trigger
  delay remain unknown.
- PR #42 added [supply-aware alerts](ops-health.md). The scheduled editorial
  task separately switched to a [public reader first](editorial-source-playbook.md).
  [Main CI](https://github.com/arman-megatron/iran-job-aggregator/actions/runs/53016771555)
  passed 323 tests. A live post-change send still needs independent confirmation.

## 6 · Verify dated vacancies end to end

**Backlog** A01, A03, B02, B10, E13. Trace the next normal review from a
dated Jobinja link through the original vacancy, application route, history
check, editorial PR, exact-head Tests and publication journal. Record the
first failed step, including inaccessible pages or ambiguous dates.

**Done when** a genuinely new vacancy has one matching confirmed send and
no duplicate. A zero-input review documents the blocker and leaves this
live acceptance check open. Never refresh yesterday's date to pass it.

## 7 · Identify which sources produce usable leads

**Backlog** A03–A05, E13. Compare the public reader with historical
browser-first outcomes. Keep the same 11 sources. Record the access method,
attempts, readable originals, verified posts and hold reasons per source.
Use [the existing attempt audit](editorial-source-playbook.md) and test the
one-time escalation for consecutive technical or date-evidence failures.

**Done when** two consecutive scheduled reviews account for all 11 sources
each, the totals reconcile, and the handoff distinguishes blocked access,
search-only leads, missing dates and genuine zero yield. Unknowns stay explicit.

## 8 · Measure seven complete UTC days

**Backlog** A02, E02, E14. Use [the stability report](mvp-stability-checkpoint.md)
and [cycle reconciliation](cycle-reconciliation.md). Track unique new verified
vacancies, selected rows, eligible observations, attempts, confirmed sends,
uncertain outcomes and duplicates separately. Compare actual trigger gaps
with periods of waiting work. Collect evidence from Sprint 6 onward.

**Done when** seven completed UTC dates are reconciled or explicitly marked
incomplete, and the report identifies the main constraint. Missing evidence
keeps readiness open. Evaluate an independent scheduler only if measured
delays strand eligible work. No automatic failover.

### Capacity and targets

The earlier three-per-day editorial aim and the offline report's 20 new
verified vacancies per day measure supply at different ambition levels.
Eight scheduled review slots allow up to 96 direct attempts and 24 selections
if every slot runs. With N completed reviews use 12N and 3N instead. These
are upper bounds. Stop when three are selected. Do not equate selections,
unique vacancies, delivery attempts, and confirmed sends. Measure actual
yield using [daily observations](daily-operations.md).
No volume target overrides quality. Report confirmed deliveries divided by
attempts against the 95% target and count confirmed duplicates against zero.
With no attempts, the delivery rate is undefined.

## 9 · Prove recovery on an authorized snapshot

**Backlog** F05, F06, F09. Run the [recovery drill](backup-recovery.md) on
a fresh, authorized, privately stored production export. Restore in isolation
with no publisher attached. Record freshness, restore time and discrepancies.

**Done when** schema and all job and journal rows match, including unresolved
claims. Without an authorized fresh export, keep the migration gate closed.

## 10 · Test a persistent queue in isolation

**Backlog** E01, E04, E07, E08, E10, E15. Extend the [queue rehearsal](queue-plan.md)
with a local transactional prototype. Simulate concurrent consumers, restarts,
expiry at UTC midnight, a disabled publisher and ambiguous acknowledgements.
Compare with the existing publisher before deciding whether to migrate.

**Done when** competing workers cannot claim the same vacancy twice,
unresolved sends block further publication, expired jobs stay out, and
simulations respect one send per cycle and a minimum 15-minute gap. Document
a go/no-go decision and rollback procedure. Live activation requires verified
recovery and explicit approval of any new release policy.

Keep review evidence, exports and operational reports private. This roadmap
changes no credentials, sources, workflow schedules, batches or sending limits.
