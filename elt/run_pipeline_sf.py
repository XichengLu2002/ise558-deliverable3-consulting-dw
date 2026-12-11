"""Sequential monthly ELT pipeline runner (Snowflake target).

Identical flow to run_pipeline.py (DuckDB dev target), executed against the
course Snowflake account: for each monthly snapshot, load RAW then `dbt build`
with processing_month. FEB is processed twice to demonstrate repeatability.
Evidence is captured inside the loop, immediately after the relevant months.
"""
import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import loader_sf

ELT_DIR = Path(__file__).resolve().parent
DBT = os.environ.get("DBT_BIN") or shutil.which("dbt") or str(ELT_DIR / ".venv" / "Scripts" / "dbt.exe")
PROJECT = str(ELT_DIR / "consulting_elt")
EVID = Path(os.environ.get("ELT_EVID_DIR", str(ELT_DIR / "evidence_sf")))
DATA = Path(os.environ.get("ELT_DATA_DIR", r"D:\26fall homework\558\group work\3\数据"))

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
          "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

FACTS = [
    "FACT_DELIVERABLE_PROGRESS_MONTHLY",
    "FACT_EXPENSE",
    "FACT_CONSULTANT_HOURS_MONTHLY",
    "FACT_WORKFORCE_MONTHLY",
    "FACT_PROJECT_FINANCIALS_MONTHLY",
    "FACT_UNIT_MONTHLY",
]

EVIDENCE_MONTHS = {"MAY", "JUN", "SEP", "OCT"}


def dbt_build(mon: str) -> None:
    res = subprocess.run(
        [DBT, "build", "--project-dir", PROJECT, "--profiles-dir", str(ELT_DIR),
         "--target", "snowflake", "--vars", f"{{processing_month: '{loader_sf.month_code(mon)}'}}"],
        capture_output=True, text=True, cwd=str(ELT_DIR), encoding="utf-8", errors="replace",
    )
    log = res.stdout + res.stderr
    (EVID / f"dbt_build_{loader_sf.month_code(mon)}.log").write_text(log, encoding="utf-8")
    if res.returncode != 0:
        print(log[-6000:])
        raise SystemExit(f"dbt build failed for {mon}")
    done = [l for l in log.splitlines() if " completed successfully" in l or "PASS" in l]
    print(f"    dbt: {len(done)} nodes OK")


def q(con, sql):
    cur = con.cursor()
    cur.execute(sql)
    rows = cur.fetchall()
    cur.close()
    return rows


def capture_evidence(con, mon: str) -> None:
    code = loader_sf.month_code(mon)
    rows = q(con, """
        SELECT CONSULTANT_ID, FIRST_NAME, LAST_NAME, EMAIL, BUSINESS_UNIT_ID,
               EFFECTIVE_FROM, EFFECTIVE_TO, IS_CURRENT
        FROM MARTS.DIM_CONSULTANT
        WHERE CONSULTANT_ID IN (23, 24)
        ORDER BY CONSULTANT_ID, EFFECTIVE_FROM
    """)
    with open(EVID / f"dim_consultant_after_{code}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["consultant_id", "first_name", "last_name", "email",
                    "business_unit_id", "effective_from", "effective_to", "is_current"])
        w.writerows(rows)


def capture_fact_counts(con, mon: str, counts: list) -> None:
    code = loader_sf.month_code(mon)
    for f in FACTS:
        counts.append({"month_processed": code, "fact": f,
                       "rows": q(con, f"SELECT COUNT(*) FROM MARTS.{f}")[0][0]})


def main() -> None:
    EVID.mkdir(exist_ok=True)
    if "--fresh" in sys.argv:
        con = loader_sf.connect()
        print("Dropping CONSULTING_DW for a clean initial load ...")
        cur = con.cursor()
        cur.execute(f"DROP DATABASE IF EXISTS {loader_sf.DATABASE}")
        con.commit()
        cur.close()
        con.close()

    counts: list = []
    for i, mon in enumerate(MONTHS, 1):
        print(f"[{i}/12] ===== {mon} ({loader_sf.month_code(mon)}) =====")
        # fresh short-lived connection per month: no long idle sessions
        con = loader_sf.connect()
        c = loader_sf.load_month(con, str(DATA / f"consulting_{mon}.db"), mon)
        print(f"    raw loaded: {sum(c.values())} rows across {len(c)} tables")
        dbt_build(mon)
        capture_fact_counts(con, mon, counts)
        if mon in EVIDENCE_MONTHS or mon == "DEC":
            capture_evidence(con, mon)

        if mon == "FEB":  # repeatability demonstration
            print("    [repeatability] re-loading and re-building FEB ...")
            before = {f: q(con, f"SELECT COUNT(*) FROM MARTS.{f}")[0][0] for f in FACTS}
            before_v = q(con, "SELECT COUNT(*) FROM MARTS.DIM_CONSULTANT")[0][0]
            loader_sf.load_month(con, str(DATA / "consulting_FEB.db"), "FEB")
            dbt_build("FEB")
            after = {f: q(con, f"SELECT COUNT(*) FROM MARTS.{f}")[0][0] for f in FACTS}
            after_v = q(con, "SELECT COUNT(*) FROM MARTS.DIM_CONSULTANT")[0][0]
            print(f"    [repeatability] identical: {before == after and before_v == after_v} "
                  f"({after}), dim versions {before_v} -> {after_v}")
            (EVID / "repeatability_FEB.json").write_text(json.dumps(
                {"before": before, "after": after,
                 "dim_consultant_versions_before": before_v,
                 "dim_consultant_versions_after": after_v,
                 "unchanged": before == after and before_v == after_v}, indent=2),
                encoding="utf-8")
        con.close()

    with open(EVID / "fact_row_counts.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["month_processed", "fact", "rows"])
        w.writeheader()
        w.writerows(counts)
    print("\nSnowflake pipeline complete. Evidence in", EVID)


if __name__ == "__main__":
    main()
