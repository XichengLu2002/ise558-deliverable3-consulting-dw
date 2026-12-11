"""RAW loader (Snowflake target): extract one monthly SQLite snapshot into
CONSULTING_DW.RAW via the Snowflake connector (DDL + batched INSERT).

Mirrors loader.py (DuckDB): each monthly load writes the FULL cumulative slice
tagged with extract_month / extract_date; re-loading a month first deletes
that month's partition. The SQLite column `date` is normalized to SOURCE_DATE
(reserved-word safety).
"""
import calendar
import os
import sqlite3

import snowflake.connector

TABLES = [
    "business_unit", "title", "consultant", "consultant_title_history",
    "project", "deliverable", "deliverable_plan_hours", "billing_rate",
    "consultant_deliverable_hours", "expense", "client_review",
    "deliverable_qa_review",
]

MONTH_NUM = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}

DATABASE = os.environ.get("SF_DATABASE", "CONSULTING_DW")

SF_TYPE = {"TEXT": "VARCHAR", "INTEGER": "NUMBER(38,0)", "REAL": "FLOAT",
           "INT": "NUMBER(38,0)", "FLOAT": "FLOAT"}


def month_code(mon: str) -> str:
    return f"2025-{MONTH_NUM[mon]:02d}"


def month_end_date(mon: str) -> str:
    m = MONTH_NUM[mon]
    return f"2025-{m:02d}-{calendar.monthrange(2025, m)[1]:02d}"


def connect():
    con = snowflake.connector.connect(
        user=os.environ["SF_USER"],
        password=os.environ["SF_PASSWORD"],
        account=os.environ["SF_ACCOUNT"],
        warehouse=os.environ.get("SF_WAREHOUSE", "COMPUTE_WH"),
        role=os.environ.get("SF_ROLE", "ACCOUNTADMIN"),
    )
    try:  # set session context when the database already exists
        cur = con.cursor()
        cur.execute(f"USE DATABASE {DATABASE}")
        cur.close()
    except Exception:
        pass  # fresh runs create it later (CREATE DATABASE sets it current)
    return con


def create_raw_schema(con) -> None:
    cur = con.cursor()
    cur.execute(f'CREATE DATABASE IF NOT EXISTS {DATABASE}')
    cur.execute(f'CREATE SCHEMA IF NOT EXISTS {DATABASE}.RAW')
    con.commit()
    cur.close()


def table_exists(con, table: str) -> bool:
    cur = con.cursor()
    cur.execute(
        f"SELECT COUNT(*) FROM {DATABASE}.INFORMATION_SCHEMA.TABLES "
        "WHERE TABLE_SCHEMA = 'RAW' AND TABLE_NAME = %s", (table.upper(),)
    )
    n = cur.fetchone()[0]
    cur.close()
    return n > 0


def create_table(con, table: str, columns: list) -> None:
    cols_sql = ", ".join(f'"{c}" {t}' for c, t in columns)
    cur = con.cursor()
    cur.execute(f'CREATE TABLE {DATABASE}.RAW."{table.upper()}" ({cols_sql})')
    con.commit()
    cur.close()


def sqlite_columns(src: sqlite3.Connection, table: str) -> list:
    out = []
    for _rid, name, ctype, *_ in src.execute(f'PRAGMA table_info([{table}])'):
        cname = "SOURCE_DATE" if name == "date" else name.upper()
        out.append((cname, SF_TYPE.get((ctype or "TEXT").upper(), "VARCHAR")))
    out.append(("EXTRACT_MONTH", "VARCHAR"))
    out.append(("EXTRACT_DATE", "DATE"))
    return out


def load_month(con, sqlite_path: str, mon: str) -> dict:
    code, extract_date = month_code(mon), month_end_date(mon)
    src = sqlite3.connect(f"file:{sqlite_path}?mode=ro", uri=True)
    create_raw_schema(con)
    counts = {}
    cur = con.cursor()
    for t in TABLES:
        columns = sqlite_columns(src, t)
        if not table_exists(con, t):
            create_table(con, t, columns)
        tname = f'{DATABASE}.RAW."{t.upper()}"'
        cur.execute(f'DELETE FROM {tname} WHERE EXTRACT_MONTH = %s', (code,))
        names = ", ".join(f'"{c}"' for c, _ in columns)
        marks = ", ".join(["%s"] * len(columns))
        rows = []
        # build the sqlite-side SELECT from the ORIGINAL column names
        # (SQLite silently treats an unknown "double-quoted" name as a string
        #  literal, so selecting the renamed SOURCE_DATE would insert garbage)
        orig_cols = [r[1] for r in src.execute(f'PRAGMA table_info([{t}])')]
        sel_cols = ", ".join(
            '"date" AS source_date' if c == "date" else f'"{c}"'
            for c in orig_cols
        )
        for r in src.execute(f"SELECT {sel_cols} FROM [{t}]"):
            rows.append(tuple(r) + (code, extract_date))
        if rows:
            cur.executemany(f"INSERT INTO {tname} ({names}) VALUES ({marks})", rows)
        con.commit()
        cur.execute(f"SELECT COUNT(*) FROM {tname} WHERE EXTRACT_MONTH = %s", (code,))
        counts[t] = cur.fetchone()[0]
    cur.close()
    src.close()
    return counts


def drop_database() -> None:
    con = connect()
    cur = con.cursor()
    cur.execute(f'DROP DATABASE IF EXISTS {DATABASE}')
    con.commit()
    cur.close()
    con.close()


if __name__ == "__main__":
    import sys
    con = connect()
    print(load_month(con, sys.argv[1], sys.argv[3]))
    con.close()
