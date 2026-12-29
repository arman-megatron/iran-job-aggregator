# Production watchdog

On main with PRODUCTION_ENABLED=true,
run Actions → Read-only aggregator health → Run workflow, or wait for the next
scheduled check (minute 23 every six hours UTC). Each run uses existing Actions
minutes and Turso read quota. No extra hosted service is required. Set alerts
for failed Actions runs in your GitHub notification preferences if desired.
Warnings appear in Actions annotations, without a separate notification service.

The watchdog performs the production Telegram preflight, one aggregate SELECT
on publication_attempts and a read of the latest 20 scheduled runs on main.
No intake polling, sending, schema migration, recovery or token refresh occurs.
Secrets are only mapped into the probe step. Never paste secrets into issues or
logs. Use the existing GitHub Actions secrets and protected main branch.

- health_utc is the current watchdog check. last_scheduled_start_utc and
  last_successful_scheduled_start_utc refer to creation times of collector runs,
  not watchdog executions. Push and manual runs are excluded. A missing success
  timestamp means none was found within the bounded history or lookup failed.
  A completed run does not imply publication. Delays over 12h or a failed latest
  completed collector run produce a failed check. Inspect the collector logs.
- last_publication_utc is the last confirmed sent journal entry for the configured
  production destination, including pushes. No history or a 24h gap triggers a
  warning. Inspect candidate counts and rejection reasons before assuming outage.
  A sending claim older than 20 minutes anywhere requires manual review. Never
  replay or release it based on this check alone.
- Monitor and collector share GitHub scheduling. A platform-wide outage may
  suppress both. This is not an independent availability guarantee.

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
