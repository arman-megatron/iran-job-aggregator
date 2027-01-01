# Editorial source review and coverage

Scope: Jobinja, publicly shared employer LinkedIn posts for jobs in Iran, and
public channels forte_openpositions, CE_Job, biemp, LianJob, mondjobs, welinkup,
remotejobs_ir, Sharif_Welding, tonhunt. No personal Telegram login, unsolicited
messages, restricted content, automated bulk downloads, or additional sources.

## Scheduled review after December 31, 2026

The separate editorial task is scheduled every two hours from 07:00 through
21:00 Tehran time (eight slots). A slot does not prove a review ran. Record
the actual review and [daily funnel](daily-operations.md) privately. Start with
the public web reader on [Jobinja](https://jobinja.ir/) and use it for the
nine public Telegram previews. Use an ordinary signed-out browser only if
the reader is unavailable or fails to render without an access denial. Stop
that source for the run on CAPTCHA, HTTP 403, login requirements or other
site restrictions. Never switch tools to get around a barrier.

If the homepage lacks dates, inspect only the first page linked by “مشاهده همه”
in publication order before spending direct attempts. Accept an explicit date
beside a Jobinja link only when its exact destination is established on the
same day and the original listing agrees. Confirm active status, sharing and
application on the original. Hold uncertain matches. Search order, crawl
time, urgency and related jobs provide no publication date. LinkedIn and
Telegram require a verifiable date on the original public post.

If two consecutive reviews produce zero verified candidates because of
technical barriers or missing verifiable dates and owner intervention is
needed, report the blocker and required action once in Persian. Suppress
identical notices until the situation changes. Keep per-run evidence private.

## Review checklist

1. Inspect Jobinja's public homepage latest listings and open a small number of
   diverse original postings. Public search alone missed recent postings in the
   2026-12-29 review.
2. Search LinkedIn for public employer recruitment posts with a direct activity
   URL, Iran location, actual application route, explicit public sharing intent
   and verifiable publication date. Do not require the literal word “reshare” or
   “بازنشر” in the text or search query: public visibility and an employer’s
   recruitment/share intent must be observed, not inferred from a search hit.
   Company profiles and generic jobs pages are
   not sufficient.
3. Review each of the nine public Telegram sources individually. Click only an
   original post relevant to recruitment. Do not rely on previews with no date
   or application route. Stop at any access barrier.
4. Record the UTC verification date and original URL; prefer posts published in
   the last 48h. Never infer salary, expiry, work mode, or employer identity.
   For an authorized Jobinja share link, the existing canonicalizer removes
   referral query parameters; the listing ID is preserved. Record access
   limitations separately from a confirmed broken link.
5. Check prior editorial batches, launch cards, source IDs and possible matching
   company/title/location. Run the offline review tool; manually resolve any
   duplicates, ambiguity or missing real application route. Only approved
   entries go into batch.json. Do not assume syntax validation proves liveness.
6. Replace only editorial/batch.json with up to 3 new entries, matching the
   verified UTC day. PR, successful Tests for the exact head, merge, confirm
   publication journal/Cloud job aggregator log. Never repeat an uncertain send.

## One bounded review per run

Start from an empty record each run. Check one public latest page per source or
one targeted public search if no page is available. For LinkedIn use a public
post search using a rotating role/region or employer-hiring keyword, such as
`site:linkedin.com/posts/ استخدام تهران`,
`site:linkedin.com/posts/ hiring Iran`, or
`site:linkedin.com/posts/ فرصت شغلی`. These are alternative queries across
limited runs, not permission for additional bulk searches or opening more than
the original limits. A user may voluntarily provide direct public employer
post URLs from their own viewing; count them against the same LinkedIn and
total caps, and independently inspect the original publicly accessible post.
A private/personal feed, screenshot or copied caption without accessible
original evidence does not authorize publication. For each
approved Telegram channel use its public `https://t.me/s/<channel>` preview.
Do not log in, follow external aggregators, enumerate post IDs, or try alternate
routes around an access restriction. Inspect at most four individual postings
per source and twelve total. Prioritize a first pass across sources before
spending remaining checks on any one of them. Stop at three selected vacancies,
but still record the actual status of every source. Never convert an unreviewed
source into a negative finding to meet a coverage target.

The tool below only checks the format and consistency of manually recorded
observations. It does not fetch, publish, authenticate or assert that reviews
happened. Keep the report out of Git and separate from editorial/batch.json.
The commands use a unique local file in the Windows temporary directory.

```powershell
$review = Join-Path $env:TEMP ("source-review-" + [guid]::NewGuid() + ".json")
python -m tools.source_coverage --template | Set-Content -Encoding utf8 $review
# Edit the file with the observed outcomes and save before continuing.
code --wait $review
python -m tools.source_coverage --review $review
```

Use one UTC date and all eleven source keys exactly as generated. For each
source choose one status. Counts describe direct postings reviewed in this run.

| Status | Meaning |
| --- | --- |
| `unchecked` | No review performed, including a skipped source after the limit |
| `search_only` | Only search results, profiles or snippets available; no original page examined |
| `blocked` | Original source unavailable, restricted or unreadable; no candidate inspected |
| `no_verified` | Public page examined; no qualifying vacancy found in the reviewed sample |
| `verified` | At least one eligible, unique candidate verified; publication still unknown |

For a partial review, count inspected posts only. Use `no_verified` or
`verified` and note partial access separately in the private run history.
Do not count unseen posts. A visible source page with no suitable links can
have zero reviewed and `no_verified`. Do not use this status when access failed.

```json
{"status": "verified", "reviewed": 2, "verified": 1, "rejected": {"duplicate": 1}}
```

Record one primary rejection reason per unsuccessful candidate: `stale`,
`date_unknown`, `duplicate`, `out_of_scope`, `no_apply`, `ambiguous`,
`suspicious`, `not_shareable` or `inaccessible`. Use nonnegative integer counts.
Reviewed must equal verified plus rejected. Do not include names, URLs, tokens
or notes in this report. Use UTF-8 JSON up to 16 KiB. Preserve the summary in
private run history even on zero-result runs. If there are no eligible new
items, leave the batch unchanged and do not open a PR or repeat dispatch.


## Acceptance and prioritization are separate

The quality score measures disclosed information, not employer reliability or
applicant fit; it is not an acceptance threshold. Salary, benefits, deadline
and other unannounced optional fields are not required for publication and
must not be invented. An actual employer/title, at least known location or
work information and at least known experience, duties or skills are necessary
for a useful structured editorial card. Source access, employer attribution,
application route, share permission, open vacancy, and duplicate/history
review remain independent manual verification checks.

Prefer the last 48 hours, but a known posting age beyond 48 hours is a soft
prioritization signal, not by itself proof of expiration. An older listing
may only enter the batch if separately verified as still open and relevant,
with a current-UTC-day review, verifiable publication date and trustworthy
application route. No timestamp or missing access evidence remains a hold
or an accurately recorded rejection reason for the current review, not
evidence that the market is empty. Do not invent dates, auto-approve unseen
posts, treat a generic profile as an employer post, or confuse a stale manual
review date with the date of the listing.

To learn whether discovery or validation is limiting the yield, start with a
small consensually provided set of direct public LinkedIn URLs that an operator
actually found. For each allowed capped review, distinguish original link
accessible, evidence incomplete/hold, hard failure, and ready for editor.
A voluntary sample is neither a market census nor measured recall without a
known reference set. The existing limit of three selections per run is not a
target that must be met. No change to source authorization, cadence, publication
policy, expiry or history rules is made by this clarification.

## Review record (2026-12-29)

| Source | Result |
| --- | --- |
| Jobinja | Public latest list reachable; 4 individual candidates reviewed, 3 accepted and 1 held due to employer/profile ambiguity |
| LinkedIn | Search returned profiles; no verified fresh direct employer post |
| forte_openpositions | Public top page unavailable |
| CE_Job | Public page reachable; no qualifying recent vacancy |
| biemp | Public page reachable; old listings |
| LianJob | Public page reachable; candidate date not verified |
| mondjobs | Public top page unavailable |
| welinkup | Public top page unavailable |
| remotejobs_ir | Public top page unavailable; historical indexed page insufficient |
| Sharif_Welding | Public top page unavailable |
| tonhunt | Public page reachable; no verified Iran vacancy |

A reachable page may still yield no eligible postings. Availability changes over
time; do not treat this as a permanent assessment of any channel.

The earlier provisional aim was three new verified listings per day.
See [capacity and targets](roadmap-sprints-6-10.md#capacity-and-targets)
for the separate stability benchmark. Never fill a quota. Record counts per source, reachable/unavailable status, reviewed,
accepted, rejected by reason, unique IDs, confirmed publication count, and gap
since last confirmed send. Assess after 7 days; do not extrapolate a single
successful batch to sustained daily volume. Publication status comes from the
journal and logs, whereas the default source_coverage command counts current
batch links independently of the manual review.

```powershell
python -m tools.source_coverage
python -m tools.editorial_review
```
