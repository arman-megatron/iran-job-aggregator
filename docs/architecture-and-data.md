# Architecture and data boundaries (L03–L05)

This is the current implemented architecture as of PR34, plus the explicit
offline boundaries for later checkpoints. It is not a network, service-level,
or security certification. The production database schema is unchanged.

## Data flow

```mermaid
flowchart LR
  A[Authorized public listing review] --> B[Private evidence + manual review]
  B --> C[Editorial batch PR + CI]
  C --> D[Scheduled or batch-triggered cloud cycle]
  S[Configured authorized intake] --> D
  D --> E[(SQLite locally / libSQL cloud)]
  E --> F[Eligibility and atomic journal claim]
  F --> G[Telegram Bot API]
  G --> H[Confirmed journal completion]
  H --> E
  I[Read-only health check] --> E
  I --> J[Bot preflight / schedule metadata]
  E -. private export only .-> K[Offline backup, restore and reports]
  B -. private reviewed coverage .-> K
  K -. count-only .-> L[Offline analytics and presentation]
```

The current production editorial path is restricted to the approved sources
and review limits. Existing generic collector capabilities are not permission
to add another source. A manually reviewed batch is not a promise of available
jobs in each scheduled cycle.

## Persisted model (as implemented)

```mermaid
erDiagram
  JOBS ||--o| PUBLICATION_ATTEMPTS : "job_id"
  JOBS {
    integer id PK
    text source
    text source_id
    text title
    text company
    text city
    text expires_at
    text application_url
    text origin_url
    integer is_published
    text card_json
    text application_fingerprint
    text origin_fingerprint
  }
  PUBLICATION_ATTEMPTS {
    integer job_id PK,FK
    text destination_id
    text status
    text started_at
    integer message_id
    text completed_at
  }
```

`UNIQUE(source, source_id)` prevents exact repeats; additional canonical
curated-link identity / URL checks and conservative cross-source fingerprints
are enforced on ingestion, with another cross-match check at claim. A
fingerprint is not proof that two different listings are the same job.

| Field or group | Meaning | Important caveat |
| --- | --- | --- |
| `jobs.id` | Internal local row identity | Do not expose it in public reports. |
| `source, source_id` | Source namespace and source-native identity | May include private chat/input IDs. |
| `title, company, city` | Announced normalized display fields | City can be absent; no invented conditions. |
| `expires_at` | ISO date, inclusive eligibility boundary | Editorial replay also requires fresh verified UTC date. |
| `application_url, origin_url` | Application route and source evidence link | Links are private in snapshots, provenance is not inferred. |
| `is_published` | 0/1 publication marker | Legacy published rows can lack journal evidence. |
| `card_json` | Optional versioned curated card content | Can contain contact details; keep snapshots private. |
| `*_fingerprint` | Conservative dedup keys, nullable | Indexes support checks, not fuzzy entity resolution. |
| `publication_attempts.job_id` | One journal attempt per job | FK to jobs; not a full append-only attempt history. |
| `destination_id` | Exact destination namespace | Private. |
| `status` | sending (uncertain) or sent (confirmed) | No automatic retry of sending. |
| `started_at, completed_at` | SQLite UTC timestamp text | Completion absent before acknowledgement. |
| `message_id` | Confirmed Telegram message identifier | Private; only valid positive ID confirms response. |

There is no production persistent moderation table, separate dead-letter
queue, analytics warehouse, public API, administrator identity/RBAC (role-based
access control), or editable dashboard at this checkpoint. The local queue
planner, release policy and exact evidence extractor do not write to the
production journal.

## Failure and consistency boundaries

The transaction commits a sending marker *before* external publication. The
request and the SQLite/libSQL transaction cannot be one atomic operation. If
an acknowledgement is lost or completion fails, a sending row remains and
automatic publication stops. Independent destination reconciliation is needed;
a stale timestamp, API 429 hint or offline report cannot authorize replay.
A successful CI suite demonstrates synthetic behavior, not current live
delivery cadence.

One message maximum per public cycle plus a transaction-protected minimum
15-minute gap is already implemented. The 30-minute schedule is best effort;
eligible inventory, actual scheduler executions and confirmed sends are
separate metrics. Health monitoring is read-only and hourly; it is not a
second independent cloud provider.

## Trust boundaries and future work

- Credentials remain in the configured secret store, never in snapshots,
  public logs, diagrams or examples.
- Review artifacts and actual exports stay in private operator storage. Only
  counts, synthetic examples and public documentation enter Git.
- Before a production migration, require a fresh authorized export, isolated
  restore, full reconciliation, explicit operator decision, and rollback plan.
- Build count-only dashboards locally first. No exposed endpoint, guest
  access to private data, operator write action or remote asset is needed.
- Product decisions such as daily cap, publication windows, brand activation,
  and new source authorization remain separate from staging the code.
