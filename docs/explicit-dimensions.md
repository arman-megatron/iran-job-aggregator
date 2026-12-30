# Explicit card dimensions (B11–B14, offline review)

This bounded tool helps an editor reuse explicitly supplied information in a
private v1 candidate batch. It produces suggestions for manual review and does
not change the input, enrich the live database, change the public card, filter
out vacancies, or authorize publication. A missing optional dimension is **not**
a reason to reject a listing. It never certifies that a supplied claim is true,
current, or employer-approved; the original direct source and manual review
remain mandatory.

Use the existing editorial JSON list, not scraped text or arbitrary new fields.
The CLI reuses the bounded 128 KiB / ten-record input and duplicate-key checking
from the field-completeness tool. It validates each row using `EditorialRecord`.
A structurally invalid row is flagged separately, never counted as an unknown
valid role. Output identifiers are 1-based positions within that supplied batch;
no links, titles, employer names, raw skill items, private contact values or
source IDs are emitted. Keep actual inputs and results private. Output does not
attest to uniqueness or historical deduplication.

```powershell
python -m tools.explicit_dimensions --batch "$env:LOCALAPPDATA\IranJobAggregator\candidates.json"
python -m unittest discover -s tests -p test_explicit_dimensions.py -v
```

## Fixed mapping and safe interpretation

| Dimension | Scope of suggestion | Limits |
| --- | --- | --- |
| B11 seniority | One explicit junior, mid, senior or intern marker at a role-title edge | Never infer from years, education, employer, ordinary role titles, or management keywords; interior, alternative and negated markers are ambiguous. A degree/grade phrase is not a level. |
| B12 skills | Exact whole items from the existing pipe-separated skills list, mapped to a limited non-identifying technology vocabulary | No parsing arbitrary prose, synonyms outside the vocabulary, skill levels, required/preferred distinctions, or person details. Unmapped items are not missing skills. |
| B13 cooperation | Workload (full_time or part_time) and engagement (employment, internship, project, contractor) as independent dimensions | Explicit workload does not imply engagement. Contract wording such as `قراردادی` alone is not interpreted as independent contracting. |
| B14 attendance | Explicit onsite, remote or hybrid from declared work | No inference from a city, absence of location, employer, or cooperation type. Multiple modes are ambiguous, not automatically hybrid. |

Work is recognized only when the entire normalized text can be segmented into
fixed aliases. Persian spacing variants and common explicit separators are
recognized; unparsed qualifiers/prose/negation mark the statement ambiguous,
not falsely positive. If all tokens are recognized but one dimension has
multiple labels, only that dimension is ambiguous. An unannounced dimension
remains `unknown` and uses JSON `null`. A confirmed optional dimension
can coexist with unknown dimensions, e.g. `تمام وقت` gives a workload without
an attendance or engagement designation. An editor can still manually review
and accurately represent a phrase unknown to this intentionally narrow mapper.

`seniority` and work dimensions return `declared` (explicit candidate label),
`unknown`, or `ambiguous`, with no label for the latter two. `skills` returns
`declared`, `partial` (some mapped and some unmapped/unknown), `unmapped`, or
`unknown`. It reports distinct recognized vocabulary labels and counts of
unmapped/unknown supplied items, without echoing any raw item. A declared
skill means only that an exact list item was supplied, not a proven requirement
or proficiency. The synthetic example `skills: "Python | SQL | unnamed custom
skill"` yields `python`, `sql`, and one unmapped item, not an invented third
skill. These labels align with the existing draft taxonomy where applicable;
additional taxonomy fields are not inferred.

This slice provides conservative local suggestions for B11–B14, not a completed
live classifier. Real performance and useful coverage remain unmeasured; review
50 distinct authorized vacancies with the existing independent calibration
protocol before relying on suggestions in production. No schema migration,
network access, publishing changes, relaxed eligibility, or new source is
introduced.
