# Editorial source review and coverage

Scope: Jobinja, publicly shared employer LinkedIn posts for jobs in Iran, and
public channels forte_openpositions, CE_Job, biemp, LianJob, mondjobs, welinkup,
remotejobs_ir, Sharif_Welding, tonhunt. No personal Telegram login, unsolicited
messages, restricted content, automated bulk downloads, or additional sources.

## Review checklist

1. Inspect Jobinja's public homepage latest listings and open a small number of
   diverse original postings. Public search alone missed recent postings in the
   2026-12-29 review.
2. Search LinkedIn for public employer recruitment posts with a direct activity
   URL, Iran location, actual application route, explicit public sharing intent
   and verifiable publication date. Company profiles and generic jobs pages are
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

Weekly target: provisionally 3 verified new listings per day, with no quota
filling. Record counts per source, reachable/unavailable status, reviewed,
accepted, rejected by reason, unique IDs, confirmed publication count, and gap
since last confirmed send. Assess after 7 days; do not extrapolate a single
successful batch to sustained daily volume. Publication status comes from the
journal and logs, whereas the source_coverage tool only counts current batch
links.

```powershell
python -m tools.source_coverage
python -m tools.editorial_review
```
