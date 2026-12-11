# ISE-558 Deliverable 3 — Consulting Firm Data Warehouse (dbt ELT Pipeline)

Team: Xicheng Lu · Dingxin Tao · Qinyi Wang · Hanfei Hu

Sequential ELT pipeline that loads **twelve monthly SQLite snapshots** (Jan–Dec 2025) of a consulting
firm's operational database into a Snowflake data warehouse built with **dbt**, implementing the
design from Deliverable 2 (updated for the actual source schema), incremental monthly processing,
and Slowly Changing Dimensions on `dim_consultant`.

## What it does

- **RAW** — each month's cumulative snapshot is loaded partitioned by `extract_month` (idempotent re-loads)
- **STAGING** — 12 dbt views standardizing every source table
- **SNAPSHOTS** — `check`-strategy snapshots: consultant (business_unit_id), project (status), deliverable (status)
- **MARTS** — 7 conformed dimensions + 6 incremental fact tables across the Delivery / HR / Finance DataMarts
- **SCD Type 2** on consultant business unit (Gary Fisher's Energy→Retail transfer, effective 2025-06-01)
- **SCD Type 1** on consultant email (Jessica Pope's change, effective 2025-10-01)
- **Validation** — one business report per DataMart reproduced independently against the SQLite source and
  against the warehouse (135 / 55 / 38 rows, zero mismatches)
- **Repeatability** — February is processed twice: no duplicate facts, no spurious dimension versions

## Repository layout

```
elt/                    pipeline code
  consulting_elt/       dbt project (models / snapshots / tests)
  loader_sf.py          SQLite -> Snowflake RAW loader
  run_pipeline_sf.py    12-month sequential runner (FEB processed twice)
  validate_sf.py        source-vs-warehouse business report validation
  loader.py ...         DuckDB development variants (identical logic)
  evidence_sf/          run evidence: monthly dbt logs, SCD before/after, validations
Deliverable3_Colab.ipynb  self-contained Colab notebook (embeds all files, runs end-to-end)
Deliverable3_Report.pdf   submission report
```

## Running

See `elt/README.md`, or open `Deliverable3_Colab.ipynb` in Google Colab: upload the twelve
`consulting_*.db` snapshots to a Drive folder, enter Snowflake credentials when prompted, and
"Run all" executes the full pipeline with evidence capture.

Business rules (documented derivations): TIME_AND_MATERIALS revenue = hours × billing_rate(project, title);
FIXED_PRICE revenue = fixed_price_amount × planned-hours-weighted completion; labor cost =
hours × annual_salary / 2080; changes first observed in a snapshot are effective on the 1st of that month.
