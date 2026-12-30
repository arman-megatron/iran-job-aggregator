# Offline publication incident triage — E07 / E08 / E10

The existing durable journal prevents later sends while **any** `sending`
claim remains. This tool is a count-only aid to the authorized operator's
independent review, not a dead-letter queue, retry mechanism, recovery
command, or approval gate. It complements the
[daily report](publication-report.md): the report counts journal states by
day; triage checks whether private, operator-supplied observations match
the exact snapshot's unresolved claim identifiers and reports inconsistencies.

## Private workflow

1. Follow the [incident and stop runbook](publication-incident-runbook.md)
   when a send is uncertain. Check the actual channel and journal independently.
   Never assume absence because a request failed, elapsed time is long,
   a retry-after hint expired, or the schedule has gaps.
2. Use a freshly obtained private standalone SQLite snapshot or verified
   [F05 bundle](backup-recovery.md). Never point triage at a concurrent/live
   database. It checks SQLite integrity, journal invariants, absence of
   sidecars, and unchanged file digest during the snapshot read. An older
   snapshot is not a source of truth for the current channel.
3. Run in the repository root without any Telegram or Turso credentials:

```powershell
python -m tools.reconciliation_triage --bundle $bundle
python -m tools.reconciliation_triage --source $restored
```

4. Optionally add manually collected observations in a local private JSON
   file. Use the SHA-256 of the specific snapshot file (or the SHA-256 in
   its verified backup manifest). For example in PowerShell,
   `(Get-FileHash $restored -Algorithm SHA256).Hash.ToLowerInvariant()`.
   Do not copy the JSON or private digest into a GitHub issue or commit.
   The following is a **synthetic format example**, not real evidence.
   Replace the placeholder hash with the exact current snapshot SHA-256,
   and use actual identifiers only in authorized private storage.

```json
{
  "snapshot_sha256": "REPLACE_WITH_EXACT_PRIVATE_SNAPSHOT_SHA256",
  "observations": [
    {
      "job_id": 25,
      "destination_id": "-10012345",
      "observed_at": "2026-12-30T09:30:00Z",
      "outcome": "reported_found",
      "message_id": 123
    },
    {
      "job_id": 26,
      "destination_id": "-10012345",
      "observed_at": "2026-12-30T09:35:00Z",
      "outcome": "inconclusive",
      "message_id": null
    }
  ]
}
```

```powershell
python -m tools.reconciliation_triage --bundle $bundle --evidence $evidence
```

An evidence item must identify an exact currently unresolved job and
destination in the private snapshot, with an explicit ISO-8601 offset on
the observation timestamp. An observation before the claim's start or
after the current UTC time is rejected; this is only an internal
chronology check. The only supported outcomes are `reported_found`,
`reported_absent`, and `inconclusive`. A reported found item requires a
positive integer message ID; other outcomes require a null message ID.
Duplicate confirmed messages in the same destination, duplicate observation IDs,
unknown fields, wrong snapshot hashes, unknown
claims, malformed evidence and inconsistent journals fail closed. JSON
input is limited to 64 KiB and 1,000 observations. The same message ID
can identify distinct messages in distinct destinations.

## Interpreting the counts

| Count | Meaning |
| --- | --- |
| no_observation | Unresolved claim has no submitted observation |
| inconclusive | Operator reported no definite outcome |
| reported_absent | Operator reported absence; NOT proof of no delivery |
| reported_found | Operator reported a positive ID; NOT independently verified by the tool |
| conflicting_message_evidence | Same destination/message already confirmed in the journal, or reported for multiple unresolved claims |
| unusable_claim_time | Invalid or future claim timestamp; hold for investigation |

Buckets partition all unresolved claims across all destinations. Every
unresolved claim remains blocking, even when evidence looks consistent.
The existing publisher treats ambiguity globally. Every output explicitly
sets `live_state_verified`, `recovery_authorized`, `retry_authorized` and
`release_authorized` to false, even if the snapshot has zero unresolved
claims. A zero count proves neither the live state nor recovery readiness.
Collisions are a warning; the tool never decides which specific claim
actually delivered. It does not expose any IDs, message content, evidence,
snapshot paths or hashes. Exit code 0 means the offline report was
constructed, not that any delivery outcome was settled.

No calls to Telegram or Turso; no journal mutation, claim/release, resend
or external request. The tool has no scheduling hook and does not change
publisher behavior. Existing recovery remains a separate explicit
authorized operator action with the publisher stopped and outcome
independently verified. Persistent DLQ, production recovery rehearsal,
and decisions about retry policy remain pending. A real fresh export and
isolated restore check are required before production schema changes.
Keep private inputs and outputs out of GitHub. All tests are synthetic.
