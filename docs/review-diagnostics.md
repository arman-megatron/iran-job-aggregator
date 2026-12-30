# Editorial evaluation diagnostics (offline)

## Separate discovery, validation and publication

What appears in an authenticated feed is not equivalent to a publicly
accessible, directly linked employer post. The source coverage report measures
limited public discovery across the approved sources. A candidate may have
never reached editorial review (or been reachable at all). Do not use a zero
candidate count to claim zero vacancies, or classify blocked/search-only
sources as having no verified vacancies.

Use the existing editorial inspection and digest-bound manual evidence. The
new count-only diagnostic is a wrapper around it; it does not fetch sources,
confirm evidence, authorize publication, calculate a quality threshold, or
change production behavior.

| Dimension | Existing policy | Diagnostic interpretation |
|---|---|---|
| Source identity and syntax | Direct approved-source listing; LinkedIn requires a public employer post, not a LinkedIn Jobs URL | An invalid batch fails validation; must correct/remove invalid inputs before using counts |
| Verification date | Must be reviewed on the current UTC day; future dates and explicit expiry reject | Stale verification is a hold for re-review, not evidence that the underlying vacancy closed |
| Publication date | Observe explicitly; prefer the last 48 hours | Not the `verified` date; no automated 48-hour exclusion. Unknown date is not a verified fresh listing |
| Actual application route and open status | Manually verify the live route and role is open | Unknown = hold; rejected check = reject |
| Employer identity and sharing permission | Manually verify the employer and permission to share | Unknown = hold; suspicious or explicitly not shareable = exclude rather than fabricate an attestation |
| Location and work | At least one of the two known | Both unknown = hold |
| Role details | At least one of skills, duties or experience known | All unknown = hold |
| Duplicate history | Exact listing and manually confirmed repost reject | Possible repost = hold for explicit distinctness review |
| Salary, benefits, deadline | Report only known details; do not infer missing values | Transparency gaps, not standalone rejection reasons |

The existing final publication gate also checks eligible card structure,
synthetic/test markers and message length. A `ready_for_editor` outcome is not
publication approval; it is bounded by the actual manual evidence and history
used during the review. The diagnosis intentionally does not invent reasons for
candidates that did not enter the private batch.

## Run locally with a private candidate batch

From the repository root, with the same base history and already completed
review evidence used by the normal inspection:

```powershell
python -m tools.review_diagnostics --batch PATH_TO_PRIVATE_CANDIDATES --history-ref main --evidence PATH_TO_PRIVATE_EVIDENCE
```

Exported historical batches may also be supplied with repeated `--history`;
use `--history-ref` with the unchanged local base main. Without evidence,
unverified checks remain unknown and candidates remain on hold. The tool
does not fetch missing history or provide completeness guarantees. Do not
commit candidates, evidence, or diagnostic outputs. Paths and evidence
contents are never printed as part of the summary.

- `queue_status_counts`: mutually exclusive rejected / hold / ready counts.
- `hard_reason_counts`: explicit rejection causes in valid reviewed records.
- `unresolved_reason_counts`: unknown checks, stale or mismatched evidence,
  missing role/context details, or unresolved reposts, including holds within a
  rejected record. Use `reason_counts_by_queue_status` to isolate actual holds.
- `transparency_missing_counts`: nonexclusive gaps in source-stated facts; some
  fields may overlap a real context/detail hold. The weighted transparency
  score is not a pass/fail threshold.
- Reason counts can overlap; do not sum them as numbers of candidates.
- Malformed input, invalid history/evidence, or unrecognized reason semantics
  fails closed without diagnostic counts; it is not a valid zero-candidate
  outcome.

A useful investigation compares this report with source coverage and actual
publication logs. If review is mostly held for access, dates, attestation or
duplicate review, improve observation and evidence capture; lowering a score
cannot solve these issues. If missing pay dominates transparency gaps, retain
eligible postings and label the unannounced pay honestly. Do not change any
send or retry policy based on this diagnostic.
