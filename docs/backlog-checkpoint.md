# Backlog checkpoint · 2027-01-01

Baseline: the 206 unique IDs in the PR43 mind map, the technical defense
guide, [sprint acceptance criteria](roadmap-sprints-6-10.md) and main through
PR46. The separate paced report PR47 is not a dependency. Count IDs once
even when several sprints share them. Priorities are not completion flags.
This is a conservative planning estimate, not signed acceptance.

| Scope | P1 open | P2 open | P3 open | Open | Baseline delivered | Parked | Removed |
|---|---:|---:|---:|---:|---:|---:|---:|
| A–F product decisions | 42 | 43 | 7 | 92 | 10 | 8 | 1 |
| G–L planning suggestions | 3 | 37 | 47 | 87 | 6 | 2 | 0 |
| Total | 45 | 80 | 54 | 179 | 16 | 10 | 1 |

A delivered baseline means a usable first version for the named task.
Recurring checks, partial implementations, drafts awaiting approval, and
items without sufficient evidence remain open. No activation of G–L is implied.

## Delivered baseline evidence

- B01, B09: [versioned record and expiry handling](editorial-quality.md)
  for declared dates and UTC review validity. Undisclosed closure is a live check.
- D02, D21: [mobile layout and hierarchy](card-preview.md) and card render tests.
- D15, I02: [canonical name and factual value proposition](channel-content-kit.md).
- E12: [offline card preview](card-preview.md).
- F01, F02, F04, F08: [scheduled watchdog, Actions warnings/failures and
  permission preflight](ops-health.md). Notification settings are user-specific.
- H01: [KPI definitions](product-kpis.md).
- L03, L04, L05: [flow, ERD and field dictionary](architecture-and-data.md).
- L16: interview question bank in the separate technical defense guide, section 12.

## ID inventory

- **P1 open (45)** A01, A02, A03, A04, A05, B02, B04, B10, B11, B12, B13, B14, B17, C01, C02, C05, C09, C11, C12, C14, D03, D11, D12, D13, D16, D17, D18, E01, E02, E04, E07, E08, E09, E10, E13, E14, E15, F03, F05, F06, F07, F09, H02, I03, I09
- **P2 open (80)** A06, A07, A08, A09, A10, A11, A12, A13, A14, A15, A16, A17, A19, A20, A21, B03, B06, B07, B08, B15, B16, B18, C04, C10, C13, C15, C16, D01, D05, D06, D07, D08, D09, D10, D14, D19, D20, D22, E03, E06, E11, E16, F10, G02, G03, G04, G05, G06, G08, G11, G12, G13, G15, H03, H04, H05, H06, H07, H08, H09, H10, H13, H16, H19, I01, I04, I07, I08, I10, I13, I14, I15, J15, K09, K10, L01, L02, L09, L10, L11
- **P3 open (54)** A18, A22, A23, B05, B20, B22, D04, G01, G07, G09, G10, G14, H11, H12, H14, H15, H17, H18, H20, I05, I06, I11, I12, J01, J02, J03, J04, J05, J06, J07, J08, J09, J10, J11, J14, J16, J17, K01, K02, K03, K04, K05, K06, K07, K08, K11, K12, L06, L07, L08, L12, L13, L14, L15
- **Parked (10)** B19, B23, B24, C03, C06, C07, C08, E05, J12, J13
- **Removed (1)** B21

## Current twenty work items

The mind map puts B15 in this sequence even though its baseline priority is 2.
Use the following exit checks. Operational evidence stays private.

| ID | Work and exit condition |
|---|---|
| A01 | Compare scheduled and push summaries by run. Confirm journal identity before attributing an individual delivery. |
| A03 | Match dated first-page links to original active vacancies. Keep contradictions on hold. |
| A04 | Check one rotated employer-post search. Hold unclear hiring identity or unverifiable dates. |
| A05 | Audit nine allowed previews. Track reader access failures separately from no verified jobs. |
| E13 | Run editorial review and source handoff. Require current record-bound checks and manual resolution. |
| B10 | Inspect original application and sharing actions. URL parsing alone is insufficient. |
| B02 | Compare source keys and possible reposts across history and legacy cards. Resolve ambiguous pairs privately. |
| A02 | Reconcile seven complete UTC days. With N reviews the ceilings are 12N direct attempts and 3N selections. Use observed N. |
| E14 | Separate push steps from snapshots. Reconcile attempts, receipts, duplicates and unresolved outcomes by UTC cohort. |
| E02 | Verify consecutive send gaps and scheduled behavior separately. No replay. |
| B17 | Exclude labelled placeholders from disclosure counts. Validate on at least 50 real examples before adopting a threshold. |
| B15 | Freeze a deduplicated cohort and obtain independent labels and adjudication. |
| F05 | Obtain a fresh sealed export and independent reference from a quiesced source. Verify private retention and repeatable backup. |
| F06 | Run tools.restore_check against both captures. Verify exact rows, schema, freshness and destination journal. |
| E10 | Exercise persisted pause and restart locally. Require approved stop drill before live migration. |
| E01 | Test concurrent claims, gap, restart and expiry. Require F06, E10 and E13 before live cutover. |
| E08 | Persist simulated quarantine reasons across restarts. Reconcile exact claims with distinct positive receipts only. |
| E07 | Keep retries disabled for all unresolved claims. Production retry decisions require durable triage and rate-limit policy. |
| E15 | Test Tehran window endpoints and local midnight. Require operator-selected windows. |
| E04 | Test a synthetic cap independently of windows and pacing. Require an evidence-based approved cap. |

## Offline procedures

From the repository root in PowerShell, use private files in a protected
location outside the checkout. Supply newest batches first. Freeze file and
row order before generating two independent label sheets.

```powershell
python -m tools.calibration_pool $newest $older
python -m tools.calibration_pool --blank-labels $newest $older
python -m unittest discover -s tests -p test_calibration_pool.py -v
python -m unittest discover -s tests -p test_queue_prototype.py -v
```

Positions are one-based [batch, row]. Keep the mapping private. The pool
deduplicates source keys and excludes both sides of possible reposts until
reviewed. A sample size alone proves neither representativeness nor agreement.
See [taxonomy](job-taxonomy.md) for reviewer instructions. Do not use the
score as a publication cutoff.

Use only fresh disposable rehearsal databases. The prototype now requires
control and quarantine tables. No migration of existing files is provided.
A pause stops new claims while allowing reconciliation of an earlier claim.
Resuming cannot clear an unresolved claim. A crash before classification stays
visible as unclassified. Rehearsal results are not permission to change release
policy. Keep the existing publisher as the sole live consumer.
