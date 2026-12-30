# Product KPI evidence (H01–H05 / H16)

This local, count-only report defines a small measurement baseline rather than
a live dashboard, market-size estimate, or vacancy conversion funnel. It builds
on the existing seven-UTC-day source review and optional, independently
generated publication report for one Tehran calendar day. No production service,
database connection, new source permission, network call or dependency is added.

Generate the optional count-only publication report as described in
[publication-report.md](publication-report.md) from a private restored snapshot
or verified backup bundle. Keep source review inputs and outputs private.

```powershell
python -m tools.product_kpis --start 2026-12-23 --reviews data\source-review-week.json
python -m tools.product_kpis --start 2026-12-23 --reviews data\source-review-week.json --publication data\publication-report.json
python -m tools.product_kpis --start 2026-12-23 --reviews data\source-review-week.json --format csv | Out-File -Encoding utf8 data\product-kpis.csv
```

The optional publication input must be the exact JSON shape emitted by the
existing report. Structural checks ensure count consistency but cannot
authenticate the snapshot or confirm that it is production data; reconcile the
journal and report date privately before drawing conclusions. A selected
destination and all recorded destinations are not interchangeable. No
publication report means unknown publication counts, not zero.

## Definitions and limitations

| KPI | Numerator | Denominator / unit |
|---|---|---|
| Observed calendar-day coverage | UTC dates with at least one recorded review | 7 days |
| Recorded source slots | Number of validated runs × 11 | count, includes unchecked and inaccessible slots |
| Direct-review outcome | Verified or no_verified source status | all recorded source slots, not a network reachability SLA |
| Verification rate | Verified candidate observations | directly reviewed candidate observations |
| Source share | Source-specific reviewed (or verified) observations | all reviewed (or verified) observations, respectively |
| Duplicate rejection rate | Reviewed observations rejected as duplicate | all reviewed observations; not dedup hits at ingest or a unique-vacancy rate |
| Date/no-apply rejection rate | Observations rejected for the named reason | all reviewed observations |
| Daily reviewed / verified | Recorded UTC-day observations | count; missing date is unknown |
| Confirmed publication | Journal-confirmed sends for one Tehran calendar day | count in selected journal scope, not a live channel census |

Status counts preserve unchecked, blocked, search_only, no_verified and verified
separately. A recorded zero means the review ran or reported that status, not
that the Iranian job market contained zero vacancies. Repeated observations of
one vacancy may appear in multiple runs. A zero denominator yields a null
percentage, never 0%. An empty history makes candidate observations unknown;
run count and recorded calendar coverage can legitimately equal zero.

H05 is only partially observable: date_unknown/no_apply rejection is distinct
from general missing-field completeness. No field-completeness data, unique
vacancy rate, true duplicate-vacancy percentage, or publication conversion
rate can be inferred from these report inputs. The first three unknown metrics
are explicitly null; a conversion metric is deliberately omitted. The UTC review
window and the Tehran journal day are independent populations and dates. No
weekly throughput, source-to-send ratio, employer rankings, or publication
promise is warranted.

## Local BI contract

JSON schema_version 1 contains source_window (start_utc, end_utc, observed_days,
run_count, all_days_observed, end_is_current_utc_day), publication_day (null or
day_tehran/scope), and rows. Every row has group, source, day, metric, numerator,
denominator, value and unit. Groups: source_week, source_day, sources and
publication_day. The day field uses UTC dates for source_day and Tehran date for
publication_day. Unit is count or percent; a count has no denominator. Null
values represent unknown or undefined quantities. Public allowlisted source
labels are the only source-specific dimensions; no raw review IDs, applicant
details, job titles, URLs, employer names or private destination IDs are emitted.

The CSV is tidy aggregate rows with the same columns and blank cells for nulls;
it omits the top-level reporting-window/scope metadata, so keep the matching
JSON as context while importing the CSV in Power BI. Set numerator/denominator
to nullable whole numbers and value to nullable decimal. Filter by group before
visualizing rather than summing unlike metrics; percentages are already 0–100,
not fractions and not additive. Prefer a single group's metric series over
combining source_week, source_day and sources (which overlap). No actual Power
BI deployment, live feed or production dashboard is part of this checkpoint.

Tests use synthetic records only. Use the existing source coverage tool and
the real private publication report for evidence; do not commit real output.
