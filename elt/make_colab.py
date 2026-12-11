"""Generate the self-contained Colab notebook (Deliverable3_Colab.ipynb) from
the dbt project files on disk, so the notebook always mirrors the repo."""
import json
from pathlib import Path

ELT = Path(__file__).resolve().parent
PROJECT = ELT / "consulting_elt"
OUT = Path(r"D:\26fall homework\558\group work\3\Deliverable3_Colab.ipynb")

PROJECT_FILES = [
    "dbt_project.yml",
    "macros/generate_schema_name.sql",
    "models/staging/sources.yml",
    "models/staging/stg_business_unit.sql",
    "models/staging/stg_title.sql",
    "models/staging/stg_consultant.sql",
    "models/staging/stg_consultant_title_history.sql",
    "models/staging/stg_project.sql",
    "models/staging/stg_deliverable.sql",
    "models/staging/stg_deliverable_plan_hours.sql",
    "models/staging/stg_billing_rate.sql",
    "models/staging/stg_consultant_deliverable_hours.sql",
    "models/staging/stg_expense.sql",
    "models/staging/stg_client_review.sql",
    "models/staging/stg_deliverable_qa_review.sql",
    "snapshots/snap_consultant.sql",
    "snapshots/snap_project.sql",
    "snapshots/snap_deliverable.sql",
    "models/marts/dim_date.sql",
    "models/marts/dim_month.sql",
    "models/marts/dim_business_unit.sql",
    "models/marts/dim_title.sql",
    "models/marts/dim_consultant.sql",
    "models/marts/dim_project.sql",
    "models/marts/dim_deliverable.sql",
    "models/marts/fact_deliverable_progress_monthly.sql",
    "models/marts/fact_expense.sql",
    "models/marts/fact_consultant_hours_monthly.sql",
    "models/marts/fact_workforce_monthly.sql",
    "models/marts/fact_project_financials_monthly.sql",
    "models/marts/fact_unit_monthly.sql",
    "models/marts/marts_schema.yml",
    "tests/one_current_row_per_consultant.sql",
    "tests/consultant_versions_non_overlapping.sql",
]
PY_FILES = ["loader_sf.py", "run_pipeline_sf.py", "validate_sf.py"]

files = {}
for rel in PROJECT_FILES:
    files[f"consulting_elt/{rel}"] = (PROJECT / rel).read_text(encoding="utf-8")
files["profiles.yml"] = (ELT / "profiles.yml").read_text(encoding="utf-8")
for rel in PY_FILES:
    files[rel] = (ELT / rel).read_text(encoding="utf-8")


def md(source):
    return {"cell_type": "markdown", "metadata": {}, "source": source}


def code(source):
    return {"cell_type": "code", "metadata": {}, "execution_count": None,
            "outputs": [], "source": source}


cells = [
    md("""# ISE-558 Deliverable 3 — Consulting Firm Data Warehouse ELT Pipeline
**dbt + Snowflake | Sequential processing of twelve 2025 monthly SQLite snapshots**

Team: Xicheng Lu, Dingxin Tao, Qinyi Wang, Hanfei Hu

This notebook implements the full ELT pipeline:

1. **RAW** — each month's cumulative SQLite snapshot is loaded into `CONSULTING_DW.RAW` tagged with `extract_month` / `extract_date` (Python / Snowflake connector).
2. **STAGING** — dbt views that standardize and type-cast every source table.
3. **SNAPSHOTS** — dbt snapshots with the `check` strategy: `snap_consultant` tracks `business_unit_id` (SCD Type 2), `snap_project` / `snap_deliverable` track `status`.
4. **MARTS** — conformed dimensions (incl. `dim_consultant` with SCD Type 2 on business unit and SCD Type 1 on email) and six incremental fact tables covering the Delivery, HR and Finance DataMarts.

The twelve snapshots are processed sequentially (JAN initial load, FEB–DEC incremental). FEB is deliberately processed **twice** to demonstrate repeatability. After the load, each DataMart's business report is validated against the operational source, and both SCD changes (Gary Fisher's unit transfer, Jessica Pope's email change) are demonstrated before/after.
"""),
    md("## 1 · Environment setup"),
    code("!pip install -q dbt-core dbt-snowflake snowflake-connector-python pandas"),
    md("""## 2 · Monthly source snapshots (Google Drive)

Upload the twelve `consulting_JAN.db` … `consulting_DEC.db` files to a folder in your Google Drive and set `DRIVE_FOLDER` below, or use the upload fallback."""),
    code("""from google.colab import drive
drive.mount('/content/drive')

import glob, os, shutil

DRIVE_FOLDER = '/content/drive/MyDrive/consulting'   # <-- folder holding the 12 .db files
candidates = sorted(glob.glob(os.path.join(DRIVE_FOLDER, 'consulting_*.db')))
assert len(candidates) == 12, f'expected 12 snapshots, found {len(candidates)}: {candidates}'
DATA_DIR = DRIVE_FOLDER
print('\\n'.join(os.path.basename(p) for p in candidates))"""),
    md("## 3 · Project files\n\nThe complete dbt project plus the loader / runner / validation scripts are written from the embedded files (mirrored 1:1 from the team repository)."),
    code(f"""import os, sys, pathlib
FILES = {json.dumps(files, indent=1)}
for path, content in FILES.items():
    p = pathlib.Path('/content/elt') / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding='utf-8')
os.chdir('/content/elt')
sys.path.insert(0, '/content/elt')
print(len(FILES), 'files written')"""),
    md("## 4 · Snowflake connection\n\nCredentials are entered interactively (getpass) and exported for dbt via environment variables."),
    code("""import os, getpass
os.environ['SF_ACCOUNT']    = input('Snowflake account identifier: ').strip()
os.environ['SF_USER']       = input('Snowflake user: ').strip()
os.environ['SF_PASSWORD']   = getpass.getpass('Snowflake password: ')
os.environ['SF_ROLE']       = os.environ.get('SF_ROLE', 'ACCOUNTADMIN')
os.environ['SF_WAREHOUSE']  = os.environ.get('SF_WAREHOUSE', 'COMPUTE_WH')
os.environ['SF_DATABASE']   = 'CONSULTING_DW'

import loader_sf
con = loader_sf.connect()
cur = con.cursor()
cur.execute('SELECT CURRENT_USER(), CURRENT_ACCOUNT(), CURRENT_WAREHOUSE(), CURRENT_ROLE()')
print(cur.fetchall())
cur.close()"""),
    md("## 5 · Monthly ELT loop\n\nInitial load (JAN) + incremental processing (FEB–DEC), with FEB re-processed to demonstrate repeatability. Evidence is captured during the loop, immediately after the months that matter for the SCD demonstrations."),
    code("""import os
os.environ['ELT_DATA_DIR'] = DATA_DIR
os.environ['ELT_EVID_DIR'] = '/content/elt/evidence_sf'

%run run_pipeline_sf.py --fresh"""),
    md("## 6 · SCD demonstration (extra credit)\n\n`dim_consultant` for the two demo consultants, captured **during** the monthly loop:\n\n- **SCD Type 2** — Gary Fisher (id 23): `business_unit_id` 1004→1001, first observed in the JUN snapshot → effective 2025-06-01. The MAY capture shows one current row; the JUN capture shows the expired previous version plus a new version with a new surrogate key; SEP shows no further versions.\n- **SCD Type 1** — Jessica Pope (id 24): email change first observed in the OCT snapshot. The OCT capture shows the email updated **in place** — still exactly one row / one version."),
    code("""import pandas as pd, glob
for f in sorted(glob.glob('/content/elt/evidence_sf/dim_consultant_after_*.csv')):
    print('\\n===', f.split('/')[-1], '===')
    display(pd.read_csv(f))"""),
    code("""# Exactly one current row per consultant + non-overlapping version windows (dbt tests also assert this)
cur = con.cursor()
for label, sql in [
    ('versions per consultant (only >1 shown)', '''SELECT CONSULTANT_ID, COUNT(*) N FROM MARTS.DIM_CONSULTANT
        GROUP BY 1 HAVING COUNT(*) > 1'''),
    ('current-row check', '''SELECT CONSULTANT_ID, SUM(IS_CURRENT) N FROM MARTS.DIM_CONSULTANT
        GROUP BY 1 HAVING SUM(IS_CURRENT) <> 1'''),
]:
    cur.execute(sql)
    print(label, '->', cur.fetchall())
cur.close()"""),
    md("""## 7 · Historical labor attribution (SCD Type 2 in action)

Monthly labor hours by the consultant's business unit **at the time the work was performed**. Gary Fisher's Feb–May hours belong to Energy (1004); from June they belong to Retail (1001)."""),
    code("""cur = con.cursor()
cur.execute('''
SELECT F.WORK_MONTH_START, F.CONSULTANT_BUSINESS_UNIT_AT_WORK AS BUSINESS_UNIT_ID,
       ROUND(SUM(F.ACTUAL_HOURS), 2) AS HOURS
FROM MARTS.FACT_CONSULTANT_HOURS_MONTHLY F
JOIN MARTS.DIM_CONSULTANT D ON D.CONSULTANT_SK = F.CONSULTANT_SK
WHERE F.CONSULTANT_ID = 23
GROUP BY 1, 2 ORDER BY 1''')
import pandas as pd
display(pd.DataFrame(cur.fetchall(), columns=['work_month', 'business_unit_id', 'hours']))
cur.close()"""),
    md("## 8 · Business-report validation (source vs data warehouse)\n\nOne report per DataMart, computed independently against the operational SQLite snapshots and against the Snowflake marts:"),
    code("""%run /content/elt/validate_sf.py"""),
    md("""## 9 · Final warehouse overview"""),
    code("""cur = con.cursor()
cur.execute('''
SELECT TABLE_SCHEMA, TABLE_NAME, ROW_COUNT
FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA IN ('RAW','SNAPSHOTS','MARTS','STAGING') AND TABLE_CATALOG = 'CONSULTING_DW'
ORDER BY TABLE_SCHEMA, TABLE_NAME''')
display(pd.DataFrame(cur.fetchall(), columns=['schema', 'table', 'rows']))
cur.close(); con.close()"""),
    md("""## Result summary

- Twelve monthly snapshots processed sequentially (JAN initial load, FEB–DEC incremental; FEB twice for repeatability — no duplicate facts, no spurious dimension versions).
- Three DataMart business reports validated against the operational source with **zero mismatches**.
- SCD Type 2 (business unit) and SCD Type 1 (email) demonstrated before/after with correct effective dates and exactly one current row per consultant.
- Historical labor hours correctly attributed to the consultant's business unit at the time work was performed."""),
]

nb = {
    "nbformat": 4,
    "nbformat_minor": 5,
    "metadata": {
        "colab": {"provenance": [], "name": "ISE-558 Deliverable 3 — ELT Pipeline"},
        "kernelspec": {"name": "python3", "display_name": "Python 3"},
        "language_info": {"name": "python"},
    },
    "cells": cells,
}
OUT.write_text(json.dumps(nb, indent=1, ensure_ascii=False), encoding="utf-8")
print("notebook written:", OUT, f"({len(cells)} cells)")
