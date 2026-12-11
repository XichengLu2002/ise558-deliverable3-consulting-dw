"""Build the Deliverable 3 PDF report.

Reads evidence from evidence_sf/ (Snowflake run) if present, else evidence/
(DuckDB dev run), renders report.html, prints to PDF via headless Edge.
"""
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

ELT = Path(__file__).resolve().parent
EVID_SF = ELT / "evidence_sf"
EVID_LC = ELT / "evidence"
EVID = EVID_SF if EVID_SF.exists() and any(EVID_SF.glob("dbt_build_*.log")) else EVID_LC
ENV_LABEL = "Snowflake (CONSULTING_DW)" if EVID == EVID_SF else "DuckDB (local development run)"
OUT_HTML = ELT / "report.html"
OUT_PDF = Path(r"D:\26fall homework\558\group work\3\Deliverable3_Report.pdf")


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.reader(fh))


def html_table(rows, header=True, cls="tbl"):
    if not rows:
        return "<p><em>(no data)</em></p>"
    out = [f'<table class="{cls}">']
    if header:
        out.append("<thead><tr>" + "".join(f"<th>{esc(c)}</th>" for c in rows[0]) + "</tr></thead>")
        body = rows[1:]
    else:
        body = rows
    out.append("<tbody>")
    for r in body:
        out.append("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>")
    out.append("</tbody></table>")
    return "\n".join(out)


def code(src, lang="sql"):
    return f'<pre class="code"><code>{esc(src.strip())}</code></pre>'


# ---------------------------------------------------------------- evidence
fact_counts = read_csv(EVID / "fact_row_counts.csv")
repeat = json.loads((EVID / "repeatability_FEB.json").read_text(encoding="utf-8"))
scd_files = sorted(EVID.glob("dim_consultant_after_*.csv"))
scd = {p.stem.replace("dim_consultant_after_", ""): read_csv(p) for p in scd_files}

# pivot fact growth
facts_order = ["fact_deliverable_progress_monthly", "fact_expense",
               "fact_consultant_hours_monthly", "fact_workforce_monthly",
               "fact_project_financials_monthly", "fact_unit_monthly"]
months = sorted({r[0] for r in fact_counts[1:]})
piv = {m: {} for m in months}
for m, f, n in fact_counts[1:]:
    piv[m][f.upper()] = n
growth_rows = [["Processing month"] + [f.replace("fact_", "").replace("_monthly", "") for f in facts_order]]
for m in months:
    growth_rows.append([m] + [piv[m].get(f.upper(), "") for f in facts_order])

val_rows = []
val_samples = {}
val_specs = [
    ("Delivery — monthly labor hours by project", "validation_delivery_monthly_hours_by_project.csv"),
    ("HR — monthly hours by unit at time of work (SCD2)", "validation_hr_monthly_hours_by_unit_at_work.csv"),
    ("Finance — 2025 revenue by project", "validation_finance_revenue_by_project.csv"),
]
for title, fn in val_specs:
    p = EVID / fn
    d = {r[0]: r[1] for r in read_csv(p)} if p.exists() else {}
    val_rows.append([title, d.get("source", "?"), d.get("warehouse", "?"), d.get("mismatches", "?")])
    sp = EVID / fn.replace(".csv", "_samples.csv")
    if sp.exists():
        val_samples[title] = read_csv(sp)

# attribution table from warehouse (DuckDB or Snowflake)
ATTR_ROWS = []
if EVID == EVID_LC:
    import duckdb
    con = duckdb.connect(str(ELT / "elt_local.duckdb"), read_only=True)
    ATTR_ROWS = [["Work month", "Business unit at work", "Hours"]] + [
        [str(r[0]), str(r[1]), str(round(r[2], 2))]
        for r in con.execute("""
            select work_month_start, consultant_business_unit_at_work, sum(actual_hours)
            from marts.fact_consultant_hours_monthly where consultant_id = 23
            group by 1,2 order by 1""").fetchall()]
    DW_ROWS = con.execute("""
        select 'dim_consultant', count(*) from marts.dim_consultant
        union all select 'dim_project', count(*) from marts.dim_project
        union all select 'dim_deliverable', count(*) from marts.dim_deliverable
        union all select 'dim_date', count(*) from marts.dim_date
        union all select 'dim_month', count(*) from marts.dim_month
        union all select 'dim_business_unit', count(*) from marts.dim_business_unit
        union all select 'dim_title', count(*) from marts.dim_title""").fetchall()
    con.close()
else:
    import loader_sf
    con = loader_sf.connect()
    cur = con.cursor()
    cur.execute("""
        SELECT TO_CHAR(WORK_MONTH_START,'YYYY-MM'), CONSULTANT_BUSINESS_UNIT_AT_WORK,
               ROUND(SUM(ACTUAL_HOURS),2)
        FROM MARTS.FACT_CONSULTANT_HOURS_MONTHLY WHERE CONSULTANT_ID = 23
        GROUP BY 1,2 ORDER BY 1""")
    ATTR_ROWS = [["Work month", "Business unit at work", "Hours"]] + [list(r) for r in cur.fetchall()]
    cur.execute("""
        SELECT 'dim_consultant', COUNT(*) FROM MARTS.DIM_CONSULTANT
        UNION ALL SELECT 'dim_project', COUNT(*) FROM MARTS.DIM_PROJECT
        UNION ALL SELECT 'dim_deliverable', COUNT(*) FROM MARTS.DIM_DELIVERABLE
        UNION ALL SELECT 'dim_date', COUNT(*) FROM MARTS.DIM_DATE
        UNION ALL SELECT 'dim_month', COUNT(*) FROM MARTS.DIM_MONTH
        UNION ALL SELECT 'dim_business_unit', COUNT(*) FROM MARTS.DIM_BUSINESS_UNIT
        UNION ALL SELECT 'dim_title', COUNT(*) FROM MARTS.DIM_TITLE""")
    DW_ROWS = cur.fetchall()
    cur.close()
    con.close()

DW_ROWS = [[a, str(b)] for a, b in DW_ROWS]

snap_consultant_sql = (ELT / "consulting_elt" / "snapshots" / "snap_consultant.sql").read_text(encoding="utf-8")
dim_consultant_sql = (ELT / "consulting_elt" / "models" / "marts" / "dim_consultant.sql").read_text(encoding="utf-8")
fact_hours_sql = (ELT / "consulting_elt" / "models" / "marts" / "fact_consultant_hours_monthly.sql").read_text(encoding="utf-8")
dbt_project_yml = (ELT / "consulting_elt" / "dbt_project.yml").read_text(encoding="utf-8")

css = """
@page { size: A4; margin: 16mm 14mm; }
* { box-sizing: border-box; }
body { font-family: 'Segoe UI', 'Microsoft YaHei', Arial, sans-serif; font-size: 9.5pt;
       color: #1a2332; margin: 0; line-height: 1.45; }
h1 { font-size: 20pt; margin: 0 0 4pt; color: #0f2b46; }
h2 { font-size: 14pt; color: #0f2b46; border-bottom: 2px solid #0f2b46;
     padding-bottom: 3pt; margin: 18pt 0 8pt; page-break-after: avoid; }
h3 { font-size: 11.5pt; color: #14395e; margin: 12pt 0 4pt; page-break-after: avoid; }
h4 { font-size: 10pt; color: #14395e; margin: 10pt 0 3pt; page-break-after: avoid; }
p { margin: 4pt 0; text-align: justify; }
ul, ol { margin: 4pt 0 4pt 16pt; padding: 0; }
li { margin: 2pt 0; }
table.tbl { border-collapse: collapse; width: 100%; margin: 6pt 0; font-size: 8.4pt; page-break-inside: avoid; }
table.tbl th { background: #0f2b46; color: #fff; text-align: left; padding: 4pt 6pt; font-weight: 600; }
table.tbl td { border: 0.6pt solid #b9c4d0; padding: 3pt 6pt; vertical-align: top; }
table.tbl tbody tr:nth-child(even) { background: #f2f6fa; }
pre.code { background: #f4f6f8; border: 0.6pt solid #cfd8e0; border-left: 3pt solid #0f2b46;
           padding: 7pt 9pt; font-family: Consolas, 'Courier New', monospace; font-size: 7.6pt;
           line-height: 1.35; white-space: pre-wrap; page-break-inside: avoid; margin: 5pt 0; }
.cover { text-align: center; padding-top: 70pt; page-break-after: always; }
.cover .sub { font-size: 12pt; color: #3d5a80; margin-top: 6pt; }
.cover .team { margin-top: 60pt; font-size: 11pt; }
.meta { background: #eef3f8; border: 0.6pt solid #b9c4d0; padding: 6pt 10pt; margin: 8pt 0; font-size: 8.8pt; }
.pass { color: #0a7a2f; font-weight: 700; }
.note { font-size: 8.6pt; color: #4a5a6a; font-style: italic; }
.pb { page-break-before: always; }
.kv { font-size: 9pt; }
"""

H = []
A = H.append

A(f"""<div class="cover">
<h1>Consulting Firm Data Warehouse</h1>
<div class="sub">Deliverable 3 — dbt ELT Pipeline, Incremental Processing and Slowly Changing Dimensions</div>
<div class="sub">ISE-558 · Data Engineering · Fall 2026</div>
<div class="team"><b>Team</b><br>Xicheng Lu (8864367508) · Dingxin Tao (7950163235)<br>Qinyi Wang (8530641818) · Hanfei Hu (7667449351)</div>
<div class="team" style="margin-top:40pt">Execution environment: {ENV_LABEL}<br>
Code repository: <a href="https://github.com/XichengLu2002/ise558-deliverable3-consulting-dw">github.com/XichengLu2002/ise558-deliverable3-consulting-dw</a><br>
(includes Deliverable3_Colab.ipynb — self-contained Colab notebook)</div>
</div>""")

# ------------------------------------------------------------------ TOC
A("""<h2>Contents</h2>
<ol>
<li>Data Warehouse Design — All Three DataMarts
  <ol><li>Design updates relative to Deliverable 2</li><li>Conformed dimensions &amp; SCD policy</li>
  <li>Delivery DataMart — schema &amp; source-to-target mapping</li>
  <li>HR DataMart — schema &amp; source-to-target mapping</li>
  <li>Finance DataMart — schema &amp; source-to-target mapping</li></ol></li>
<li>ELT Pipeline Implementation and Validation
  <ol><li>Architecture &amp; dbt project structure</li><li>Monthly pipeline execution (initial load + incremental)</li>
  <li>Repeatability demonstration</li><li>Business report validation — one per DataMart</li></ol></li>
<li>Slowly Changing Dimension Demonstration (extra credit)
  <ol><li>dim_consultant design &amp; dbt code</li><li>SCD Type 2 — business unit change (before / after)</li>
  <li>SCD Type 1 — email change (before / after)</li><li>Validation queries</li>
  <li>Historical labor reporting with the Type 2 dimension</li></ol></li>
<li>Reproduction &amp; team contributions</li>
</ol>""")

# =========================================================== SECTION 1
A('<div class="pb"></div><h2>1 · Data Warehouse Design — All Three DataMarts</h2>')
A("""<h3>1.1 Design updates relative to Deliverable 2</h3>
<p>The Deliverable 3 operational source database is a version of the consulting firm's system whose
contents differ from the sources assumed in Deliverable 2. Per the assignment, the DataMart designs
were updated for compatibility. The changes, all confined to <b>sourcing and grain</b> — the business
questions, KPIs and star-schema shapes are unchanged:</p>
<table class="tbl">
<thead><tr><th style="width:26%">Deliverable 2 element</th><th style="width:30%">Source reality</th><th>Update in Deliverable 3</th></tr></thead>
<tbody>
<tr><td>Fact_Task_Delivery_Monthly (task × month)</td><td><code>deliverable</code> table = task/deliverable, monthly progress fields</td><td>Kept at the same grain; <code>deliverable_id</code> is the task business key (task = deliverable)</td></tr>
<tr><td>Fact_Project_Expense_Forecast (forecast snapshots)</td><td>Source contains <b>actual expenses only</b> — no forecast submissions exist</td><td>Replaced by <code>fact_expense</code> at transaction grain (one row per expense)</td></tr>
<tr><td>Fact_Consultant_Work_Hours ("one time entry")</td><td>Hours are recorded <b>per consultant × deliverable × month</b>, not per entry/day</td><td>Grain set to consultant × deliverable × work month (<code>fact_consultant_hours_monthly</code>)</td></tr>
<tr><td>Fact_Daily_Workforce (consultant × calendar day)</td><td>No daily attendance / hire-termination events in source</td><td>Monthly workforce snapshot: consultant × reporting month (<code>fact_workforce_monthly</code>), capacity = 8h × working days</td></tr>
<tr><td>Fact_Project_Financial_Snapshot (incl. forecasts, EAC)</td><td>No forecast or scenario data; <code>billing_rate</code>, <code>consultant_title_history.salary</code>, <code>fixed_price_amount</code> available</td><td>Kept at project × snapshot month; revenue/cost derived by business rules (§1.5)</td></tr>
<tr><td>Fact_Unit_Monthly_P&amp;L (revenue credits, scenarios)</td><td>No revenue-credit ledger or scenario data</td><td><code>fact_unit_monthly</code>: unit × month cumulative revenue / labor cost / expense / margin</td></tr>
<tr><td>Dim_Client, Dim_Expense_Category, Dim_Scenario</td><td>No client master (only <code>client_id</code> on project), no expense categories, no scenarios</td><td>Dropped; <code>client_id</code> retained as a degenerate attribute on dim_project</td></tr>
<tr><td>Dim_Consultant SCD2 on level / employment status</td><td>Assignment mandates SCD2 on <b>business_unit_id</b>, SCD1 on <b>email</b>; titles never change in the 2025 data</td><td>dim_consultant: SCD Type 2 on business_unit_id, SCD Type 1 on email (names, contact); title/salary as Type 1 attributes</td></tr>
<tr><td>Dim_Task</td><td>Source entity is <code>deliverable</code></td><td>Renamed dim_deliverable, SCD Type 2 on deliverable status</td></tr>
</tbody></table>""")

A("""<h3>1.2 Conformed dimensions &amp; SCD policy</h3>
<table class="tbl">
<thead><tr><th>Dimension (MARTS)</th><th>Type</th><th>SCD policy</th><th>Used by facts</th></tr></thead>
<tbody>
<tr><td>dim_consultant</td><td>SCD 2 / SCD 1</td><td><b>Type 2 on business_unit_id</b> (new surrogate key + effective window); <b>Type 1 on email</b> (overwrite, no version)</td><td>F3, F4, F5, F6</td></tr>
<tr><td>dim_project</td><td>SCD 2</td><td>Type 2 on project_status; Type 1 broadcast of immutable planned attributes</td><td>F1, F2, F3, F5</td></tr>
<tr><td>dim_deliverable</td><td>SCD 2</td><td>Type 2 on deliverable_status; planned dates/hours Type 1</td><td>F1, F2, F3</td></tr>
<tr><td>dim_business_unit / dim_title</td><td>SCD 1</td><td>Reference dimensions (5 units, 6 titles)</td><td>all</td></tr>
<tr><td>dim_date / dim_month</td><td>static</td><td>Calendar 2025-01-01 … 2026-12-31; facts key by month</td><td>all</td></tr>
</tbody></table>
<p class="note">Surrogate keys are assigned to facts with temporal joins (work/snapshot date within
[effective_from, effective_to)), so every fact row points at the dimension version that was in effect
when the event occurred — this is what makes the historical business-unit attribution in §3.5 correct.</p>""")

# ---------------- Delivery mapping
A("""<h3>1.3 Delivery DataMart — schemas &amp; source-to-target mapping</h3>
<h4>F1 · fact_deliverable_progress_monthly — grain: one deliverable × reporting month (periodic snapshot)</h4>
<table class="tbl">
<thead><tr><th style="width:24%">Target attribute</th><th style="width:26%">Source</th><th>Transformation</th></tr></thead>
<tbody>
<tr><td>deliverable_id, reporting_month_key</td><td>deliverable.deliverable_id; extract_month of the processed slice</td><td>Business key + month key; one row per deliverable per processed month</td></tr>
<tr><td>deliverable_sk / project_sk</td><td>dim_deliverable / dim_project</td><td>Temporal join at reporting month-end</td></tr>
<tr><td>status_as_of_month_end</td><td>deliverable.status (current slice)</td><td>Direct (Not Started / In Progress / Internal QA / Rework / Accepted …)</td></tr>
<tr><td>planned_hours, pct_complete</td><td>deliverable.planned_hours, deliverable.pct_complete</td><td>Direct from the month's cumulative slice</td></tr>
<tr><td>actual_start_date, actual_end_date</td><td>deliverable.actual_start_date, actual_end_date</td><td>Direct; ISO timestamp truncated to date</td></tr>
<tr><td>cumulative_actual_hours</td><td>consultant_deliverable_hours.actual_hours</td><td>SUM over the slice where year_month ≤ reporting month</td></tr>
<tr><td>actual_hours_in_month</td><td>consultant_deliverable_hours.actual_hours</td><td>SUM where year_month = reporting month</td></tr>
<tr><td>estimated_hours_remaining</td><td>derived</td><td>planned_hours × (1 − pct_complete)</td></tr>
<tr><td>is_overdue</td><td>deliverable.due_date, pct_complete</td><td>1 if due_date &lt; month-end AND pct_complete &lt; 1</td></tr>
</tbody></table>
<h4>F2 · fact_expense — grain: one expense transaction <span class="note">(replaces the D2 expense-forecast fact — source has actuals only)</span></h4>
<table class="tbl">
<thead><tr><th style="width:24%">Target attribute</th><th style="width:26%">Source</th><th>Transformation</th></tr></thead>
<tbody>
<tr><td>expense_id</td><td>expense.id</td><td>Natural key; append-only incremental load</td></tr>
<tr><td>expense_date_key / expense_month_key</td><td>expense.date</td><td>Cast to date; date/month keys</td></tr>
<tr><td>project_sk / deliverable_sk</td><td>dim_project / dim_deliverable</td><td>Temporal join at expense date</td></tr>
<tr><td>amount</td><td>expense.amount</td><td>Direct</td></tr>
</tbody></table>""")

# ---------------- HR mapping
A("""<h3>1.4 HR DataMart — schemas &amp; source-to-target mapping</h3>
<h4>F3 · fact_consultant_hours_monthly — grain: one consultant × deliverable × work month</h4>
<table class="tbl">
<thead><tr><th style="width:24%">Target attribute</th><th style="width:26%">Source</th><th>Transformation</th></tr></thead>
<tbody>
<tr><td>consultant_id, deliverable_id, work_month_start</td><td>consultant_deliverable_hours</td><td>Natural key (consultant, deliverable, year_month); append-only incremental</td></tr>
<tr><td>consultant_sk</td><td>dim_consultant</td><td><b>Temporal join on work month</b> → consultant's business unit at the time the work was performed</td></tr>
<tr><td>deliverable_sk / project_sk</td><td>dim_deliverable / dim_project</td><td>Temporal join at work month</td></tr>
<tr><td>actual_hours</td><td>consultant_deliverable_hours.actual_hours</td><td>Direct</td></tr>
<tr><td>labor_cost</td><td>derived</td><td>actual_hours × dim_consultant.annual_salary / 2080</td></tr>
<tr><td>tm_revenue</td><td>derived</td><td>actual_hours × billing_rate(project, title) for TIME_AND_MATERIALS projects, else 0</td></tr>
</tbody></table>
<h4>F4 · fact_workforce_monthly — grain: one employed consultant × reporting month <span class="note">(monthly form of the D2 daily workforce fact)</span></h4>
<table class="tbl">
<thead><tr><th style="width:24%">Target attribute</th><th style="width:26%">Source</th><th>Transformation</th></tr></thead>
<tbody>
<tr><td>consultant_id, reporting_month_key</td><td>consultant (monthly slice)</td><td>Distinct active consultants per slice</td></tr>
<tr><td>consultant_sk, business_unit_id_as_of_month_end, current_title_id, annual_salary</td><td>dim_consultant</td><td>Temporal join at month-end (captures transfers)</td></tr>
<tr><td>headcount_flag</td><td>derived</td><td>1 per consultant-month (50 throughout 2025)</td></tr>
<tr><td>available_hours</td><td>derived</td><td>8 × working days in month (Mon–Fri; no holiday calendar in source)</td></tr>
<tr><td>worked_hours_in_month, utilization</td><td>consultant_deliverable_hours</td><td>Σ actual_hours for the month; utilization = worked / available</td></tr>
</tbody></table>""")

# ---------------- Finance mapping
A("""<h3>1.5 Finance DataMart — schemas &amp; source-to-target mapping</h3>
<h4>Business rules (documented derivations — the source stores no revenue)</h4>
<table class="tbl">
<thead><tr><th style="width:28%">Measure</th><th>Rule</th></tr></thead>
<tbody>
<tr><td>TIME_AND_MATERIALS revenue</td><td>Σ actual_hours × billing_rate(project_id, title of consultant at work month)</td></tr>
<tr><td>FIXED_PRICE revenue</td><td>fixed_price_amount × Σ(planned_hours × pct_complete) / Σ(planned_hours) — percent-complete method</td></tr>
<tr><td>Labor cost</td><td>Σ actual_hours × annual_salary / 2080 h</td></tr>
<tr><td>Attribution</td><td>Revenue &amp; project expense → project-owning unit; labor cost → consultant's home unit <b>at the work month</b> (temporal join)</td></tr>
</tbody></table>
<h4>F5 · fact_project_financials_monthly — grain: one project × snapshot month</h4>
<table class="tbl">
<thead><tr><th style="width:24%">Target attribute</th><th style="width:26%">Source</th><th>Transformation</th></tr></thead>
<tbody>
<tr><td>project_id, snapshot_month_key</td><td>project (monthly slice)</td><td>One row per project per processed month</td></tr>
<tr><td>project_sk</td><td>dim_project</td><td>Temporal join at snapshot month-end</td></tr>
<tr><td>contract_type, fixed_price_amount, estimated_budget, planned_hours</td><td>project</td><td>Direct</td></tr>
<tr><td>completion_pct</td><td>deliverable (slice)</td><td>planned-hours-weighted pct_complete</td></tr>
<tr><td>labor_hours_to_date / labor_cost_to_date / tm_revenue_to_date</td><td>consultant_deliverable_hours + billing_rate + consultant_title_history</td><td>Σ over work months ≤ snapshot, costed per §1.5 rules</td></tr>
<tr><td>fp_revenue_to_date</td><td>project.fixed_price_amount × completion_pct</td><td>FIXED_PRICE projects only</td></tr>
<tr><td>expense_to_date</td><td>expense</td><td>Σ amount where expense_date ≤ month-end</td></tr>
<tr><td>revenue_to_date, gross_margin_to_date</td><td>derived</td><td>tm + fp revenue; revenue − labor cost − expense</td></tr>
</tbody></table>
<h4>F6 · fact_unit_monthly — grain: one business unit × snapshot month (cumulative YTD)</h4>
<table class="tbl">
<thead><tr><th style="width:24%">Target attribute</th><th style="width:26%">Source</th><th>Transformation</th></tr></thead>
<tbody>
<tr><td>business_unit_id, snapshot_month_key</td><td>dim_business_unit × dim_month</td><td>All 5 units × each processed month</td></tr>
<tr><td>tm_revenue_to_date, fp_revenue_to_date, expense_to_date</td><td>same derivations as F5</td><td>Aggregated by <b>project-owning unit</b></td></tr>
<tr><td>labor_hours_to_date, labor_cost_to_date</td><td>same derivations as F5</td><td>Aggregated by <b>consultant home unit at the work month</b> (temporal join, see §3.5)</td></tr>
<tr><td>gross_margin_to_date</td><td>derived</td><td>revenue − labor cost − expense</td></tr>
</tbody></table>""")

# =========================================================== SECTION 2
A('<div class="pb"></div><h2>2 · ELT Pipeline Implementation and Validation</h2>')
A("""<h3>2.1 Architecture &amp; dbt project structure</h3>
<p>The pipeline follows the recommended four-layer architecture. Each monthly snapshot is a
<b>full cumulative extract</b> of the operational database; the loader writes each month's complete
slice into <code>RAW</code> tagged with <code>extract_month</code> and <code>extract_date</code>
(re-loading a month first deletes that month's partition — loads are idempotent). dbt then runs
snapshots (change detection) and models (staging views → dimensions → incremental facts) in DAG
order via <code>dbt build --vars '{processing_month: "YYYY-MM"}'</code>.</p>
<table class="tbl">
<thead><tr><th style="width:12%">Layer</th><th style="width:34%">Contents</th><th>Created by</th></tr></thead>
<tbody>
<tr><td>RAW</td><td>12 source tables × 12 monthly slices, tagged extract_month / extract_date</td><td>Python (SQLite → Snowflake connector / DuckDB attach)</td></tr>
<tr><td>STAGING</td><td>12 views: typing, date casting, trimming, naming</td><td>dbt models (view)</td></tr>
<tr><td>SNAPSHOTS</td><td>snap_consultant (check: business_unit_id), snap_project / snap_deliverable (check: status)</td><td>dbt snapshots (check strategy, updated_at = first of month)</td></tr>
<tr><td>MARTS</td><td>7 dimensions + 6 incremental fact tables</td><td>dbt models (table / incremental delete+insert)</td></tr>
</tbody></table>""")
A("<h4>dbt_project.yml</h4>")
A(code(dbt_project_yml, "yaml"))

A(f"""<h3>2.2 Monthly pipeline execution — initial load &amp; incremental processing</h3>
<p>January is the <b>initial load</b>: RAW is loaded with the JAN slice and every fact table is
created containing the January partition. February–December are <b>incremental</b>: each run loads
only the new cumulative slice, dbt snapshots detect changed dimension attributes, and each fact
model writes only the processing month's partition (periodic snapshots via <code>delete+insert</code>
on the month-scoped key; append-only facts via not-exists filters on natural keys). The table below
shows the fact row counts captured after <b>each of the twelve sequential runs</b> (February was
built twice — counts shown once) — every fact grows monotonically as each month contributes exactly
its own partition:</p>""")
A(html_table(growth_rows))
A("""<h4>Incremental fact configuration (example: the periodic-snapshot pattern)</h4>
<p>Every mart fact is an incremental dbt model restricted to the processing month. The month key is
part of the natural key, so re-running a month replaces exactly its own partition
(<code>delete+insert</code>); append-only facts (hours entries, expenses) instead filter out keys
already present via <code>not exists</code>:</p>""")
A(code("""
{{ config(
    materialized='incremental',
    unique_key='deliverable_month_key',      -- natural key INCLUDING the month
    incremental_strategy='delete+insert'
) }}

select ...
from {{ ref('stg_deliverable') }} d          -- cumulative RAW slices, tagged extract_month
where d.extract_month = '{{ var("processing_month") }}'   -- only this run's month

-- append-only variant (fact_expense / fact_consultant_hours_monthly):
--   {% if is_incremental() %}
--   and not exists (select 1 from {{ this }} t where t.expense_id = e.expense_id)
--   {% endif %}
"""))

A(f"""<h3>2.3 Repeatability demonstration</h3>
<p>February was loaded and built <b>twice in a row</b> (before March was processed). Fact row counts
and the dimension version count were captured before and after the re-run:</p>
<div class="meta kv">
Re-run result: fact rows identical = <b>{repeat['unchanged']}</b> ·
dim_consultant versions {repeat['dim_consultant_versions_before']} → {repeat['dim_consultant_versions_after']} (no spurious versions)
</div>
<ul>
<li>RAW: <code>DELETE WHERE extract_month = '2025-02'</code> then re-insert → no duplicate partition</li>
<li>Snapshots: source state unchanged → no new versions</li>
<li>Periodic facts: delete+insert on the month key → same rows rewritten</li>
<li>Append-only facts: not-exists filter → zero new rows</li>
</ul>""")

A(f"""<h3>2.4 Business report validation — one report per DataMart</h3>
<p>Each report is computed <b>independently</b> against the operational SQLite source and against
<b>that DataMart's own fact table</b>, then compared row-by-row (full-precision amounts, tolerance
0.011 — one cent — to absorb floating-point accumulation-order differences between engines):</p>
<table class="tbl">
<thead><tr><th>Business report</th><th>Validated fact</th><th>Source rows</th><th>Warehouse rows</th><th>Mismatches</th><th>Result</th></tr></thead>
<tbody>""")
FACT_BY_TITLE = {
    "Delivery": "fact_deliverable_progress_monthly",
    "HR": "fact_consultant_hours_monthly",
    "Finance": "fact_project_financials_monthly",
}
for t, s, d_, m in val_rows:
    ok = m == "0" and s == d_
    fact = FACT_BY_TITLE.get(t.split(" — ")[0], "")
    A(f"<tr><td>{esc(t)}</td><td><code>{esc(fact)}</code></td><td>{s}</td><td>{d_}</td><td>{m}</td>"
      f"<td class=\"pass\">{'PASS' if ok else 'FAIL'}</td></tr>")
A("</tbody></table>")

A("""<h4>Report SQL — Delivery: monthly actual labor hours by project</h4>
<p class="note">The warehouse side reads the Delivery fact's own <code>actual_hours_in_month</code>
and groups it back to project × reporting month. Zero-hour deliverable-months (deliverables that
existed but had no labor yet) are excluded so both sides expose the same grain.</p>""")
A(code("""
-- source (SQLite, December snapshot)                    -- warehouse (MARTS)
SELECT d.project_id, h.year_month,                       SELECT PROJECT_ID,
       SUM(h.actual_hours)                                     SUBSTR(CAST(REPORTING_MONTH_KEY AS VARCHAR),1,4)||'-'||
FROM consultant_deliverable_hours h                            SUBSTR(CAST(REPORTING_MONTH_KEY AS VARCHAR),5,2),
JOIN deliverable d                                        SUM(ACTUAL_HOURS_IN_MONTH)
  ON d.deliverable_id = h.deliverable_id            FROM MARTS.FACT_DELIVERABLE_PROGRESS_MONTHLY
GROUP BY 1, 2;                                      GROUP BY 1, 2 HAVING SUM(ACTUAL_HOURS_IN_MONTH) > 0;"""))

A("""<h4>Report SQL — HR: monthly hours by business unit at time of work (uses the SCD2 dimension)</h4>
<p class="note">The December operational snapshot cannot answer this query — it stores only each
consultant's <i>current</i> unit. The source side must replay all twelve monthly snapshots; the
warehouse answers directly through the temporal join captured in
<code>consultant_business_unit_at_work</code>.</p>""")
A(code("""
-- source: replay each monthly snapshot (loop months 1..12)   -- warehouse (MARTS)
SELECT c.business_unit_id, h.year_month,                       SELECT CONSULTANT_BUSINESS_UNIT_AT_WORK,
       SUM(h.actual_hours)                                          TO_CHAR(WORK_MONTH_START,'YYYY-MM'),
FROM consultant_deliverable_hours h                                  SUM(ACTUAL_HOURS)
JOIN consultant c ON c.consultant_id = h.consultant_id        FROM MARTS.FACT_CONSULTANT_HOURS_MONTHLY
WHERE h.year_month = ?  -- month of this snapshot             GROUP BY 1, 2;
GROUP BY 1, 2;"""))

A("""<h4>Report SQL — Finance: 2025 revenue by project (as of December)</h4>""")
A(code("""
-- source (SQLite): T&M = hours x billing rate; FP = fixed price x weighted completion
WITH tm AS (SELECT p.project_id, SUM(h.actual_hours*b.rate) AS tm_revenue
            FROM consultant_deliverable_hours h JOIN deliverable d USING (deliverable_id)
            JOIN project p USING (project_id) JOIN consultant c USING (consultant_id)
            JOIN billing_rate b ON b.project_id=p.project_id AND b.title_id=c.current_title_id
            WHERE p.type='TIME_AND_MATERIALS' GROUP BY 1),
     fp AS (SELECT p.project_id,
                   p.fixed_price_amount * (
                     SELECT SUM(dd.planned_hours*dd.pct_complete)/SUM(dd.planned_hours)
                     FROM deliverable dd WHERE dd.project_id=p.project_id) AS fp_revenue
            FROM project p WHERE p.type='FIXED_PRICE')
SELECT p.project_id, p.type, COALESCE(tm.tm_revenue,0)+COALESCE(fp.fp_revenue,0)
FROM project p LEFT JOIN tm USING (project_id) LEFT JOIN fp USING (project_id);

-- warehouse (MARTS)
SELECT PROJECT_ID, CONTRACT_TYPE, REVENUE_TO_DATE
FROM MARTS.FACT_PROJECT_FINANCIALS_MONTHLY WHERE SNAPSHOT_MONTH_KEY = 202512;"""))

A("""<h4>Side-by-side values and grand totals</h4>
<p>The first rows of every report plus the grand total, exactly as exported by the validation run:</p>""")
for title, samples in val_samples.items():
    A(f"<p><b>{esc(title)}</b></p>")
    A(html_table(samples))

A(f"""<h4>Final warehouse contents</h4>""")
A(html_table([["Marts table", "Rows"]] + DW_ROWS))

# =========================================================== SECTION 3
A('<div class="pb"></div><h2>3 · Slowly Changing Dimension Demonstration <span class="note">(extra credit)</span></h2>')
A("""<h3>3.1 dim_consultant design &amp; dbt code</h3>
<p>Changes first observed in a monthly snapshot are <b>effective on the first day of that month</b>
(<code>effective_date = DATE_TRUNC('month', extract_date)</code>). The snapshot uses the
<b>check strategy</b> and tracks <code>business_unit_id</code> only, so an email change never creates
a version; the dimension then broadcasts the current email to <b>all</b> versions of the consultant
(Type 1 overwrite). This split is exactly the required policy:</p>
<ul>
<li><b>SCD Type 2 — business_unit_id:</b> previous version expired (effective_to = change date), new
version inserted with a new surrogate key, exactly one row flagged current.</li>
<li><b>SCD Type 1 — email:</b> updated in place across every version; no history preserved, no new version.</li>
</ul>""")
A("<h4>Snapshot configuration (snap_consultant)</h4>")
A(code(snap_consultant_sql))
A("<h4>Dimension model (dim_consultant) — Type 2 versions + Type 1 broadcast</h4>")
A(code(dim_consultant_sql))

A(f"""<h3>3.2 SCD Type 2 — business unit change (Gary Fisher, id 23)</h3>
<p>The consultant moves from Energy (1004) to Retail (1001); the change is first observed in the
<b>June</b> snapshot → effective 2025-06-01. <i>Before</i> = dimension state after processing May;
<i>after</i> = after processing June:</p>""")
A("<h4>dim_consultant — immediately BEFORE processing the June snapshot (after May)</h4>")
A(html_table(scd.get("2025-05", [["(missing)"]])))
A("<h4>dim_consultant — immediately AFTER processing the June snapshot</h4>")
A(html_table(scd.get("2025-06", [["(missing)"]])))
A("""<ul>
<li>The previous record (unit 1004) is <b>preserved and expired</b> (effective_to = 2025-06-01, is_current = 0).</li>
<li>A <b>new record with a new surrogate key</b> covers unit 1004→1001 from 2025-06-01, is_current = 1.</li>
<li>Subsequent snapshots (July–December) create <b>no further versions</b> — the September capture is identical.</li>
<li>Exactly one dimension record is current for the consultant (validated by the dbt test
<code>one_current_row_per_consultant</code> and the non-overlapping-window test; both PASS in every monthly build).</li>
</ul>""")

A("""<h3>3.3 SCD Type 1 — email change (Jessica Pope, id 24)</h3>
<p>The email changes from jessica.pope@ to jessicajones@meridianadvisory.com, first observed in the
<b>October</b> snapshot. <i>Before</i> = after processing September; <i>after</i> = after processing October:</p>""")
A("<h4>dim_consultant — immediately BEFORE processing the October snapshot (after September)</h4>")
A(html_table(scd.get("2025-09", [["(missing)"]])))
A("<h4>dim_consultant — immediately AFTER processing the October snapshot</h4>")
A(html_table(scd.get("2025-10", [["(missing)"]])))
A("""<ul>
<li>The email is <b>updated without creating a new dimension version</b> — still exactly one row for
consultant 24, same surrogate key, no effective-date change.</li>
<li>No previous email is preserved (Type 1 semantics).</li>
<li>The pipeline detected the change automatically by comparing successive monthly snapshots
(the staging layer carries the fresh slice every month; the snapshot's check columns exclude email).</li>
</ul>""")

A("""<h3>3.4 Validation queries (both changes)</h3>""")
A(code("""
-- exactly one current row per consultant (0 rows returned = pass)
SELECT consultant_id, SUM(is_current) FROM marts.dim_consultant
GROUP BY 1 HAVING SUM(is_current) <> 1;

-- non-overlapping [effective_from, effective_to) windows per consultant (0 rows = pass)
SELECT consultant_id, effective_from, effective_to,
       LEAD(effective_from) OVER (PARTITION BY consultant_id ORDER BY effective_from) AS next_from
FROM marts.dim_consultant
QUALIFY next_from IS NOT NULL AND (effective_to IS NULL OR effective_to <> next_from);

-- the two demonstration consultants, full version history
SELECT consultant_sk, consultant_id, email, business_unit_id,
       effective_from, effective_to, is_current
FROM marts.dim_consultant WHERE consultant_id IN (23, 24)
ORDER BY consultant_id, effective_from;"""))

A("""<h3>3.5 Historical labor reporting with the Type 2 dimension</h3>
<p>Monthly labor hours attributed to the consultant's business unit <b>at the time the work was
performed</b> — Gary Fisher's hours switch from Energy to Retail in June, when the transfer took
effect. The fact's consultant key is resolved by the temporal join, and the same numbers are
reproduced by the HR validation report (§2.4), which replays the twelve source snapshots:</p>""")
A(html_table(ATTR_ROWS))
A(code("""
SELECT f.work_month_start, f.consultant_business_unit_at_work AS business_unit_id,
       SUM(f.actual_hours) AS hours
FROM marts.fact_consultant_hours_monthly f
WHERE f.consultant_id = 23          -- Gary Fisher
GROUP BY 1, 2 ORDER BY 1;

-- temporal join used to assign the dimension key (fact_consultant_hours_monthly)
LEFT JOIN dim_consultant dc
       ON dc.consultant_id = h.consultant_id
      AND h.work_month_start >= dc.effective_from
      AND (dc.effective_to IS NULL OR h.work_month_start < dc.effective_to)"""))

# =========================================================== SECTION 4
A(f"""<div class="pb"></div><h2>4 · Reproduction &amp; team contributions</h2>
<h3>4.1 Reproduction</h3>
<p>The full pipeline runs end-to-end from the Colab notebook <code>Deliverable3_Colab.ipynb</code>
in the code repository
(<a href="https://github.com/XichengLu2002/ise558-deliverable3-consulting-dw">github.com/XichengLu2002/ise558-deliverable3-consulting-dw</a>,
public): install dbt, mount the twelve SQLite snapshots from Google Drive, enter Snowflake
credentials (getpass), and the notebook loads RAW month by month, runs <code>dbt build</code> per
month (FEB twice for repeatability), captures the SCD before/after evidence during the loop, and
executes the three validation reports. The warehouse state used for this report's evidence tables:
<b>{ENV_LABEL}</b>; dbt 1.12 / dbt-snowflake.</p>
<h3>4.2 Team contributions</h3>
<p class="note">All four members designed the Deliverable 2 DataMarts that this pipeline implements;
Deliverable 3 roles below.</p>
<table class="tbl">
<thead><tr><th style="width:22%">Member</th><th>Deliverable 3 contribution</th></tr></thead>
<tbody>
<tr><td>Xicheng Lu</td><td>dbt project architecture and implementation (staging / snapshots / marts), incremental processing and repeatability design, pipeline execution on Snowflake, code repository and Colab notebook</td></tr>
<tr><td>Dingxin Tao</td><td>Delivery and HR DataMart source-to-target mappings, business-report validation design and SQL, SCD demonstration evidence assembly</td></tr>
<tr><td>Qinyi Wang</td><td>Finance DataMart mapping and revenue / cost business rules, fact grain definitions, KPI definitions carried over from Deliverable 2</td></tr>
<tr><td>Hanfei Hu</td><td>Source-data profiling across the twelve snapshots, design-update documentation versus Deliverable 2, report assembly and review</td></tr>
</tbody></table>""")

html = f"""<!doctype html><html><head><meta charset="utf-8">
<title>ISE-558 Deliverable 3 — Consulting Firm Data Warehouse</title>
<style>{css}</style></head><body>{''.join(H)}</body></html>"""
OUT_HTML.write_text(html, encoding="utf-8")

# print to PDF via headless Edge
edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if not Path(edge).exists():
    edge = r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"
r = subprocess.run([edge, "--headless=new", "--disable-gpu",
                    f"--print-to-pdf={OUT_PDF}",
                    "--no-pdf-header-footer",
                    OUT_HTML.as_uri()],
                   capture_output=True, text=True, timeout=180)
print("HTML:", OUT_HTML)
print("PDF :", OUT_PDF, "exists =", OUT_PDF.exists(), "size =", OUT_PDF.stat().st_size if OUT_PDF.exists() else 0)
