# Seven-day source supply review (A02 / A19 / A20)

The editorial review is a bounded public discovery process, separate from the
publisher schedule. This offline report aggregates the recorded observations
over seven UTC calendar days without probing any external source. It keeps
blocked, search-only, unchecked and reviewed-without-verification distinct.

Use the actual completed source coverage records validated by
`tools.source_coverage`. Save these privately, including runs with zero verified
candidates. Wrap each raw record in an object using an opaque unique run ID
and the existing review object:

```json
[
  {
    "run_id": "review-001",
    "review": {
      "utc_date": "2026-12-29",
      "sources": {}
    }
  }
]
```

This illustration omits the required eleven source rows. Use the complete
review object in practice. Do not copy URLs, contacts, private IDs, or notes
into this report, and never reconstruct unknown results as zero. Multiple
review runs on the same UTC day are supported; reusing a run ID is rejected.
Assign the same ID to a repeated export of the same original review.

Example PowerShell invocation from the repository root:

```powershell
python -m tools.source_weekly --start 2026-12-29 --input data\source-review-week.json
```

Use a seven-day window ending on or before the current UTC day. The report
shows observed and missing dates, reviewed and verified candidate observations,
source status and rejection counts, and verification percent among directly
reviewed candidates where defined. Daily candidate counts are null on missing
dates and zero only when a recorded review has zero observations. Weekly
candidate totals are null if no records exist. Recorded dates can still have
unchecked sources. If the last date is the current UTC day, the report flags
that the day may still receive additional reviews. More than one review may observe the same
vacancy, so these counts do not prove unique supply or deliveries. The tool
returns null for unique vacancies and published count. Reconcile the actual
selected source IDs privately and use publication journal records or confirmed
workflow logs for delivery counts. Missing days, unavailable sources and
unobserved candidates must not be interpreted as zero vacancies.

The provisional target in the source playbook is three verified new vacancies
per day, not a posting quota or a commitment of 48 vacancies per day.
Assess observed coverage, the actual unique verified supply, and confirmed
daily publication count after seven days before changing the discovery cadence
or recommending a source expansion. No source authorization or automated
collection limit is changed by this offline tool.

Tests use synthetic records only:

```powershell
python -m unittest discover -s tests -p test_source_weekly.py -v
```

See also [MVP stability checkpoints](mvp-stability-checkpoint.md) for the later offline integration and outstanding production gates.
