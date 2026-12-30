# Public LinkedIn candidate discovery & handoff (A04/A02)

The personalized, signed-in LinkedIn feed and the public search index do not show the same universe of content. Seeing ten opportunities in a personal feed is not evidence that a public-only review can access, date or verify those ten posts. A failed search is also not evidence that there were no vacancies. No account login, personalized/private feed extraction, browser session reuse, contact with employers, alternative access route after a block or expanded source is authorized by this helper.

## Bounded public search

Do not treat one query requiring the word `بازنشر` as exhaustive: employers may invite sharing using different language or post the public recruitment notice in English. For the one bounded public search per source per run, choose **one** targeted query appropriate to the search service (not all four sequentially):

- `site:linkedin.com/posts/ (استخدام OR فرصت شغلی) (ایران OR تهران)`
- `site:linkedin.com/posts/ (همکار OR جذب نیرو OR رزومه) (ایران OR اصفهان OR مشهد)`
- `site:linkedin.com/posts/ (hiring OR vacancy OR "join our team") (Iran OR Tehran)`
- `site:linkedin.com/posts/ (استخدام OR hiring) (دورکاری OR remote) Iran`

Rotate query families on later scheduled reviews when appropriate. Search snippets and profiles are discovery only. Prefer a recent employer-authored or explicitly employer-authorized public post; an index's crawl date is not its publication date. Use the original direct post (activity ID), not `linkedin.com/jobs/view/`, company/profiles, posts visible only after login, or other job boards. Public discovery does not itself establish share permission. Review the real original for date, employer identity, sharing intent, open vacancy, Iran relevance and a real application route. Stop at an access barrier, without retrying a blocked post via another spelling/domain or session.

The owner may voluntarily provide a small JSON list of direct publicly shareable employer post URLs they encounter, without supplying account credentials, exporting private feed content, or sharing personal information. A link supplied by the owner is only a lead. It undergoes exactly the same public direct-post and history review, and must remain unverified when inaccessible or insufficiently evidenced. No posting or account action follows from supplying the URL.

## Local URL planning (offline)

`tools.linkedin_discovery` accepts a private list of at most 12 discovered URL references and the current base batch plus up to 29 other supplied historical batches (and optionally an existing local Git reference). It uses the project’s existing direct-link parser, accepts only `linkedin:post` identities, drops tracking queries, and de-duplicates the same post ID across `/posts/` and `/feed/update/` spellings, already attempted links, and available history/legacy cards. An exact identity already in history is avoided in the plan; this does not prove it was published. A different ID is not proof of distinct vacancy. The plan reserves at most four direct LinkedIn post attempts within the 12 direct attempts for all sources; the owner should still perform the full 11-source coverage review and record blocked, unverified and unchecked separately. All direct attempts, even failed access, consume the existing budget. Do not retry unapproved, unavailable or already attempted leads.

Example from the repository root in PowerShell, with a private input file containing a JSON array of URLs and the actual current base branch checked locally:

```powershell
python -m tools.linkedin_discovery --links "$env:TEMP\linkedin-leads.json" --history editorial/batch.json --history-ref main --linkedin-attempted 0 --total-attempted 4
```

For example, after one LinkedIn attempt and a total of six attempts, supply `--linkedin-attempted 1 --total-attempted 6 --attempted-links "$env:TEMP\linkedin-attempted.json"`, with one entry per prior LinkedIn attempt; do not overwrite or reset counts between searches in the same run. Add `--source-blocked` if the source cannot be accessed; then nothing is proposed for review. The planner makes no network requests and emits only a bounded proposed link list and counts of omitted leads. No lead is approved. Keep inputs/output private, do not commit them, and never count planned links as directly reviewed or verified. The CLI rejects malformed or over-limit inputs. The operator is responsible for current local history and honest per-run attempt counts; complete history or publisher-journal coverage is not proven. `--history` can be repeated to include exported authorized history when the local Git ref is unavailable.

## Eligibility vs completeness

An old/unclear publication date, missing or unreachable real application route, inaccessible original, uncertain employer authorization or identity, exact duplicate, or suspected fraudulent content may require a hold or rejection; record the actual basis. Prefer opportunities published within the last 48 hours (do not guess the date). Distinguish the **UTC day on which we verified** the vacancy from its publication date or advertised deadline. Missing optional salary, benefits, seniority, attendance model or advertised deadline do not alone disqualify an otherwise verifiable vacancy. The card still needs the required structural and role information, and unknown fields must stay unknown. Transparency score reflects announced information and ranking suggestions, not employer quality or an approval cutoff. The existing `editorial_review` manual six-check evidence and exact/possible duplicate handling remain the final gate. This planning helper neither changes those checks nor extends the allowed source/attempt/publication quotas.
