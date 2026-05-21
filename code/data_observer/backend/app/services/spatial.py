from __future__ import annotations

import re

import psycopg
from fastapi import HTTPException

IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def parse_qualified_table(name: str) -> tuple[str, str]:
    parts = name.split(".")
    if len(parts) != 2:
        raise HTTPException(
            status_code=500,
            detail=f"Invalid table name '{name}'. Use schema.table format.",
        )
    schema, table = parts
    if not IDENT_RE.match(schema) or not IDENT_RE.match(table):
        raise HTTPException(
            status_code=500,
            detail=f"Unsafe identifier in table name '{name}'.",
        )
    return schema, table


def checked_identifier(name: str, field_name: str) -> str:
    if not IDENT_RE.match(name):
        raise HTTPException(
            status_code=500,
            detail=f"Unsafe identifier for {field_name}: '{name}'.",
        )
    return name


def ensure_postgis(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'postgis');")
        enabled = cur.fetchone()[0]
    if not enabled:
        raise HTTPException(
            status_code=503,
            detail=(
                "PostGIS is not enabled in current database. Install PostGIS and run "
                "CREATE EXTENSION postgis; before using spatial endpoints."
            ),
        )


def ensure_table_exists(conn: psycopg.Connection, table_qualified: str) -> None:
    schema, table = parse_qualified_table(table_qualified)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT EXISTS (
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = %s
                  AND table_name = %s
            );
            """,
            (schema, table),
        )
        exists = cur.fetchone()[0]
    if not exists:
        raise HTTPException(
            status_code=503,
            detail=f"Required table '{table_qualified}' not found.",
        )

