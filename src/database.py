"""Store saved runs in Postgres, and check that SQL and Python agree on the scores.

    python -m src.database load reports/extract_A.json reports/extract_B.json
    python -m src.database query sql/worst_fields.sql

Uses DATABASE_URL from .env, or a Postgres on this computer if that is not set.
Everything goes in its own schema, loan_eval, apart from anything else in the database.
Loading a run again replaces it. Loading always stores the current answer key too, so
older runs are then judged against that key.
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.types.json import Jsonb

from src.fields import LOAN_FIELDS
from src.score import LABELS, rates, score_run

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_FILE = ROOT / "sql" / "schema.sql"
DEFAULT_URL = "postgresql://localhost/postgres"
KINDS = ("right", "wrong", "missed", "made_up", "empty")


def connect(url, schema="loan_eval"):
    """Open the database and create our tables if they are not there yet."""
    connection = psycopg.connect(url, connect_timeout=10, options="-c client_min_messages=warning")
    name = sql.Identifier(schema)
    connection.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(name))
    connection.execute(sql.SQL("SET search_path TO {}").format(name))
    connection.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    connection.commit()
    return connection


def as_json(value):
    return None if value is None else Jsonb(value)


def load(connection, reports, labels):
    """Store the answer key and the runs. All of it is saved, or none of it."""
    with connection.transaction(), connection.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO labels VALUES (%s, %s, %s) "
            "ON CONFLICT (document, field) DO UPDATE SET value = excluded.value",
            [(name, field, as_json(label["fields"][field]["value"]))
             for name, label in labels.items() for field in LOAN_FIELDS])
        for report in reports:
            cursor.execute("DELETE FROM runs WHERE started = %s AND model = %s",
                           (report["started"], report["model"]))
            run_id = cursor.execute(
                "INSERT INTO runs (started, model, effort, prompt, prompt_sha256) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING run_id",
                [report[key] for key in ("started", "model", "effort", "prompt", "prompt_sha256")],
            ).fetchone()[0]
            cursor.executemany(
                "INSERT INTO replies VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [(run_id, name, *(record.get(key) for key in (
                    "status", "problem", "seconds", "input_tokens", "output_tokens", "served_by")))
                 for name, record in report["results"].items()])
            cursor.executemany(
                "INSERT INTO answers VALUES (%s, %s, %s, %s)",
                [(run_id, name, field, as_json(value))
                 for name, record in report["results"].items()
                 for field, value in (record["values"] or {}).items()])


def same(a, b):
    return a is b if a is None or b is None else math.isclose(a, b, abs_tol=1e-4)


def disagreements(connection, reports, labels):
    """Score each run in Python and in SQL, and describe every difference."""
    problems = []
    for report in reports:
        rows = connection.execute(
            'SELECT field, "right", wrong, missed, made_up, empty, precision, recall '
            "FROM scores JOIN runs USING (run_id) WHERE started = %s AND model = %s",
            (report["started"], report["model"])).fetchall()
        from_sql = {row[0]: row[1:] for row in rows}
        in_run = {name: label for name, label in labels.items() if name in report["results"]}
        counts, _, _ = score_run(report["results"], in_run)
        for field in LOAN_FIELDS:
            rate = rates(counts[field])
            python = (*(counts[field][kind] for kind in KINDS), rate["precision"], rate["recall"])
            stored = from_sql.get(field, (0,) * len(KINDS) + (None, None))
            if not all(map(same, python, stored)):
                problems.append(f"{report['model']} {field}: Python {python}, SQL {tuple(map(str, stored))}")
    return problems


def print_table(cursor):
    rows = [[column.name for column in cursor.description]]
    rows += [["" if value is None else str(value) for value in row] for row in cursor]
    widths = [max(map(len, column)) for column in zip(*rows)]
    for row in rows:
        print("  ".join(value.ljust(width) for value, width in zip(row, widths)).rstrip())
    print(f"({len(rows) - 1} rows)")


def main():
    parser = argparse.ArgumentParser(description="Store runs in Postgres and query them.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("load").add_argument("reports", nargs="+", type=Path)
    commands.add_parser("query").add_argument("file", type=Path)
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    try:
        connection = connect(os.getenv("DATABASE_URL") or DEFAULT_URL)
    except psycopg.OperationalError as error:
        sys.exit(f"Cannot reach Postgres. Is it running, and is DATABASE_URL right?\n{error}")

    with connection:
        if args.command == "query":
            print_table(connection.execute(args.file.read_text(encoding="utf-8")))
            return
        reports = [json.loads(path.read_text(encoding="utf-8")) for path in args.reports]
        labels = json.loads(LABELS.read_text(encoding="utf-8"))
        load(connection, reports, labels)
        problems = disagreements(connection, reports, labels)
    print(f"Loaded {len(reports)} run(s).")
    if problems:
        sys.exit("SQL and Python DISAGREE:\n" + "\n".join(problems))
    print("SQL and Python agree on every count and score.")


if __name__ == "__main__":
    main()
