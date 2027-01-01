# Reconcile a paced push offline

Use this supplement to [cycle reconciliation](cycle-reconciliation.md) for
[Sprints 6–10](roadmap-sprints-6-10.md). The older report measures the first
cycle only. Never add its sent count to this report.

Run `python -m tools.paced_report --input PRIVATE_FILE` from the project root.
Keep inputs and results outside Git. Supply a JSON array, one object per
GitHub run, with a positive integer `run_id`, a `status` (success, failed,
cancelled, in_progress or unknown), and an `events` array. Use the complete
count-only JSON objects from one original push attempt, without timestamps,
log prefixes, credentials or other log text. Never combine attempts.

- Include production_cycle_summary once. Omit the redundant Published jobs line.
- Include all paced_editorial_cycle and editorial_pending_snapshot steps,
  plus the editorial_journal_snapshot. Identical repeated rows collapse.
  Conflicting counts require investigation.
- observed_sent counts the first summary and each distinct paced step.
  reconciled_sent requires successful completion and consistent evidence.
  Null means unknown. The tool cannot authenticate a log or detect every
  omitted suffix. Use unknown status for any incomplete export.
- Batch receipts can cover earlier sends. A run can also deliver older work.
  Neither receipt counts nor pending snapshots increment sent. A pending
  snapshot covers only the intake subset at that step. Verify actual queue
  state independently. Never retry based on a report.

## Acceptance and rollback

1. Trace dated originals and the tested merge to matched distinct receipts.
   Inspect private journal identities before claiming individual delivery.
2. Run tools.review_streak with two consecutive complete private reviews.
   Missing review evidence is not a zero. Retain all eleven sources.
3. Keep seven completed UTC days in tools.stability_report. Reconcile attempts
   by their original UTC dates using the journal, including midnight crossings.
   Do not substitute aggregate push counts for daily attempts or duplicates.
4. Run the [isolated recovery drill](backup-recovery.md) on an authorized
   private export before considering migration. Synthetic success is insufficient.
5. **No-go for live queue migration.** The SQLite rehearsal serializes local
   claims and records simulated receipts. It cannot establish remote transaction
   behavior or Telegram acknowledgement. Keep the existing publisher as the
   sole consumer. To retire the rehearsal, stop its local workers and discard
   only the disposable synthetic database. If a future cutover fails, stop
   both consumers, preserve journals, reconcile outstanding claims and receipts,
   and verify rollback compatibility before re-enabling one approved consumer.
   Never restore an older journal over newer confirmations or replay uncertainty.
