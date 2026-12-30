# Production cycle inventory diagnostics (E02 / E14)

The collector schedule creates an opportunity to send, not a promise of
one post per half hour. A successful completed production cycle writes a
count-only `production_cycle_summary`. Read it alongside the last Cloud job
aggregator run and watchdog schedule/journal status; no run or failed run
cannot be diagnosed as zero inventory.

New counters split the previous aggregate exclusions:

- `editorial_batch_total`: structurally valid batch records, current or not.
- `editorial_current`: valid batch rows verified on the current UTC day.
- `editorial_stale_review`: a past verification without an explicitly
  expired validity date; this is **not** evidence that the underlying
  vacancy has closed.
- `editorial_deadline_expired`: batch rows whose declared validity ended
  before the present UTC date. The three disposition counts sum to the batch
  total in a successful, real unmocked production cycle.
- `candidates_before_public_checks`: unique pending row candidates before
  public-policy and rendered-length checks.
- `public_policy_excluded` and `message_length_excluded`: disjoint counts of
  candidate exclusions, together equal to `eligibility_excluded`.
- `candidate_limit_excluded`: eligible candidates beyond the bounded maximum
  examined for claims in a sending cycle (zero for preview). It is not a
  second queue length or proof that those candidates remain eligible.

Keep the existing `editorial_duplicate`, `curated_pending`, `eligible`,
`sent`, and `eligible_without_confirmed_send` counts. A current row may be
already published, duplicates may include refreshed unsent rows, and eligible
rows may be deferred by pacing or resolved elsewhere. Do not equate any of
these counts with a verified live queue size or infer cause from a single
cycle. Only a confirmed journal completion counts as sent.

Example interpretation: a completed cycle with total two, current zero and
stale two has no **fresh editorial intake** (not proof of no new openings in
the allowed sources). A positive eligible count but zero sent requires
review of pacing and the journal, not another manual run. A delayed or failed
schedule is its own fault domain and calls for inspecting the workflow logs;
never resend to manufacture a successful result.

Diagnostics do not access original links, collect extra sources, change the
date cutoff, insert or modify rows beyond existing behavior, alter the
schedule or public limit, claim jobs independently, send, retry, or expose
raw job fields or destination identifiers. Invalid batches still stop the
cycle; no partial diagnostics are presented as verified intake. No change
to the existing publication rules is made.
