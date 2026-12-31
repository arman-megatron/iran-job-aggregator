# Iranian Job Aggregator

A Python pipeline for collecting, validating, deduplicating, storing and publishing job advertisements.

## Setup

The project was developed with Python 3.13. Use Python 3.13 and install dependencies with
`python -m pip install -r requirements.txt`.

Run from the repository root:

```powershell
python main.py
python main.py --csv data/direct_jobs.csv
python -m unittest discover -s tests -v
```

The default demo uses synthetic job records. CSV inputs use the columns
`source_id,title,company,city,expires_at,application_url`.

## Telegram intake

Use a dedicated bot and two separate private channels. Add the bot to the
intake channel with permission to receive its posts, and to the output
channel with permission to post. The publisher currently restricts output
to the private channel named `Iran Job Aggregator - Test`.

Set your bot token and channel IDs locally in PowerShell. Never commit your token.

```powershell
$env:TELEGRAM_BOT_TOKEN = [System.Net.NetworkCredential]::new('', (Read-Host "Telegram bot token" -AsSecureString)).Password
$env:TELEGRAM_SOURCE_CHAT_ID = "-100YOUR_INTAKE_ID"
$env:TELEGRAM_CHAT_ID = "-100YOUR_OUTPUT_ID"
```

Post a fresh message in the intake channel using this example format:

```text
Title: Junior Data Analyst
Company: Example Company
City: Tehran
Deadline: 2027-12-31
Apply: https://example.com/careers/3
```

Use a future deadline. Discover channel IDs with `python -m tools.discover_channel`.
Collect and preview, then optionally publish to the test channel:

```powershell
python main.py --telegram
python main.py --telegram --publish
```

Collection writes to SQLite even in preview mode. Updates are acknowledged
only after successful ingestion. Repeated Telegram message IDs and exact
matches of title, company, city, deadline and application URL are deduplicated,
including previously published jobs. Existing database records are not deleted.
Cross-source matching requires normalized title, employer, city and deadline
plus a shared specific application or origin URL. Tracking parameters starting
with `utm_` are ignored for matching; meaningful queries and fragments are
preserved. Missing fields, generic landing URLs and title-only matches are
not sufficient. The first stored record and its attribution are retained;
a later matching source is counted as a duplicate, not a separate pending
job. Older databases migrate without deleting rows, and legacy cross-source
duplicates of already-published rows are suppressed. This may leave a
duplicate pending behind its first source until that source is processed.
Fuzzy matching and provenance merging are not implemented; two distinct URLs
for the same vacancy can still be stored separately. Use a single running
consumer and the same database for
this bot. Each run processes at most 100 updates. Telegram retains
unconsumed updates for up to 24 hours.
Only the configured intake and approved partner channels are processed;
structured text posts are required.
Other updates are ignored and malformed intake posts are reported and skipped.

## Partner Telegram channels

See [source acquisition](docs/sources.md) for the candidate sources and
permission status. Once a public partner grants permission and adds the bot,
discover its numeric chat ID, then set the optional allowlist locally:

```powershell
$env:TELEGRAM_PARTNER_CHAT_IDS = "-100PARTNER_ID"
```

Use a comma-separated list for several authorized channels. Keep the existing
`TELEGRAM_SOURCE_CHAT_ID` for direct submissions. The output channel cannot
be a source. Removing a partner ID prevents its queued jobs from being
selected by the main pipeline or scheduler. The collector skips forwarded,
protected or private partner posts and preserves the public original-post
link for attribution. Existing databases migrate automatically.

Both the English template above and these Persian field names are supported:
`عنوان شغلی`, `شرکت`, `شهر`, `مهلت`, `لینک درخواست`.
Use a Gregorian ISO date (YYYY-MM-DD, Persian or ASCII digits) and an HTTP(S)
application link. Unstructured posts and missing deadlines are not inferred.
Only enable approved partners; no external source has been connected yet.

## Automated scheduling

Use the same bot environment variables as above and run from the project root.
The scheduler uses Python's standard library and runs one cycle at a time,
starting immediately and waiting 300 seconds after each cycle by default.

```powershell
python scheduler.py --interval 15 --cycles 2 --publish
python scheduler.py --publish
```

The first command is a short test; the second runs continuously. Omit
`--publish` to collect and store jobs without sending messages. Use
`--db` to select the database (default: `jobs.db`), and Ctrl+C to stop.
Do not run another scheduler, collector or discovery script concurrently
with this bot. Keep the computer awake and the terminal running.

Timestamped logs appear in the terminal and `logs/scheduler.log`
(rotated at 1 MB, retaining three backups). Intake failures are retried
on the next scheduled cycle; publication failures stop the scheduler for
manual review because a send may have succeeded without a recorded response.
Check the test channel and database before restarting after a failed send or
an interruption during publication. Exactly-once delivery is not guaranteed.
A finite run exits nonzero if any intake cycle fails.

## Browser-based job inspection (optional)

Playwright renders JavaScript and extracts structured `JobPosting` JSON-LD
metadata from a single job-detail page. It does not publish or write to SQLite.
Install only if you need browser inspection:

```powershell
python -m pip install -r requirements-web.txt
python -m playwright install chromium
python -m collectors.web_page --demo
```

The synthetic demo inserts its structured metadata with JavaScript after
page load. It should show one job: Junior Data Analyst at Example Company.
For an authorized job-detail page, use:

```powershell
python -m collectors.web_page --url "https://example.com/job/1"
```

Replace the example URL with a permitted, actual job-detail URL. Add
`--headed` to see the browser. The tool does not bypass login, access
restrictions or anti-bot controls, and does not crawl listing pages.
A missing deadline stays null; a page without JobPosting metadata needs
a source-specific parser. This is a preview-only prototype, not a connected
external job source. Review [source permissions](docs/sources.md).

## Authorized web ingestion

The web bridge imports job metadata into SQLite and previews it by default.
Run the offline synthetic acceptance test using a fresh local database:

```powershell
python main.py --web-json examples/web_jobs.json --authorized-web --db web_test.db
```

The example inserts one active listing, skips a URL duplicate and skips one
expired listing. On a second run no new records are inserted, but the
unpublished listing remains pending. With the existing private test channel
configured, append `--publish` to send it; a subsequent run sends zero jobs.

For a real job-detail URL **only when collection and republication are
authorized** and the source permits this metadata format:

```powershell
python main.py --web-url "https://example.com/careers/1" --authorized-web
```

Replace the placeholder with a permitted URL. This mode uses Playwright.
Alternatively, supply an authorized JSON export with the same fields as
`examples/web_jobs.json`; this mode needs no browser. The confirmation flag
does not itself establish permission. Jobvision and IranTalent are excluded.
Jobinja and LinkedIn remain candidate sources, not enabled scrapers.

The importer normalizes Gregorian ISO timestamps to their stated calendar
date, requires title, company, deadline and listing URL, and keeps missing
cities unknown. The source is the listing domain, with an original listing
link rather than an invented direct application URL. Tracking parameters
starting with `utm_` and URL fragments are removed for stable listing IDs.
The same canonical URL is not reinserted. Changed records at existing URLs
are not updated, and different URLs for the same vacancy may remain distinct even with cross-source matching.
Only unchanged, unexpired pending jobs in the current input are eligible for
publication. The local scheduler handles Telegram; cloud cycles can also discover jobs
from explicitly authorized career directories.

## Authorized career-directory discovery

Use the reusable directory adapter for an employer or partner that explicitly
permits automated collection and reuse. Copy `examples/career_source.json`
to `data/career_source.json`; the example is deliberately disabled. Set the
authorized HTTPS career listing URL, exact detail path prefix, permission
reference, and agreed limits. Keep actual permission records in private
storage, not Git. Mark authorized only after permission is verified.

```powershell
python main.py --web-directory data/career_source.json --authorized-web
```

Discovery reads the listing page and up to 20 detail pages sequentially,
honors robots.txt and configured delays (minimum three seconds), restricts
links to the same origin and configured path, and aborts on access failure.
It neither follows redirects nor logs in. Missing or ambiguous JobPosting
metadata is skipped; a deadline is required. The existing SQLite storage
and publication rules apply. Preview is the default; optional `--publish`
still targets only the private test channel. The collector supports
server-rendered HTML only; JavaScript-only pages and pagination require
additional approved adapters. No real employer is enabled by default.

## Cloud Telegram connectivity check

The Telegram cloud smoke-test workflow uses repository Actions secrets
`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, and `TELEGRAM_SOURCE_CHAT_ID`.
It runs only on main when the workflow file changes, or by manual dispatch.
The first kind of run sends one clearly labeled synthetic listing to the
private test channel after checking bot authentication, distinct private
channels, membership, posting rights and polling configuration. Manual runs
default to read-only checks; opt in to a synthetic message if needed.
No intake updates are consumed, no credentials are printed, and no database
or job data is uploaded. Replaying within the temporary test database must
send zero additional messages. Rerunning the workflow with publication
enabled creates a fresh test database and can send another test message.
This is a connectivity check, not a production scheduler or durable deployment.

## Persistent cloud database (Turso)

Local SQLite remains the default. Cloud mode is explicitly selected with
`--db turso` and uses the optional official libSQL Python driver:

```powershell
python -m pip install -r requirements-cloud.txt
python main.py --csv data/direct_jobs.csv --db turso
```

Set `TURSO_DATABASE_URL` and `TURSO_AUTH_TOKEN` securely in the environment
or GitHub Actions secrets. Missing or invalid credentials fail closed;
the application never falls back to a temporary database. Driver errors
are sanitized before logging. Existing local databases remain unchanged.
Do not start a second Telegram consumer or publish concurrently.

The main-only Cloud storage smoke test uses two independent runners to
initialize the remote schema, insert a synthetic job, simulate its
publication state, verify persistence and same-/cross-source replay, then
remove only its own synthetic record. No Telegram posts or local database
files are uploaded. An interrupted test can leave a clearly labeled
synthetic record. Existing local publication history is not migrated. The initial cloud
rollout uses the private test channel and a fresh database.

## Scheduled cloud aggregator (private staging)

GitHub Actions runs a bounded cycle twice an hour on main, using Turso for
persistent deduplication and publication state. Manual dispatch defaults to
preview; previews store jobs and consume handled intake updates but do not
send posts. Scheduled runs publish only to the verified private test channel.
Do not run local polling or publishing against the same bot concurrently.

The optional repository secrets `TELEGRAM_PARTNER_CHAT_IDS` (comma-separated
authorized numeric IDs) and `AUTHORIZED_WEB_SOURCES_JSON` (array of up to
three authorized career-directory configurations) enable approved sources.
Keep them unset until permissions are confirmed. Each cycle processes at
most 30 web jobs and sends at most 20 posts. Public logs report counts only.

Before sending, the publisher durably records an attempt; it commits the
Telegram message ID and published status together after success. An uncertain
send blocks subsequent publication until independently reviewed. Do not retry
blindly after a network or database failure. Inspect and resolve from a
trusted environment with database credentials:

```powershell
python -m tools.recover_publication --help
```

Check the actual destination before confirming a send or releasing an attempt.
GitHub Actions schedules are best-effort, not a guaranteed real-time service.

## Public launch (disabled by default)

Create a separate private production intake channel and a public destination;
add the existing bot to both, with posting rights on the destination. Do not
reuse the private synthetic test channels. Set these GitHub Actions secrets:
`TELEGRAM_PRODUCTION_SOURCE_CHAT_ID`, `TELEGRAM_PRODUCTION_CHAT_ID`.
Set repository variable `TELEGRAM_PRODUCTION_USERNAME` to the public handle
(without @). Set `PRODUCTION_ENABLED` to `true` only when ready to launch.
Unset/false selects staging. Invalid production configuration stops the cycle.

Direct production intake posts use the existing five-field format plus a
separate line `Publish: yes`, confirming permission to publish that listing.
Do not post until the production mode is active: polling shares a bot queue,
and unconfigured channel updates can be acknowledged and discarded.
Partner posts require verified permissions and the same structured format;
only approved web configurations are eligible. Synthetic records and
example links are excluded. Public messages use Persian labels and link to
the original listing or application. Preview mode never sends.

Existing published jobs are not automatically replayed to the public channel.
The journal and deduplication state remain shared across staging and production.
Keep the staging configuration intact for rollback; do not run both consumers
at the same time. Review unresolved attempts against the actual destination
before switching or retrying. No real external source is automatically enabled.

## Status

Demo and CSV ingestion, SQLite storage, and test-channel publishing work.
Telegram intake and exact-content duplicate detection have passed automated
and live private-channel tests. Local scheduling has passed a live private-channel test. Authorized web
ingestion supports single job-detail URLs, local JSON snapshots and bounded
career-directory discovery.
Third-party sources require source-specific integration and review of
their reuse terms. Cloud scheduling defaults to the private test channel; public launch support
is opt-in and additional authorized sources are pending.

## Stack

Python, Requests, SQLite, Telegram Bot API, unittest.

### Curated vacancy links (production)

The primary source roster is Jobinja, LinkedIn and the nine selected public
Telegram channels. Share individual, currently relevant original vacancy links
in the private production intake, after checking the source and sharing
conditions. No source-admin outreach is necessary for ordinary permitted links.
Example format (replace with actual verified links):

```text
Publish: yes
Link: https://t.me/ce_job/123
```

Submit a reviewed vacancy in a single private production intake message.
Example structure only (replace every illustrative value before use):

```text
Publish: yes
Link: https://t.me/ce_job/123
Title: تحلیلگر داده
Company: شرکت نمونه
Location: تهران
Work: تمام‌وقت · حضوری
Experience: دو سال
Skills: SQL | Excel
Duties: استخراج داده | تهیه گزارش فروش
Tags: تحلیل_داده | تهران
```

Include title, company, location or work mode, and skills, duties or experience.
Optional fields: Salary, Benefits, Deadline (display text), Contact, Subject,
Phone (international format), Tags. Use only verified public hiring contacts.
Check vacancy freshness before approval. The internal queue expires after the
next calendar day. A bare link needs matching reviewed details before it can
publish. A complete message can fill an unpublished bare link with the same
canonical URL. Replays do not overwrite approved details or republish.
The publisher uses Telegram HTML, hides previews and embeds application links.
The legacy launch summaries in publishers/vacancies.json support in-place
edits of the original three posts. Future entries need no code changes.

### Reviewed daily batch

Replace editorial/batch.json with up to 10 verified listings. Use the UTC
verification date (verified), direct original URL (link) and lowercase intake
fields as single-line strings. Separate bullets and tags with pipes. Optional
valid_until is an ISO date. Use only public recruitment information suitable
for permanent public Git history. Merging this file into main triggers the
production cycle. Entries are queued only on the verification day (UTC).
A repeated source ID is skipped. Check past batches for cross-platform reposts.
Use [refresh-cards] in a workflow push commit only to revise legacy cards.

## Editorial operations — paced release and review

The production publisher now sends **at most one** confirmed vacancy per cloud
cycle. A transactional journal check enforces a minimum 15-minute gap between
confirmed sends to the same destination, including pushes and manual dispatches.
The existing scheduled cycle remains every 30 minutes (best effort), so normal
queued release is roughly one post per 30 minutes, not a guaranteed schedule.
No sleep, additional cloud service, paid AI API, or extra publishing run is added.
The read-only watchdog is scheduled hourly. It checks pending inputs and
publication history separately from scheduler delays. See the
[operations guide](docs/ops-health.md) for idle warnings, failure thresholds
and the count-only production cycle summary.
Test-channel behavior is unchanged. Uncertain sends still halt publication and
require independent review. Pending editorial jobs expire at the end of their
UTC review date; stale jobs are not sent just to meet a posting target. A freshly
reverified exact same unsent record may be renewed without altering an uncertain
or already published attempt. Never automatically replay an ambiguous send.

Exact curated listing identity is checked across intake IDs, and exact canonical
curated URLs are checked against other sources even if translated metadata or
expiry differs. Existing cross-source fingerprints remain unchanged. No database
schema migration or deletion is required. Distinct links with similar content
are review candidates, not proven duplicates.

New structured curated vacancy cards display an experimental transparency score
(out of 100), describing only completeness of announced information, not employer
quality, vacancy desirability, or applicant fit. Existing posts are not edited.
See [editorial review](docs/editorial-quality.md), [source coverage](docs/editorial-source-playbook.md)
and [health and credential operations](docs/ops-health.md). The editorial
automation retains its restricted source list and independently verifies original
posts and application routes. Offline reports cannot prove public access or
employer sharing authorization. There is no guaranteed volume of fresh vacancies.

## Database backup and recovery

Use the [private backup and isolated restore runbook](docs/backup-recovery.md)
to protect both jobs and the publication journal. The offline tool and tests
never publish or connect to Turso. A fresh private production export and
isolated restore reconciliation are required before production schema changes.

## Job taxonomy (offline draft)

The [job taxonomy and reviewer calibration protocol](docs/job-taxonomy.md)
defines job families, role subtypes and independent metadata dimensions. The
offline comparison tool measures reviewer agreement and unknown counts; it
is not an automatic classifier. No production schema or card changes until
calibration and the backup/restore operational gate are complete.

## Parallel milestone development

The [integration workflow](docs/development-workflow.md) groups independent
design, backend, infrastructure and data work into reviewed checkpoints.

Offline tools prepared for the next milestone:

- [Mobile card preview](docs/card-preview.md) using the existing renderer.
- [Release policy planner](docs/release-policy.md) for explicit Tehran windows
  and daily caps, not connected to production yet.
- [Daily publication report](docs/publication-report.md) from a private snapshot.
- [Weekly source supply report](docs/source-weekly-review.md) from manually
  recorded bounded reviews.

These tools do not change production schedule, source authorization, editorial
data, database schema, delivery behavior or recipient. Operational recovery
evidence and product policy decisions are still required before activation of
new publishing restrictions or durable queue changes.

### Queue, channel content and evidence checkpoint

- [Advisory queue planner](docs/queue-plan.md) selects at most one eligible
  exact-identity candidate from reviewed offline evidence. No live queue wiring.
- [Publication incident runbook](docs/publication-incident-runbook.md) explains
  emergency stop and reconciliation; the Telegram client emits bounded redacted
  failure diagnostics without automatic retry.
- [Channel content kit](docs/channel-content-kit.md) and its standalone RTL
  preview are drafts, not changes to the live channel or publication schedule.
- [Deterministic evidence extraction](docs/offline-evidence-extraction.md) checks
  explicitly labelled Persian/English fields against exact local text. It
  requires manual review, not automatic publication approval.

Persistent queue/DLQ, production backup and restore, visual mobile acceptance,
independent taxonomy calibration and live operational drills remain pending.

### Two-checkpoint offline operations and analytics

Checkpoint one:
- [Recovery reconciliation](docs/recovery-reconciliation.md) verifies a sealed
  independent local export, backup and isolated restore, including full row
  equality. A private receipt never proves real cloud freshness or approval.
- [Incident triage](docs/reconciliation-triage.md) classifies unresolved journal
  evidence offline without authorizing retry, recovery or release.
- [Product KPI evidence](docs/product-kpis.md) exports count-only JSON/CSV
  with explicit denominators and separate UTC review and Tehran publication
  scopes. Unknown data is not zero.

Checkpoint two:
- [Field completeness](docs/field-completeness.md) reports optional-field
  disclosure from structurally valid provided editorial observations, with
  unknown, omitted and invalid inputs distinguished.
- [Architecture and data boundaries](docs/architecture-and-data.md) documents
  the existing flow, ERD and data dictionary without a schema migration.
- [Development workflow](docs/development-workflow.md) specifies two consecutive
  staging checkpoints, independent review and one combined PR test gate.

No live operational changes, production export, migration, new source or
real report data was added by this checkpoint. The authorized operator must
verify fresh private production evidence before persistent queue changes.

Open the [local RTL KPI dashboard](docs/product-kpi-dashboard.md) to review
count-only JSON privately. This is not a deployed administrative interface.

### Source, data quality and publication handoff
- [Source handoff](docs/source-handoff.md) reconciles bounded source review,
  proposed batch and current local ready queue without claiming live sends.
- [Explicit dimensions](docs/explicit-dimensions.md) extracts known structured
  signals for seniority, skills, workload, engagement and presence from
  existing editorial fields; unclear data remains unknown, not rejected.
- [Cycle inventory diagnostics](docs/cycle-inventory-diagnostics.md) distinguish
  stale reviews, explicit deadlines, policy and length exclusions in
  count-only successful-cycle logs. They do not change eligibility, schedule,
  destination, one-send policy, pacing or uncertain-send protections.

An editorial batch is changed only in a separate reviewed editorial PR.
No new source, schema change, production retry or manual dispatch is needed.

### Editorial discovery and cycle diagnostics

- [LinkedIn discovery handoff](docs/linkedin-discovery-handoff.md): bounded offline planning of public employer-post links; never evidence of access or eligibility.
- [Review diagnostics](docs/review-diagnostics.md): distinguish hard rejection, pending manual evidence and optional transparency gaps using the editorial review policy.
- [Cycle reconciliation](docs/cycle-reconciliation.md): count-only comparison of observed scheduled and push cycles; no live queue inference or retry authorization.

### Sprints 3–5: offline MVP stability checkpoint

See [MVP stability checkpoints](docs/mvp-stability-checkpoint.md) for three
local workflows: a seven-completed-UTC-day target report (A01/A02/E14/E02),
an exact-row recovery drill (F05/F06), and a snapshot-backed queue rehearsal
(E01/E04/E15). Missing evidence remains unknown, actual production recovery
and policy approval remain pending, and this checkpoint cannot authorize
release or retry. Existing editorial and production settings are unchanged.

### Next five sprints

The [Sprints 6–10 roadmap](docs/roadmap-sprints-6-10.md) starts with a dated
vacancy reaching a confirmed send. It covers source access, seven days of
delivery evidence, isolated recovery and a persistent queue prototype.
Use the [health guide](docs/ops-health.md) to investigate a quiet channel.
