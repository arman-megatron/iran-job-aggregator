# Deterministic evidence extraction

This isolated C11 (fallback without AI) prototype provides an offline baseline
towards C01 (structured extraction) and C09 (output accuracy checks). It is not
connected to the production collector, editorial queue, storage or publisher.

Use local, manually obtained text from an authorized publicly shareable listing;
do not paste private candidate data. Work on one listing at a time. The tool
only recognizes explicitly allowlisted Persian and English labels before a
colon on a single line, preserving values (except outer whitespace). It does
not infer identity, employment conditions, location, dates, currency, lists or
hashtags from prose. Unknown lines are counted, not returned. Duplicate fields,
even identical duplicates, are withheld; empty and oversized fields are held.
The source SHA-256, 1-based line number and exact-value SHA-256 let the reviewer
verify the input version and trace accepted text.

Example synthetic source (UTF-8; save locally as `source.txt`):

```text
عنوان شغلی: تحلیلگر داده
شرکت: Example Ltd.
محل کار: تهران
حقوق: ۲۰ میلیون تومان
مهارت‌ها: SQL | Python
```

Optional `claims.json` contains proposed field text:

```json
{"title":"تحلیلگر داده","salary":"۳۰ میلیون تومان","location":"تهران"}
```

From the repository root in PowerShell:

```powershell
python tools/extract_evidence.py --source source.txt --claims claims.json
python -m unittest discover -s tests -p test_extract_evidence.py -v
```

The example marks title and location `exact_supported`, the changed salary
`unsupported_value`, and reports company and skills as unproposed source
fields. A claim absent in source is `missing_source_evidence`; a held field is
`ambiguous_source`; invalid claim values and unknown keys do not pass review.
Only exact string equality is evaluated. A correct paraphrase can fail.
Exact text can still be false, expired, suspicious or contradictory to context.

The CLI limits source and claim inputs to 64 KiB, the source to 200 lines,
and each extracted value to 800 characters. Contact/application-route labels
are omitted for manual review; obvious URL, email and common mobile-number
patterns in values are held. These patterns are not complete personal-data
detection; no tool output is automatically sanitized or suitable for
publication. Keep original input and local output private; never commit them.
Only synthetic examples and tests belong in the repository.

Every output explicitly requires manual review and denies production approval.
Actual listing access, employer/permission, open vacancy, verified publication
date, real application route, history and duplicate checks remain mandatory
under the editorial playbook. C01 and C09 are only partially addressed:
no unstructured prose inference, AI validation, source truth check, semantic
summary comparison, or calibrated model evaluation. C02 remains deferred.
No new dependency, API key, network call, database change or production schema
change. Rollback: remove these isolated files.
