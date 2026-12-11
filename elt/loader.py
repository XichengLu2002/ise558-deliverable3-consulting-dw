"""RAW loader: extract one monthly SQLite snapshot into the warehouse RAW layer.

Each month's operational database is a FULL cumulative snapshot, so every load
writes the complete slice tagged with extract_month / extract_date. Re-loading
the same month first deletes that month's partition (idempotent reload).

DuckDB's sqlite extension reads the source directly (proper type mapping,
no pandas inference issues on empty tables).
"""
import calendar

import duckdb

TABLES = [
    "business_unit",
    "title",
    "consultant",
    "consultant_title_history",
    "project",
    "deliverable",
    "deliverable_plan_hours",
    "billing_rate",
    "consultant_deliverable_hours",
    "expense",
    "client_review",
    "deliverable_qa_review",
]

MONTH_NUM = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}


def month_code(mon: str) -> str:
    return f"2025-{MONTH_NUM[mon]:02d}"


def month_end_date(mon: str) -> str:
    m = MONTH_NUM[mon]
    return f"2025-{m:02d}-{calendar.monthrange(2025, m)[1]:02d}"


def load_month(sqlite_path: str, duckdb_path: str, mon: str) -> dict:
    code = month_code(mon)
    extract_date = month_end_date(mon)
    safe = sqlite_path.replace("'", "''")

    con = duckdb.connect(duckdb_path)
    con.execute("create schema if not exists raw")
    con.execute("install sqlite")
    con.execute("load sqlite")
    con.execute(f"attach '{safe}' as src_month (type sqlite, read_only)")

    counts = {}
    for t in TABLES:
        # 'date' is a reserved-ish word on Snowflake -> normalize to source_date
        # so both loaders (DuckDB / Snowflake) produce the same RAW layout.
        cols = "* exclude (\"date\"), s.\"date\" as source_date" if t == "expense" else "*"
        exists = con.execute(
            "select count(*) from information_schema.tables "
            "where table_schema = 'raw' and table_name = ?", [t]
        ).fetchone()[0]
        if not exists:
            con.execute(
                f'create table raw."{t}" as '
                f"select s.{cols}, cast('{code}' as varchar) as extract_month, "
                f"cast('{extract_date}' as date) as extract_date "
                f'from src_month."{t}" s'
            )
        else:
            # idempotent reload of the same monthly partition
            con.execute(f'delete from raw."{t}" where extract_month = ?', [code])
            con.execute(
                f'insert into raw."{t}" '
                f"select s.{cols}, cast('{code}' as varchar), cast('{extract_date}' as date) "
                f'from src_month."{t}" s'
            )
        counts[t] = con.execute(
            f'select count(*) from raw."{t}" where extract_month = ?', [code]
        ).fetchone()[0]

    con.execute("detach src_month")
    con.close()
    return counts


if __name__ == "__main__":
    import sys
    print(load_month(sys.argv[1], sys.argv[2], sys.argv[3]))
