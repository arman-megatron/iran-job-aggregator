# Editorial contract and review (v1)

The current JSON list remains the storage input. The versioned in-memory
`EditorialRecord` exposes canonical source identity, direct URL, reviewed UTC
date, optional expiry and structured card. No database migration or backfill is
needed. The parser rejects duplicate JSON keys, unknown fields, malformed review
dates, placeholder identity and editorial LinkedIn Jobs links. The editorial
LinkedIn policy allows public employer posts only; generic authorized intake is
unchanged. Existing date bounds still apply: the stored editorial expiry is the
verification day, and the optional expiry must not precede it.

## Offline review

Run from the root. Legacy launch cards are checked automatically; export
additional authorized history files or use locally available Git history:

```powershell
python -m tools.editorial_review
python -m tools.editorial_review --batch editorial/batch.json --history history/batch.json
python -m tools.editorial_review --batch editorial/batch.json --history-ref main --history-limit 30
```

Use a local ref **before** the proposed batch, otherwise the currently committed
batch will correctly appear as an exact prior listing. Git history is bounded
to 30 versions by default (maximum 100), never fetched remotely. A shallow clone,
truncated comparison or missing authorized exports cannot establish absence from
all past runs. The report always states that complete history is unproven.
Repeat `--history` for several exports. Invalid history fails rather than being
silently ignored.

### Local manual review queue

Create the review template and fill it only after checking the original. Use a
local ignored directory such as `data/`; do not commit evidence or the queue.

```powershell
New-Item -ItemType Directory -Force data
python -m tools.editorial_review --batch data/candidates.json --history-ref main --prepare-evidence --output data/review-evidence.json
# Inspect original pages and prior batches, then edit data/review-evidence.json.
python -m tools.editorial_review --batch data/candidates.json --history-ref main --evidence data/review-evidence.json --output data/review-queue.json
```

The generated template contains six checks, all initially `unknown`:
`source_access`, `employer_identity`, `application_route`, `share_permission`,
`vacancy_open`, and `history_review`. Set each to `confirmed` only with actual
manual evidence, or `rejected` when the corresponding condition definitely fails.
An inaccessible page remains `unknown`; do not confuse blocked access with an
expired vacancy. The editor must review all available history, including any
sessions and publication journal evidence not represented by Git.

For candidate matches, choose `distinct` only after confirming different roles,
or `duplicate` after confirming a repost. Unclear matches remain `unknown`.
An exact prior canonical identity is rejected regardless of the requested match
disposition. Both the candidate and the supplied history have SHA-256 digests;
the reviewed UTC day must match the candidate's day. Changing the content,
history or date invalidates the attestation. Digests bind the review to content;
they are not authenticated signatures or independent verification.

Queue values are `hold`, `rejected` and `ready_for_editor`. The latter means
the supplied manual checks are currently affirmative and all duplicate signals
resolved. It does **not** approve publication or modify the batch. The editor
still needs to select the entries, confirm against original sources, and follow
the existing PR and journal process. The CLI writes a new local JSON file only,
refuses existing files, and never writes the production batch. The queue
contains normalized source keys, statuses, field names, hashes and score, no
contacts or raw descriptions. Keep candidates and evidence outside public Git.

Normalize case, Arabic/Persian characters, whitespace, zero-width joiners and
pipe-delimited aliases only for review suggestions. A canonical source key is an
exact match. Equal normalized titles plus overlapping company aliases and compatible known
location/work values suggest a possible repost. A short city label can match a
longer address containing it, and work-mode matching tolerates omitted contract
types while checking conflicting declared modes or full/part-time terms. The
reviewer must compare original descriptions, timestamps and actual application
routes. Do not silently drop distinct roles. Persistent cross-source fingerprints
remain unchanged to avoid incompatible historical records and an unsafe migration.

## Link and freshness checks

Supported direct URL syntax and review date do not verify live access,
a real application route, employer share permission or advertiser deadline.
The report requests manual live confirmation until a current matching attestation is supplied.
Reject expired and ambiguous listings in editorial review, and do not submit
when the original cannot be inspected. Existing storage and send-time checks
remain in force. An advertiser deadline in Persian text is displayed as supplied;
never derive its Gregorian date without independent verification. If a date is
verified, the editor may set `valid_until`. Posting only on the review day is
stricter than this deadline.

## Transparency score

The provisional information-transparency score measures completeness of announced information,
not an employer's quality or a candidate's suitability. The weights total 100:

| Evidence | Points |
| --- | ---: |
| Identity and location | 7.5 + 7.5 |
| Responsibilities | 20 |
| Skills and experience | 10 + 10 |
| Contract type and work mode | 7.5 + 7.5 |
| Numeric pay with currency | 20 |
| Deadline and benefits | 5 + 5 |

Known absence of a benefit is different from missing data. Recognized
placeholders and negotiable pay score zero for the relevant field. Numeric pay
requires an amount beside a currency (optionally with a magnitude), or a currency
code/symbol beside an amount, so unrelated experience numbers do not score as pay. These
heuristics are deliberately limited, no AI or paid APIs are used, and score
calibration against independent human reviewers is still required. A high completeness score does not authorize sending. New structured curated cards display this as an experimental information-transparency score, explicitly not a rating of the employer or job quality.

New structured curated cards render the single application section below the
title, employer, work/location, salary and experience and ahead of long bullets.
Legacy curated and ordinary cards retain their previous layout. No existing
messages are edited.

## Acceptance and remaining work

```powershell
python -m unittest discover -s tests -p test_editorial_quality.py -v
```

This slice covers the v1 contract, normalized review suggestions, UTC freshness,
syntax validation, local manual review queue, experimental completeness score and
mobile hierarchy. Before migrating the local review queue into a production database or changing
historical duplicate fingerprints, complete backup/restore
verification and design migration tests. Live link and application checks still
require an authorized editor. A subjective quality rating or a ranking of employers must not be added without an independently calibrated rubric and adequate evidence. The experimental public completeness indicator does not establish either.
