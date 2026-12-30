# Source-to-editor handoff (A01–A05 / B10 / E13)

The bounded source review records eleven sources, even when no new listing is
eligible; a source page that cannot be read is not proof of no vacancies. The
local editorial queue verifies structural consistency and binds manual
observations to exact records and history. This tool cross-checks the final
selection against both artifacts before a separate editorial PR.

```powershell
python -m tools.source_handoff --review $review --batch $candidates --queue $queue
```

All inputs are private and should be the exact same day's source review,
proposed batch (at most three), and its matching editor queue generated using
the current base main history. For a zero-result review, provide empty batch
and queue lists; leave the production batch unchanged. This check is bounded,
count-only and has no network or publication code. It rejects exceeding
per-source verified observations or selecting a held/changed/stale candidate.
A matching queue is still a manual attestation, not proof of truth or
authorization; do not fabricate one. No real review files belong in GitHub.

Keep verified observations, selected listings, actual confirmed sends, and
remaining live queue distinct. The handoff leaves the last two unknown, even
when selection is zero. Only authoritative Cloud logs and private journal
evidence can establish send outcome or live pending state.

## Diagnose low publication volume without unsafe replay

1. Check the last editorial run: scheduled time, actual result, each source
   status and direct review counts. A successful quiet run is not proof that
   there are no jobs in Iran.
2. Check main and last batch: same UTC review day, direct source identity,
   deduplication history and current eligibility, not just count in input.
3. Check Cloud job aggregator and independent health history. Scheduled
   executions and batch-push executions are different. A successful CI run is
   not a collector cycle or a delivery. A 30-minute schedule is best effort;
   no job is guaranteed at each tick.
4. Distinguish zero eligible, already confirmed, pace delay, expiry, blocked
   source, runner failure and uncertain publication. If an outcome is
   uncertain, stop rather than repeat a run. Under no condition fill a quota
   with stale, unverified or duplicate listings.

The existing editorial schedule and authorized source list are unchanged.
