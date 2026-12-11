"""Validation: one business report per DataMart, computed independently
(1) directly against the December operational SQLite snapshot(s) and
(2) against the populated data warehouse marts.

Comparison: full-precision amounts, absolute tolerance 0.011 (one cent) to
absorb floating-point accumulation-order noise between engines.
Pass criteria: identical key sets and every pair within tolerance.
"""
import sqlite3
from pathlib import Path

import duckdb

ELT = Path(__file__).resolve().parent
SRC = sqlite3.connect(r"file:D:\26fall homework\558\group work\3\数据\consulting_DEC.db?mode=ro", uri=True)
DW = duckdb.connect(str(ELT / "elt_local.duckdb"), read_only=True)
EVID = ELT / "evidence"
TOL = 0.011

# ---------------------------------------------------------------- report 1
# Delivery DataMart: monthly actual labor hours by project (2025), validated
# against the Delivery fact's own ACTUAL_HOURS_IN_MONTH (zero-hour groups
# excluded so both sides expose the same grain).
SQL_SRC_1 = """
select d.project_id, h.year_month, sum(h.actual_hours) as hours
from consultant_deliverable_hours h
join deliverable d on d.deliverable_id = h.deliverable_id
group by 1, 2 order by 1, 2
"""
SQL_DW_1 = """
select project_id,
       substr(cast(reporting_month_key as varchar),1,4) || '-' ||
       substr(cast(reporting_month_key as varchar),5,2) as year_month,
       sum(actual_hours_in_month) as hours
from marts.fact_deliverable_progress_monthly
group by 1, 2
having sum(actual_hours_in_month) > 0
order by 1, 2
"""

# ---------------------------------------------------------------- report 2
# HR DataMart: monthly hours by the consultant's business unit AT THE TIME THE
# WORK WAS PERFORMED. The December snapshot alone cannot answer this (it stores
# only current units): the source side replays all twelve monthly snapshots.
DATA_DIR = Path(r"D:\26fall homework\558\group work\3\数据")
SQL_SRC_2_PER_MONTH = """
select c.business_unit_id, h.year_month, sum(h.actual_hours) as hours
from consultant_deliverable_hours h
join consultant c on c.consultant_id = h.consultant_id
where h.year_month = ?
group by 1, 2
"""
SQL_DW_2 = """
select consultant_business_unit_at_work as business_unit_id,
       strftime(work_month_start, '%Y-%m') as year_month,
       sum(actual_hours) as hours
from marts.fact_consultant_hours_monthly
group by 1, 2 order by 1, 2
"""

# ---------------------------------------------------------------- report 3
# Finance DataMart: 2025 revenue by project as of the December snapshot.
SQL_SRC_3 = """
with tm as (
    select p.project_id, sum(h.actual_hours * b.rate) as tm_revenue
    from consultant_deliverable_hours h
    join deliverable d on d.deliverable_id = h.deliverable_id
    join project p on p.project_id = d.project_id
    join consultant c on c.consultant_id = h.consultant_id
    join billing_rate b on b.project_id = p.project_id and b.title_id = c.current_title_id
    where p.type = 'TIME_AND_MATERIALS'
    group by 1
),
fp as (
    select p.project_id,
           p.fixed_price_amount *
             (select case when sum(dd.planned_hours) = 0 then 0
                          else sum(dd.planned_hours * dd.pct_complete) / sum(dd.planned_hours) end
              from deliverable dd where dd.project_id = p.project_id) as fp_revenue
    from project p
    where p.type = 'FIXED_PRICE'
)
select p.project_id, p.type,
       coalesce(tm.tm_revenue, 0) + coalesce(fp.fp_revenue, 0) as revenue_to_date
from project p
left join tm on tm.project_id = p.project_id
left join fp on fp.project_id = p.project_id
order by 1
"""
SQL_DW_3 = """
select project_id, contract_type as type, revenue_to_date
from marts.fact_project_financials_monthly
where snapshot_month_key = 202512
order by 1
"""

def rows(con, sql):
    return [tuple(r) for r in con.execute(sql).fetchall()]


def source_report_2():
    out = []
    names = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
             "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    for n in range(1, 13):
        code = f"2025-{n:02d}"
        path = DATA_DIR / f"consulting_{names[n - 1]}.db"
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        out.extend(tuple(r) for r in con.execute(SQL_SRC_2_PER_MONTH, [code]).fetchall())
        con.close()
    return out


REPORTS = [
    ("delivery_monthly_hours_by_project", lambda: rows(SRC, SQL_SRC_1), SQL_DW_1),
    ("hr_monthly_hours_by_unit_at_work", source_report_2, SQL_DW_2),
    ("finance_revenue_by_project", lambda: rows(SRC, SQL_SRC_3), SQL_DW_3),
]


def main():
    EVID.mkdir(exist_ok=True)
    all_pass = True
    for name, s_fn, d_sql in REPORTS:
        s, d = s_fn(), rows(DW, d_sql)
        s_map = {tuple(r[:-1]): float(r[-1]) for r in s}
        d_map = {tuple(r[:-1]): float(r[-1]) for r in d}
        missing = set(s_map) - set(d_map)
        extra = set(d_map) - set(s_map)
        diffs = [k for k in set(s_map) & set(d_map) if abs(s_map[k] - d_map[k]) > TOL]
        ok = not missing and not extra and not diffs
        all_pass &= ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: "
              f"source rows={len(s)} warehouse rows={len(d)} "
              f"mismatches={len(missing) + len(extra) + len(diffs)}")
        for r in sorted(missing)[:5]:
            print("   only in source   :", r, s_map[r])
        for r in sorted(extra)[:5]:
            print("   only in warehouse:", r, d_map[r])
        for r in sorted(diffs)[:5]:
            print(f"   value differs {r}: source={s_map[r]!r} warehouse={d_map[r]!r}")
        (EVID / f"validation_{name}.csv").write_text(
            "side,rows\n" f"source,{len(s)}\nwarehouse,{len(d)}\n"
            f"mismatches,{len(missing) + len(extra) + len(diffs)}\n",
            encoding="utf-8")
    SRC.close()
    DW.close()
    print("\nALL VALIDATIONS PASS" if all_pass else "\nSOME VALIDATIONS FAILED")
    raise SystemExit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
