# Production watchdog

Merge the four additive files after offline tests. No changes to the publishing
workflow or editorial batch are required. On main with PRODUCTION_ENABLED=true,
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
- Optional repository variables TURSO_TOKEN_EXPIRES_ON and TELEGRAM_TOKEN_EXPIRES_ON
  take known UTC dates (YYYY-MM-DD) only. Leave unknown dates blank. Unknown
  expiry and dates within 7 days warn. Invalid or due dates fail. The Turso check locally reads only the expiration hint from a
  bounded JWT payload (16 KiB token limit). It does not authenticate the claim.
  Only fixed status labels and a disagreement flag are logged. The earlier UTC
  date wins when both are available. An absent exp claim is no_exp_claim and
  never guarantees indefinite validity. An unreadable token yields unknown.
  Either can use a configured date, with claim_status retained separately.
  Telegram uses configured metadata only. The independent Telegram getMe and
  destination checks and Turso journal read still run. Expiry hints cannot
  detect revocation, replace those checks or authorize publication. No secret
  is automatically rotated.
  A rotation drill remains outstanding. For an authorized rotation, pause sends,
  replace the relevant Actions secret via its secure UI, update or clear the date,
  run this health workflow, and verify identity and DB access before resuming.
  A successful read does not prove write permissions.
- Monitor and collector share GitHub scheduling. A platform-wide outage may
  suppress both. This is not an independent availability guarantee.

Offline test: python -m unittest discover -s tests -p test_ops_health.py -v
