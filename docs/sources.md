# Source acquisition

Policy review: 2026-12-26. No external source is authorized or connected.
The private intake channel accepts direct employer submissions; send only
content you own or can republish. Keep the original application link.

## Priority sources

| Source | Access route | Status |
|---|---|---|
| Direct employer submissions | Existing private intake | Available |
| Employer career pages | Authorized first-party JobPosting metadata or employer-provided export | Candidate; reusable web bridge available |
| Telegram channels | Bot API for approved partners or original employer submissions | Pending |
| Jobinja | Clarify automated metadata/link redistribution with the site; limited noncommercial sharing exception exists | Conditional candidate; automation disabled |
| LinkedIn | Approved integration or employer-provided first-party vacancy data | Candidate; not enabled |
| Quera Jobs, Ponisha, Karlancer, Parscoders, BuildIran | Review terms and request suitable feeds | Pending |

## Employer career page expansion

Start with three to five employers with permitted, public structured vacancy
data or an approved feed, then expand toward 20–50 employers. Reuse shared
career-site templates and ATS (applicant tracking system) adapters where
possible. Review permissions and actual metadata quality first. No separate
paid infrastructure is planned for this pilot. The generic web bridge
supports a single authorized job-detail URL or an authorized local JSON batch;
bounded, same-origin career-directory discovery is available for authorized
server-rendered sites. Cloud scheduling supports the bounded adapter after explicit authorization.
Site-specific parsers and JavaScript-only directory discovery remain future work.

## Excluded from the MVP

| Source | Reason | Re-entry condition |
|---|---|---|
| Jobvision | Terms restrict copying, publication and extraction of substantial machine-readable data; warn of possible legal/criminal consequences. | Written permission |
| IranTalent | Limited-license terms restrict copying, distribution and multi-user electronic storage; reserve civil or criminal action for violations. | Written permission |

No source-specific scrapers for these two boards are planned without written
authorization. Generic Playwright inspection remains a separate preview tool;
technical access does not imply a right to redistribute.

## Jobinja: conditional exception

Both the employer and job-seeker terms permit unchanged, attributed,
noncommercial informational use. They require source links when content is
published on other websites/blogs, restrict commercial reuse and conversion
without written permission, and state that no publishing license has been
granted to date. The exception does not clearly authorize automated bulk
extraction, reformatted Telegram posts, or a monetized aggregator.
Keep Jobinja on the candidate list but do not enable automated collection or
republication until its scope is confirmed in writing.

The platforms' contract terms and statutory liability are distinct. Iran's
Electronic Commerce Act, Articles 62 and 74, addresses protected works and
penalties for infringement; whether it applies to particular job metadata
requires case-specific legal assessment. No specific penalty for our proposed
metadata-only workflow was established in this review.

### Official sources

- [Jobvision terms](https://jobvision.ir/terms) and [FAQ](https://jobvision.ir/faq)
- [Jobinja job-seeker terms](https://jobinja.ir/knowledge/job-seeker-faq/pages/job-seeker-tos), [employer terms](https://jobinja.ir/knowledge/employer-faq/pages/employer-tos) and [FAQ](https://jobinja.ir/knowledge/job-seeker-faq)
- [IranTalent terms](https://www.irantalent.com/terms-and-conditions) and [FAQ](https://www.irantalent.com/faq)
- [Iran Electronic Commerce Act (WIPO Lex)](https://cdn.nestjs.wipolex.wji.prd.web1.wipo.int/wipolex/en/legislation/details/7711)
- [LinkedIn terms](https://www.linkedin.com/legal/user-agreement)
- [Telegram content licensing](https://telegram.org/tos/content-licensing)

Contact: [Jobinja](https://jobinja.ir/contact) (hi@jobinja.ir).

## Telegram partner candidates

| Channel | Public contact (where confirmed) |
|---|---|
| [forte_openpositions](https://t.me/forte_openpositions) | Not verified |
| [CE_Job](https://t.me/CE_Job) | @CE_Job_Admin |
| [biemp](https://t.me/biemp) | @imenpour_amir |
| [LianJob](https://t.me/LianJob) | @Lian_support |
| [mondjobs](https://t.me/mondjobs) | @Mondjobs_support |
| [welinkup](https://t.me/welinkup) | Founder @bayatsepehr |
| [remotejobs_ir](https://t.me/remotejobs_ir) | Not verified |
| [Sharif_Welding](https://t.me/Sharif_Welding) | Not verified |
| [tonhunt](https://t.me/tonhunt) | Not verified |

Ask the partner to confirm permission for automated ingestion and republication
of job metadata with application links, source attribution, and any restrictions
on frequency, monetization or retention. Keep permission records privately.
The admin must add the bot to the source channel. The bot reads only new posts
from approved channels where it is a member, not arbitrary history.
Only original, structured posts from public partner channels are supported.
Do not enable a partner ID before agreeing on permissions and the data format.

## Current launch policy: curated original links

Primary sources only: Jobinja, LinkedIn and the nine Telegram channels above.
Ordinary permitted sharing of individual original links does not require a
partner integration. Do not contact source administrators on the owner's
behalf. Keep the partner adapter dormant unless specifically authorized;
the owner reserves all external account messaging for explicit approval.

Use direct vacancy links, not copied descriptions or bulk automated extraction.
LinkedIn's User Agreement §8.2 prohibits scraping and unauthorized copying;
Telegram's general terms restrict data scraping. Jobinja's attribution
condition is not a blanket license for transformed or commercial republication.
See [Telegram terms](https://telegram.org/tos). Regional accessibility does
not establish permission to extract data. Link eligibility only validates the
URL format; an editor must check the listing and sharing conditions before
submitting. New employer websites remain a future expansion.
