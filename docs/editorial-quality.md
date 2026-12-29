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

Run from the root with an optional previously exported batch:

```powershell
python -m tools.editorial_review
python -m tools.editorial_review --batch editorial/batch.json --history history/batch.json
```

All inputs are local JSON and must satisfy the v1 contract. Export history files
from an authorized version of the repository manually as needed. Repeat
`--history` for several historical batches. The report displays source keys,
review status, missing field names, duplicate review flags and score. It does
not include contacts or raw source content. It does not collect web data, call
Telegram, approve a candidate, store a persistent moderation queue or publish.

Normalize case, Arabic/Persian characters, whitespace, zero-width joiners and
pipe-delimited aliases only for review suggestions. A canonical source key is an
exact match. Equal normalized titles plus overlapping company aliases, without
conflicting explicit location or work string, suggest a possible repost. The
reviewer must compare original descriptions, timestamps and actual application
routes. Do not silently drop distinct roles. Persistent cross-source fingerprints
remain unchanged to avoid incompatible historical records and an unsafe migration.

## Link and freshness checks

Supported direct URL syntax and review date do not verify live access,
a real application route, employer share permission or advertiser deadline.
The report deliberately requests manual live confirmation for every entry.
Reject expired and ambiguous listings in editorial review, and do not submit
when the original cannot be inspected. Existing storage and send-time checks
remain in force. An advertiser deadline in Persian text is displayed as supplied;
never derive its Gregorian date without independent verification. If a date is
verified, the editor may set `valid_until`. Posting only on the review day is
stricter than this deadline.

## Transparency score

The provisional internal score measures completeness of announced information,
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
placeholders and negotiable pay score zero for the relevant field. These
heuristics are deliberately limited, no AI or paid APIs are used, and score
calibration against independent human reviewers is still required. The score is
not displayed publicly. A high completeness score does not authorize sending.

New structured curated cards render the single application section below the
title, employer, work/location, salary and experience and ahead of long bullets.
Legacy curated and ordinary cards retain their previous layout. No existing
messages are edited.

## Acceptance and remaining work

```powershell
python -m unittest discover -s tests -p test_editorial_quality.py -v
```

This slice covers the v1 contract, normalized review suggestions, UTC freshness,
syntax validation, offline review queue signal, internal completeness score and
mobile hierarchy. Before turning the review signal into a persistent moderation
queue or changing historical duplicate fingerprints, complete backup/restore
verification and design migration tests. Live link and application checks still
require an authorized editor. The quality score should be independently
calibrated before any public use.
