"""Sequential monthly ELT pipeline runner (DuckDB local target).

For each month JAN..DEC of the 2025 operational snapshots:
  1. load the cumulative SQLite snapshot into the RAW layer (partitioned by
     extract_month);
  2. `dbt build` with processing_month set - dbt runs snapshots (SCD change
     detection) and models (staging views, dimensions, incremental facts) in
     DAG order.

The month of FEB is deliberately processed TWICE to demonstrate repeatability:
re-processing a snapshot creates no duplicate fact rows and no spurious
dimension versions.

Evidence (dim_consultant for the two SCD demo consultants, fact row counts)
is captured during the loop, immediately after the relevant months are built.
"""
import csv
import json
import subprocess
import sys
from pathlib import Path

import duckdb

from loader import MONTH_NUM, load_month, month_code

ELT_DIR = Path(__file__).resolve().parent
DBT = str(ELT_DIR / ".venv" / "Scripts" / "dbt.exe")
PROJECT = str(ELT_DIR / "consulting_elt")
DUCK = str(ELT_DIR / "elt_local.duckdb")
EVID = ELT_DIR / "evidence"
DATA = Path(r"D:\26fall homework\558\group work\3\数据")

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
          "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

FACTS = [
    "marts.fact_deliverable_progress_monthly",
    "marts.fact_expense",
    "marts.fact_consultant_hours_monthly",
    "marts.fact_workforce_monthly",
    "marts.fact_project_financials_monthly",
    "marts.fact_unit_monthly",
]

EVIDENCE_MONTHS = {"MAY", "JUN", "SEP", "OCT"}  # SCD before/after states


def dbt_build(mon: str) -> str:
    res = subprocess.run(
        [DBT, "build", "--project-dir", PROJECT, "--profiles-dir", str(ELT_DIR),
         "--target", "duckdb", "--vars", f"{{processing_month: '{month_code(mon)}'}}"],
        capture_output=True, text=True, cwd=str(ELT_DIR), encoding="utf-8", errors="replace",
    )
    log = res.stdout + res.stderr
    if res.returncode != 0:
        print(log[-6000:])
        raise SystemExit(f"dbt build failed for {mon}")
    done = [l for l in log.splitlines() if " completed successfully" in l or "PASS" in l]
    tail = "\n".join(done[-6:]) if done else log[-1500:]
    print(f"    dbt: {len(done)} nodes OK")
    (EVID / f"dbt_build_{month_code(mon)}.log").write_text(log, encoding="utf-8")
    return log


def capture_evidence(mon: str) -> None:
    con = duckdb.connect(DUCK, read_only=True)
    code = month_code(mon)
    df = con.execute(
        "select consultant_sk, consultant_id, first_name, last_name, email, "
        "business_unit_id, effective_from, effective_to, is_current "
        "from marts.dim_consultant where consultant_id in (23, 24) order by consultant_id, effective_from"
    ).fetchdf()
    df.to_csv(EVID / f"dim_consultant_after_{code}.csv", index=False)
    con.close()


def capture_fact_counts(mon: str, counts: list) -> None:
    con = duckdb.connect(DUCK, read_only=True)
    for f in FACTS:
        counts.append({"month_processed": month_code(mon), "fact": f.split(".")[-1],
                       "rows": con.execute(f"select count(*) from {f}").fetchone()[0]})
    con.close()


def main() -> None:
    EVID.mkdir(exist_ok=True)
    counts: list = []

    for i, mon in enumerate(MONTHS, 1):
        print(f"[{i}/12] ===== {mon} ({month_code(mon)}) =====")
        c = load_month(str(DATA / f"consulting_{mon}.db"), DUCK, mon)
        print(f"    raw loaded: {sum(c.values())} rows across {len(c)} tables")

        dbt_build(mon)
        capture_fact_counts(mon, counts)
        if mon in EVIDENCE_MONTHS or mon == "DEC":
            capture_evidence(mon)

        # --- repeatability demonstration: process FEB a second time ---
        if mon == "FEB":
            print("    [repeatability] re-loading and re-building FEB ...")
            con = duckdb.connect(DUCK, read_only=True)
            before = {f.split(".")[-1]: con.execute(f"select count(*) from {f}").fetchone()[0] for f in FACTS}
            before_versions = con.execute("select count(*) from marts.dim_consultant").fetchone()[0]
            con.close()
            load_month(str(DATA / "consulting_FEB.db"), DUCK, "FEB")
            dbt_build("FEB")
            con = duckdb.connect(DUCK, read_only=True)
            after = {f.split(".")[-1]: con.execute(f"select count(*) from {f}").fetchone()[0] for f in FACTS}
            versions = con.execute(
                "select count(*) from marts.dim_consultant").fetchone()[0]
            con.close()
            unchanged = before == after and before_versions == versions
            print(f"    [repeatability] fact rows identical: {unchanged} ({after})")
            print(f"    [repeatability] dim_consultant versions {before_versions} -> {versions}")
            (EVID / "repeatability_FEB.json").write_text(
                json.dumps({"before": before, "after": after,
                            "dim_consultant_versions_before": before_versions,
                            "dim_consultant_versions_after": versions,
                            "unchanged": unchanged}, indent=2),
                encoding="utf-8")

    with open(EVID / "fact_row_counts.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["month_processed", "fact", "rows"])
        w.writeheader()
        w.writerows(counts)
    print("\nPipeline complete. Evidence in", EVID)


if __name__ == "__main__":
    main()
