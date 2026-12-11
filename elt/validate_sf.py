"""Validation (Snowflake target): one business report per DataMart computed
(1) against the operational SQLite snapshot(s) and
(2) against the Snowflake MARTS tables.

Each report validates the DataMart's OWN fact table:
  Delivery -> FACT_DELIVERABLE_PROGRESS_MONTHLY (monthly hours per project)
  HR       -> FACT_CONSULTANT_HOURS_MONTHLY     (unit-at-time-of-work via SCD2)
  Finance  -> FACT_PROJECT_FINANCIALS_MONTHLY   (2025 revenue by project)

Comparison: full-precision amounts, absolute tolerance 0.011 (one cent) to
absorb floating-point accumulation-order noise between engines. Zero-hour
groups on the warehouse side are excluded so both sides expose the same grain
(groups that actually have labor / amounts).
For each report, sample rows and grand totals are exported for the PDF.
"""
import csv
import sqlite3
import os
from pathlib import Path

import loader_sf

ELT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("ELT_DATA_DIR", r"D:\26fall homework\558\group work\3\数据"))
EVID = Path(os.environ.get("ELT_EVID_DIR", str(ELT / "evidence_sf")))

SRC = sqlite3.connect(f"file:{DATA / 'consulting_DEC.db'}?mode=ro", uri=True)
con = loader_sf.connect()
TOL = 0.011

# --- report 1 (Delivery): monthly actual hours by project -------------------
# source: hours entries joined to deliverables; warehouse: the Delivery fact's
# actual_hours_in_month summed per project & reporting month (zero-hour
# deliverable-months excluded so the grains align).
SQL_SRC_1 = """
select d.project_id, h.year_month, sum(h.actual_hours)
from consultant_deliverable_hours h
join deliverable d on d.deliverable_id = h.deliverable_id
group by 1, 2 order by 1, 2
"""
SQL_DW_1 = """
SELECT PROJECT_ID,
       SUBSTR(CAST(REPORTING_MONTH_KEY AS VARCHAR),1,4) || '-' ||
       SUBSTR(CAST(REPORTING_MONTH_KEY AS VARCHAR),5,2) AS YEAR_MONTH,
       SUM(ACTUAL_HOURS_IN_MONTH)
FROM MARTS.FACT_DELIVERABLE_PROGRESS_MONTHLY
GROUP BY 1, 2
HAVING SUM(ACTUAL_HOURS_IN_MONTH) > 0
ORDER BY 1, 2
"""

# --- report 2 (HR): monthly hours by consultant's unit at time of work ------
SQL_SRC_2_PER_MONTH = """
select c.business_unit_id, h.year_month, sum(h.actual_hours)
from consultant_deliverable_hours h
join consultant c on c.consultant_id = h.consultant_id
where h.year_month = ?
group by 1, 2
"""
SQL_DW_2 = """
SELECT CONSULTANT_BUSINESS_UNIT_AT_WORK,
       TO_CHAR(WORK_MONTH_START, 'YYYY-MM'),
       SUM(ACTUAL_HOURS)
FROM MARTS.FACT_CONSULTANT_HOURS_MONTHLY GROUP BY 1, 2 ORDER BY 1, 2
"""

# --- report 3 (Finance): 2025 revenue by project as of December -------------
SQL_SRC_3 = """
with tm as (
    select p.project_id, sum(h.actual_hours * b.rate) as tm_revenue
    from consultant_deliverable_hours h
    join deliverable d on d.deliverable_id = h.deliverable_id
    join project p on p.project_id = d.project_id
    join consultant c on c.consultant_id = h.consultant_id
    join billing_rate b on b.project_id = p.project_id and b.title_id = c.current_title_id
    where p.type = 'TIME_AND_MATERIALS' group by 1
), fp as (
    select p.project_id,
           p.fixed_price_amount *
             (select case when sum(dd.planned_hours) = 0 then 0
                          else sum(dd.planned_hours * dd.pct_complete) / sum(dd.planned_hours) end
              from deliverable dd where dd.project_id = p.project_id) as fp_revenue
    from project p where p.type = 'FIXED_PRICE'
)
select p.project_id, p.type,
       coalesce(tm.tm_revenue, 0) + coalesce(fp.fp_revenue, 0)
from project p
left join tm on tm.project_id = p.project_id
left join fp on fp.project_id = p.project_id
order by 1
"""
SQL_DW_3 = """
SELECT PROJECT_ID, CONTRACT_TYPE, REVENUE_TO_DATE
FROM MARTS.FACT_PROJECT_FINANCIALS_MONTHLY
WHERE SNAPSHOT_MONTH_KEY = 202512 ORDER BY 1
"""


def dw(sql, _retry=True):
    global con
    try:
        cur = con.cursor()
        cur.execute(sql)
        rows = [tuple(r) for r in cur.fetchall()]
        cur.close()
        return rows
    except Exception as e:
        if _retry and ("Connection is closed" in str(e) or "25xxx" in str(e)[:6] or "connection" in str(e).lower()):
            con = loader_sf.connect()   # reconnect once and retry
            return dw(sql, _retry=False)
        raise


def src_rows(sql, params=None):
    return [tuple(r) for r in SRC.execute(sql, params or []).fetchall()]


def source_report_2():
    names = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
             "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    out = []
    for n in range(1, 13):
        code = f"2025-{n:02d}"
        c = sqlite3.connect(f"file:{DATA / f'consulting_{names[n - 1]}.db'}?mode=ro", uri=True)
        out += [tuple(r) for r in c.execute(SQL_SRC_2_PER_MONTH, [code]).fetchall()]
        c.close()
    return out


def run(name, s, d, key_names, n_samples=6):
    s_map = {tuple(r[:-1]): float(r[-1]) for r in s}
    d_map = {tuple(r[:-1]): float(r[-1]) for r in d}
    missing = set(s_map) - set(d_map)
    extra = set(d_map) - set(s_map)
    diffs = [k for k in set(s_map) & set(d_map) if abs(s_map[k] - d_map[k]) > TOL]
    ok = not missing and not extra and not diffs
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: source={len(s)} warehouse={len(d)} "
          f"mismatches={len(missing) + len(extra) + len(diffs)}")
    if not ok:
        for r in sorted(missing)[:5]:
            print("   only in source   :", r, s_map[r])
        for r in sorted(extra)[:5]:
            print("   only in warehouse:", r, d_map[r])
        for r in sorted(diffs)[:5]:
            print(f"   value differs {r}: source={s_map[r]!r} warehouse={d_map[r]!r}")
    (EVID / f"validation_{name}.csv").write_text(
        f"side,rows\nsource,{len(s)}\nwarehouse,{len(d)}\n"
        f"mismatches,{len(missing) + len(extra) + len(diffs)}\n",
        encoding="utf-8")

    # side-by-side samples + grand totals for the report
    s_tot, d_tot = sum(s_map.values()), sum(d_map.values())
    rows = [key_names + ["SQLite source", "Snowflake mart", "diff"]]
    for k in sorted(set(s_map) | set(d_map))[:n_samples]:
        sv, dv = s_map.get(k), d_map.get(k)
        rows.append([*k,
                     f"{sv:.2f}" if sv is not None else "",
                     f"{dv:.2f}" if dv is not None else "",
                     f"{sv - dv:.2f}" if (sv is not None and dv is not None) else "n/a"])
    rows.append(["TOTAL", *[""] * (len(key_names) - 1),
                 f"{s_tot:.2f}", f"{d_tot:.2f}", f"{s_tot - d_tot:.2f}"])
    with open(EVID / f"validation_{name}_samples.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    print(f"    totals: source={s_tot:.2f} warehouse={d_tot:.2f} diff={s_tot - d_tot:.2f}")
    return ok


def main():
    EVID.mkdir(exist_ok=True)
    ok = True
    ok &= run("delivery_monthly_hours_by_project", src_rows(SQL_SRC_1), dw(SQL_DW_1),
              ["project_id", "year_month"])
    ok &= run("hr_monthly_hours_by_unit_at_work", source_report_2(), dw(SQL_DW_2),
              ["business_unit_id", "year_month"])
    ok &= run("finance_revenue_by_project", src_rows(SQL_SRC_3), dw(SQL_DW_3),
              ["project_id", "contract_type"])
    SRC.close()
    con.close()
    print("\nALL VALIDATIONS PASS" if ok else "\nSOME VALIDATIONS FAILED")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
