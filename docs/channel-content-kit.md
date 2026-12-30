# Channel content and visual identity kit

**Status:** editorial draft. No changes to the live channel or publisher.
D14 and D17 copy is ready for owner review. D15 keeps the existing brand and
username. D16 is a proposed visual identity, not an installed logo. D18 is a
digest specification, not a scheduled message.

Open [the standalone Persian mobile preview](../examples/channel-content-preview.html)
from the local repository in a browser. It contains only proposed copy and
placeholders, with no external assets, scripts, live contact actions, or Bot
API integration.

## D15 — Existing brand

- Canonical identity: **Iran Job Aggregator**
- Existing public channel handle: **@IranJobAggregator**
- Suggested Persian display descriptor: **فرصت‌های شغلی ایران**
- Never automatically rename the channel or change its username. Check the
  configured destination and obtain owner approval before any profile change.

The promise is a clear, factual summary and a path to the original application
instructions for individually checked opportunities in Iran. It does not claim
complete market coverage, guaranteed posting frequency, employer endorsement,
exclusive vacancies or guaranteed employment.

## D17 — Proposed public bio

Plain text to review and copy:

> فرصت‌های شغلی ایران از منابع مجاز و قابل بررسی | خلاصهٔ فارسی، لینک منبع اصلی و مسیر ارسال رزومه | اطلاعات اعلام‌نشده حدس زده نمی‌شود.

The draft is short enough for concise presentation; confirm its actual fit in
the channel editing interface before approval. Do not include an invented
admin username, additional contact method, or an invitation to send personal
documents to the aggregator.

## D14 — Proposed pinned guide

Plain text to review and copy:

> **راهنمای کانال**
>
> در Iran Job Aggregator آگهی‌های استخدامی ایران را پس از بررسی موردی، با خلاصهٔ فارسی و لینک منبع اصلی منتشر می‌کنیم.
>
> ۱. عنوان شغل، محل، نوع همکاری و شرایط اعلام‌شده را بررسی کنید.
>
> ۲. اگر حقوق، مزایا یا مهلت در منبع اعلام نشده باشد، آن را حدس نمی‌زنیم.
>
> ۳. برای اقدام، فقط مسیر درخواست درج‌شده در آگهی را دنبال کنید و قبل از ارسال مدارک، اعتبار مقصد و باز بودن فرصت را دوباره بررسی کنید.
>
> ۴. امتیاز آزمایشی شفافیت، کامل بودن اطلاعات اعلام‌شده را می‌سنجد و توصیه‌ای دربارهٔ کیفیت کارفرما یا مناسب بودن شغل نیست.
>
> تعداد و زمان انتشار به فرصت‌های قابل بررسی بستگی دارد. کانال جایگزین بررسی شخصی کارجو نیست و رزومه دریافت نمی‌کند.

Use one concise pinned guide rather than repeated explanations under every
vacancy. Preserve the existing card format and source attribution. Do not
change channel settings, pin or send this draft from the preview.

## D16 — Proposed visual identity

Use the restrained visual language already introduced in
[card-preview.md](card-preview.md). Reuse it for future assets instead of
mimicking any specific platform interface.

| Element | Proposal |
| --- | --- |
| Identity | Text wordmark, Iran Job Aggregator with a Persian descriptor |
| Primary | `#006C64` teal for the brand and actionable links |
| Dark text | `#1B2B35` on white or light backgrounds |
| Muted text | `#465A67` for secondary text |
| Background | `#F0F3F5`, card surface `#FFFFFF` |
| Border and warning | `#D7E0E5` and `#8B3C23`; always pair warning color with text |
| Typeface | RTL Persian system font with Tahoma/Arial fallback |
| Proposed compact mark | IJA lettermark, high-contrast, no vendor icon or job-board imitation |

The wordmark preview is a typography concept. Before creating or changing an
avatar, review a genuinely legible small-size mark, ensure the owner has
rights to any assets, and use the same accessible palette. No avatar file or
final logo registration is asserted.

## D18 — Daily digest proposal

A digest is useful only when the production journal has reconciled confirmed
publication records. It is not required on an empty day. It should not create
a second automated posting path or repeat uncertain sends.

**Review gate**

- Choose the report date as a Tehran calendar day. Use
  [the daily publication report](publication-report.md) from a current private
  journal snapshot to determine the confirmed sends in the intended
  production destination. An aggregate count alone is insufficient to identify
  the jobs to include.
- Privately reconcile each confirmed sent attempt with its actual Telegram
  message and vacancy record, in the intended destination. Exclude unknown
  outcomes, unconfirmed legacy flags, test-channel sends and ambiguous links.
  Recheck that each original opportunity is still actionable; omit stale
  entries. A digest count for listed jobs may therefore be smaller than the
  total confirmed sends that day.
- Use only the original source link already verified for each listed job.
  Do not invent Telegram post URLs, counts, links, or application contacts.
- If the report has no confirmed and eligible entries after reconciliation,
  skip the digest. Missing or partial journal evidence also means hold.
- Generate this as a draft for owner review. No scheduler, new publishing cap,
  or live automation is introduced by this kit.

**Template (placeholders only)**

> **مرور فرصت‌های امروز | {تاریخ تهران}**
>
> آگهی‌های این مرور: {تعداد فهرست پس از بازبینی}
>
> • {عنوان شغل} — {شرکت} | {محل اعلام‌شده یا «اعلام نشده»}
>
> {لینک مستقیم منبع اصلی آگهی}
>
> برای اقدام، اطلاعات و باز بودن فرصت را در منبع اصلی دوباره بررسی کنید.

Each listed job appears once. The date, count and list must agree with the
reconciled records. Internal details such as journal IDs, uncertainty status,
source review submission history and snapshot identifiers never appear in the
public copy.

## Acceptance and activation

- Review bio, guide, and digest copy for clarity in Persian, factual scope,
  and consistency with the current editorial workflow.
- Open the example locally at 320px, 390px, and desktop viewport widths.
  Check RTL reading order, long-text wrapping, significant labels and
  contrast without relying on color alone.
- Verify that the digest example contains placeholders only and cannot send a
  message or navigate to recruitment forms. It must not be used as live text
  without independently replacing and reviewing placeholders.
- Owner approves each actual channel edit, avatar or pin separately.
  Confirm the actual destination and final rendering before applying a change.
  Keep a private copy of the previous profile and pinned content to support
  rollback if a change is later approved.
