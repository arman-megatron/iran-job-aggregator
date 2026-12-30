# Job taxonomy v1 — B15 (offline design)

## Purpose

Make verified vacancies easier to filter, group and eventually analyze. This is
a draft label system, not an automatic production classifier. The model uses a
single primary job family, a role within that family, and independent
dimensions for seniority, industry, city, work mode, engagement and workload.
No existing job row, card, database schema or publishing flow is modified.

Use only facts in the actual approved vacancy. Primary responsibilities take
precedence over the employer's sector and job title when the title is vague.
For example, a BI analyst at a manufacturing company belongs to data_analytics;
the employer industry can separately be manufacturing. Do not infer city from
headquarters, remote status from a location omission, seniority from years of
experience alone, or contract details from salary.

## Initial role hierarchy

The versioned enum in tools/taxonomy_review.py is the source of allowed values.
Reviewers may use role unknown when the family is clear and the subtype is not.

| Family | Example roles |
| --- | --- |
| engineering_it | software, infrastructure, security, qa |
| data_analytics | data_analysis, bi, data_engineering, data_science |
| product_design | product_management, ux_ui, product_research |
| sales_business | sales, business_development, account_management, customer_success |
| marketing_media | digital_marketing, brand, content, graphic_design, video |
| finance | accounting, audit, financial_analysis, banking |
| operations_supply | operations, logistics, procurement, inventory |
| manufacturing_engineering | mechanical, electrical, civil, industrial, production |
| hr_admin | hr, administration, office_support |
| customer_service | customer_support, service_desk |
| health_education | healthcare, teaching, training |
| legal_compliance | legal, compliance |
| skilled_services | installation, maintenance, hospitality, retail_service |
| other | clear role outside this draft |
| unknown | primary responsibilities too ambiguous |

The taxonomy is provisional. For example, healthcare and education may need
separate families if agreement or practical search filters show the need.
Business development and product management are distinguished by primary
responsibilities. Customer success (account adoption/retention) differs from
customer support (request/problem resolution). Document disagreements rather
than force a classification.

| Dimension | Values or rule |
| --- | --- |
| seniority | intern, junior, mid, senior, lead, manager, executive, unknown |
| industry | employer sector enum in the tool; unknown if unannounced/unclear |
| city | One canonical Persian city name (e.g. تهران), or unknown |
| work_mode | onsite, remote, hybrid, unknown |
| engagement | employment, internship, project, contractor, other, unknown |
| workload | full_time, part_time, unknown |

Workload is distinct from engagement: a full-time internship can be labeled
internship and full_time. Contract does not imply onsite work. Multiple or
unclear cities are unknown in this first version; retain the raw announcement
in its existing source and do not collapse multi-city roles into one invented
city. The parser normalizes common Arabic/Persian characters and whitespace,
but does not prove that a supplied name is a real city.

Unknown is a deliberate response based on evidence; null is an incomplete
label, rejected by the comparison tool. Other means a known but unmapped
family or engagement, not lack of evidence.

## Calibration protocol

1. Select at least 50 distinct, already reviewed vacancies spanning different
   families, locations, work modes, source types and information completeness.
   Use authorized history, preserving actual source evidence privately. If the
   volume is insufficient, continue collecting normally; never invent real
   vacancies to reach the sample target.
2. Assign opaque IDs J001–J050 and maintain the common evidence packets outside
   Git. Remove unnecessary contact information, channel IDs and personal data.
3. Two reviewers label independently, without seeing the other's answers.
   Generate blank files in a private local directory. Each blank null must be
   replaced by a supported label or deliberately unknown. City syntax is
   validated; employer/role/date facts still require human review.

   ```powershell
   New-Item -ItemType Directory -Force data | Out-Null
   python -m tools.taxonomy_review template --count 50 --output data\reviewer-a.json
   python -m tools.taxonomy_review template --count 50 --output data\reviewer-b.json
   python -m tools.taxonomy_review compare --first data\reviewer-a.json --second data\reviewer-b.json
   ```

4. Report exact agreement for every dimension, separately report the unknown
   counts for both reviewers, and adjudicate each disagreement against the
   original evidence. Agreement can be inflated by shared unknown labels;
   do not interpret it as classification accuracy. The report cannot establish
   that the reviewers are independent or that source evidence is genuine.
   Agree on evaluation criteria and revise the taxonomy before any production
   release. Save the private calibration evidence; no personal or source
   content is needed in the public report.
5. Freeze a reviewed taxonomy version, then evaluate an offline classifier
   on held-out reviewed examples. Apply the F05/F06 production backup and
   recovery gate before persisting new dimensions or migrating the schema.

## Synthetic illustration (not calibration data)

A fictional vacancy with duties building Power BI dashboards and analyzing
monthly performance in a factory, with stated full-time onsite work in Tehran
and no stated seniority, could receive:

```json
{
  "family": "data_analytics",
  "role": "bi",
  "seniority": "unknown",
  "industry": "manufacturing",
  "city": "تهران",
  "work_mode": "onsite",
  "engagement": "unknown",
  "workload": "full_time"
}
```

No real 50-item annotation exercise or actual classification performance has
been measured yet. The unit tests are synthetic. A sample count at or above 50
and even complete reviewer agreement do not grant publication approval. The
tool is intentionally disconnected from the production pipeline.

Offline tests:

```powershell
python -m unittest discover -s tests -p test_taxonomy_review.py -v
```
