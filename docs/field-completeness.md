# Editorial field completeness (B18 / H05)

This offline report is separate from the weighted card transparency score
and from source-review or publication KPI denominators. It counts disclosure
within a supplied batch, using the existing v1 `EditorialRecord` structural
validator and its known-value heuristic. It does not inspect original links,
decide eligibility, assess employer quality, infer a salary, or certify truth,
freshness, legal permission, distinct vacancies, or publication.

Use only a private JSON list in the normal editorial batch format. The file is
bounded to 128 KiB and at most ten observations. Duplicate JSON object keys,
malformed JSON, invalid root types and oversize inputs fail the report, rather
than hiding ambiguity. A structurally invalid row is counted once in a
separate population count, not in field denominators. There are no raw field
values, URLs, contacts, source keys, job IDs or input paths in the output.
Explicitly reported placeholders count separately from omitted fields.
List fields with at least one known value count as declared, consistent with the
existing known-value heuristic. A vague salary string may be declared without
containing a numerical salary; `توافقی` is an unknown placeholder under v1.
Identity is already required by the structural validator; the eight optional
disclosure fields do not include contact or routing metadata.

The denominator for each field is the number of structurally valid supplied
observations, not the original review population and not the number of distinct
vacancies. `unknown = omitted + unknown_placeholder`; 
`declared + unknown = denominator`. Declared fraction is in 0–1 or JSON
`null` if no structurally valid observations. Records with all target fields
declared are the complement of valid records with at least one unknown.
Repeated observations are counted as supplied: no deduplication inference.
An invalid record must not be interpreted as a known missing field.
The report only describes this supplied batch; today's count cannot establish
a market trend.

Run from repository root in PowerShell, with a private input outside shared
Git folders:

```powershell
python -m tools.field_completeness --batch "$env:LOCALAPPDATA\IranJobAggregator\candidates.json"
```

The command prints the aggregate JSON only; there are no output files or
database writes. Keep actual inputs and outputs private. Use synthetic data
for public examples. A valid output doesn't replace six independent editorial
checks, history review, or the existing PR and journal protections.
