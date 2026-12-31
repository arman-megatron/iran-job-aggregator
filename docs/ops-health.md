# Production watchdog

On main with PRODUCTION_ENABLED=true,
run Actions → Read-only aggregator health → Run workflow, or wait for the next
scheduled check (minute 23 of every hour UTC). Each run uses existing Actions
minutes and Turso read quota. No extra hosted service is required. Set alerts
for failed Actions runs in your GitHub notification preferences if desired.
Warnings appear in Actions annotations, without a separate notification service.

The watchdog performs the production Telegram preflight, aggregate SELECTs
on publication_attempts and jobs, a local check of the reviewed batch and a
read of the latest 20 scheduled runs on main. The existing getWebhookInfo
call supplies the bot-wide pending update count. A failed Telegram preflight
retains its internal stage code while suppressing exception text.
No intake polling, sending, schema migration, recovery or token refresh occurs.
Secrets are only mapped into the probe step. Never paste secrets into issues or
logs. Use the existing GitHub Actions secrets and protected main branch.

- health_utc is the current watchdog check. last_scheduled_start_utc and
  last_successful_scheduled_start_utc refer to creation times of collector runs,
  not watchdog executions. Push and manual runs are excluded. A missing success
  timestamp means none was found within the bounded history or lookup failed.
  A completed run does not imply publication. The half-hour collector is
  best-effort. At 75 minutes since the latest scheduled creation or latest
  successful scheduled creation, the check warns. At 180 minutes the
  schedule becomes stale and normally fails. A stale schedule stays a
  warning only while **all** of the following hold.
  - The newest scheduled run completed successfully less than 12 hours ago.
  - Telegram passed preflight and reported zero pending updates.
  - The production journal has confirmed history and no unresolved attempt.
  - Supply checks found zero pending rows and zero unconfirmed current entries.

  The 12-hour ceiling is an operating choice for a twice-daily editorial
  process. It keeps an idle channel from hiding a prolonged scheduling outage.
  Missing evidence, work waiting or a queued collector with a stale success
  retains the three-hour failure threshold. A failed check elsewhere still
  fails the workflow. The schedule age and stale status remain visible even
  when the annotation is a warning (`idle_warning=true`).
  The most recent failed completed collector also fails the check. The
  age in minutes, sample size, largest observed gap between scheduled
  creations and number of gaps at least 75 minutes are logged to show cadence.
  Historical gaps alone do not fail a currently healthy collector.
  Check the collector logs and the platform's Actions status.
- last_publication_utc is the last confirmed sent journal entry for the configured
  production destination, including pushes. No history or a 24h gap triggers a
  warning. The log also shows publication_age_minutes. Inspect candidate counts
  and rejection reasons before assuming outage.
  A sending claim older than 20 minutes anywhere requires manual review. Never
  replay or release it based on this check alone.
- Monitor and collector share GitHub scheduling. A platform-wide outage may
  suppress both. This is not an independent availability guarantee.

## Reading a quiet channel

Read the `supply` and `telegram` rows together with `turso_journal`.
`no_current_input` warns that the checked-out batch has no current rows and
no unexpired pending database rows were found. Check the latest private
editorial review for inaccessible sources, missing dates and duplicate holds.
`batch_exhausted` means the current IDs are marked published and no potential
rows remain. `potential_work` includes missing ingestion and counts before
deduplication, public policy and pacing. These are separate signals that
can overlap. Never add them to infer an eligible count. Pending rows cover
production intake, Telegram partners and stored web rows. Pending updates
can include unrelated bot traffic. These probes cannot see undiscovered
vacancies or predict a future collection. Use the journal for send confirmation.


The collector is scheduled twice an hour (UTC minutes 7 and 37). Actual
trigger creation may be delayed or omitted by GitHub. A push changing the
editorial batch can trigger an additional cycle. A successful scheduled run
with zero eligible jobs has nothing to send. The editorial review is a
separate supply process and does not run every time the publisher runs.

Each completed production cycle logs a count-only JSON event,
`production_cycle_summary`, in addition to the existing text logs:

| Field | Interpretation |
| --- | --- |
| editorial_current | Entries with a current review date in the batch |
| editorial_inserted / duplicate / expired | Counts from editorial ingestion |
| telegram_pending / curated_pending | Jobs selected from each intake before public eligibility filtering |
| web_sources_configured / web_sources_failed | Authorized directories configured and collection failures |
| eligibility_excluded / eligible | Public filtering exclusions and eligible candidates |
| sent | Confirmed sends in this cycle |
| eligible_without_confirmed_send | Eligible candidates minus confirmed sends, not an authoritative persistent queue count |
| outcome | preview, no_eligible, sent, or deferred_or_resolved |

A zero candidate count is evidence of no eligible supply in the run, not
evidence of no vacancies on the original websites. A nonzero eligible count
with zero sends can be normal pacing or a previously resolved claim. Inspect
the publication journal when necessary; never dispatch again solely for an
empty channel. The watchdog never retries or sends.

The hourly watchdog increases read-only Actions usage compared with the
previous six-hour schedule (up to 24 intended runs/day). No new service,
network source, credential, or automatic publishing retry is introduced.
For dependable half-hour delivery, a separate scheduler and a steady supply
of verified vacancies are needed. Neither is guaranteed by this watchdog.

## Token lifecycle

Use Settings → Secrets and variables → Actions → Variables for optional UTC
dates in YYYY-MM-DD format. Keep credential values in Actions **Secrets** only.

| Provider | Known expiry | Operator-selected review date |
| --- | --- | --- |
| Telegram | TELEGRAM_TOKEN_EXPIRES_ON | TELEGRAM_TOKEN_REVIEW_ON |
| Turso | TURSO_TOKEN_EXPIRES_ON | TURSO_TOKEN_REVIEW_ON |

Leave unknown expiry blank. Set a review date independently to check access
and replacement readiness, even when the provider gives no expiry. No review
date means no reminder. Review due within seven days or overdue produces a
warning without declaring the token expired. Invalid dates fail the check.

For known expiry, days 2–7 warn. At one UTC calendar day remaining
(`due_tomorrow`) or less, the health workflow fails to make the approaching
deadline visible through existing failure notifications. This is a conservative
calendar threshold, not an exact lifetime or evidence of revocation.
The publisher is independent. A failing watchdog does not stop or retry sends.

Turso may supply an unverified expiration hint in a bounded JWT payload
(16 KiB token limit). The earlier date wins. When dates differ, check the
provider record and update stale metadata. Missing exp (`no_exp_claim`) or
unreadable tokens (`unknown`) do not guarantee indefinite validity.
Telegram expiry uses supplied dates only. The logs show fixed labels, a
disagreement flag and days remaining where known, never credential values.
Preflight and journal reads run independently of reminders and expiry. A
successful read cannot prove write permission.

## Authorized rotation runbook

1. Record the last confirmed publication and check for unresolved attempts.
   Pause the publishing workflow and wait for active sends to finish. Keep the
   read-only monitor available. Do not retry an uncertain publication.
2. Use the provider's authorized credential management interface. Replace
   one credential at a time in Actions Secrets, TELEGRAM_BOT_TOKEN or
   TURSO_AUTH_TOKEN. Confirm the intended bot or database and permissions.
   Never store credential values in chat, issues, command history or logs.
3. Update or clear the provider's expiry date and set a separate review date.
   Run **Read-only aggregator health** on main. Inspect Telegram access and
   the Turso journal independently. A paused collector can raise a separate
   schedule warning or error.
4. If validation fails, keep sends paused. Restore a previous credential only
   if still valid and uncompromised, otherwise obtain a fresh one. Recheck.
   Retire superseded credentials still active at the provider after validation.
   Resume normal scheduling only after successful checks and journal review.
   Confirm the next normal publication rather than sending a test to production.

The test suite simulates a rotation and a failed replacement with synthetic
values. No live rotation was performed. No credential is automatically renewed.

Offline test: python -m unittest discover -s tests -p test_ops_health.py -v
