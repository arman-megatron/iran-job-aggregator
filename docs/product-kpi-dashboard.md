# Offline product KPI dashboard (G02 / H16)

A local, responsive Persian RTL prototype consuming the count-only JSON
contract of [product-kpis.md](product-kpis.md). Open
`examples/product-kpi-dashboard.html` in a current desktop or mobile browser
and select one locally generated JSON report. The initial screen intentionally
contains no synthetic counts. The page has no external assets, server, remote
requests, credentials, database access, message sending or administrative
write actions. Use the actual operator's authorized reports privately.

Example from the repository root in PowerShell, with private paths substituted:

```powershell
python -m tools.product_kpis --start 2026-12-23 --reviews data\source-review-week.json |
    Out-File -Encoding utf8 data\product-kpis.json
Start-Process .\examples\product-kpi-dashboard.html
```

If an independently validated count-only publication report exists, include
`--publication <private publication report path>` when generating the JSON.
CSV is for BI import, not for this page.

The page checks the schema version, exact expected keys and row identities,
fixed source/metric allowlists, UTC date window, numeric values and rate
arithmetic, basic day/weekly counts, and independent publication metadata.
Invalid or oversized (over 1 MiB) input clears visible data. Rendering uses
text nodes; no raw HTML from the input. This is format and basic consistency
validation, not authentication, source verification or full report
reconciliation. It does not interpret unknown values as zero. A missing
publication report remains unknown; journal counts are shown independently
from the UTC source window, without a source-to-send ratio. The full audit
table preserves numerators, denominators and units.

The design includes:
- review and verification KPI cards with a seven-day observation chart;
- per-source counts and separate status counts, including blocked and unchecked;
- publication scope/day, confirmed and unresolved journal counts;
- rejection-rate and deliberately unknown completeness/uniqueness metrics;
- a scrollable audit table for small screens and a local clear action.

This is an offline analytics and management UI foundation, not a deployed
admin dashboard, API, Power BI deployment or proof of continuous production
coverage. Authentication, role-based access, live monitoring, source
authorization and operator write actions remain separate future work.
