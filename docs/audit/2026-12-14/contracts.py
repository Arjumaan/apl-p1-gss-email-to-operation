"""Compare the live schema with a rolled-back copy of AGENTS section 7."""

import json
import re
from pathlib import Path
from typing import Any

import httpx
from app.db import engine
from sqlalchemy import inspect

root = Path("/workspace")
source = (root / "AGENTS.md").read_text()
sql = source.split("## 7.")[1].split("```sql")[1].split("```")[0]
diff = []
with engine.connect() as connection:
    tx = connection.begin()
    try:
        connection.exec_driver_sql("CREATE SCHEMA audit_contract")
        connection.exec_driver_sql("SET LOCAL search_path TO audit_contract, public")
        for statement in sql.split(";"):
            if statement.strip():
                connection.exec_driver_sql(statement)
        inspector = inspect(connection)
        expected = set(inspector.get_table_names(schema="audit_contract"))
        actual = set(inspector.get_table_names(schema="public"))
        print("TABLES", json.dumps(sorted(actual)))
        print("EXTRA_TABLES", json.dumps(sorted(actual - expected)))
        print("MISSING_TABLES", json.dumps(sorted(expected - actual)))

        def column(c: dict[str, Any]) -> tuple[Any, ...]:
            default = c["default"]
            if default and "nextval(" in default:
                default = "sequence"
            return (c["name"], str(c["type"]), c["nullable"], default)

        for table in sorted(expected & actual):
            a = [column(c) for c in inspector.get_columns(table, schema="public")]
            e = [
                column(c) for c in inspector.get_columns(table, schema="audit_contract")
            ]
            if a != e:
                diff.append(
                    {"table": table, "columns_actual": a, "columns_expected": e}
                )
            for method, normal in [
                ("get_pk_constraint", lambda v: v["constrained_columns"]),
                (
                    "get_unique_constraints",
                    lambda v: sorted(tuple(x["column_names"]) for x in v),
                ),
                ("get_check_constraints", lambda v: sorted(x["sqltext"] for x in v)),
                (
                    "get_foreign_keys",
                    lambda v: sorted(
                        (
                            x["constrained_columns"],
                            x["referred_table"],
                            x["referred_columns"],
                            x["options"],
                        )
                        for x in v
                    ),
                ),
            ]:
                a = normal(getattr(inspector, method)(table, schema="public"))
                e = normal(getattr(inspector, method)(table, schema="audit_contract"))
                if a != e:
                    diff.append(
                        {"table": table, "kind": method, "actual": a, "expected": e}
                    )
        print("SCHEMA_MISMATCHES", json.dumps(diff, default=str))
    finally:
        tx.rollback()
api = httpx.get("http://backend:8000/openapi.json").json()
(root / "docs/audit/2026-12-14/openapi.json").write_text(json.dumps(api, indent=2))


def norm(path: str) -> str:
    return re.sub(r"{[^}]+}", "{id}", path.split("?")[0])


required = {
    (method.lower(), norm(path))
    for method, path in re.findall(
        r"(GET|POST|PATCH) (/[a-z0-9_/?=&{}-]+)",
        source.split("## 8.")[1].split("## 9.")[0],
    )
}
actual = {
    (method, norm(path))
    for path, ops in api["paths"].items()
    for method in ops
    if method in {"get", "post", "patch", "delete", "put"}
}
print("REQUIRED_ENDPOINTS", json.dumps(sorted(required)))
print("MISSING_ENDPOINTS", json.dumps(sorted(required - actual)))
print("EXTRA_ENDPOINTS", json.dumps(sorted(actual - required)))
print(
    "API_ENUMS",
    json.dumps(
        {k: v["enum"] for k, v in api["components"]["schemas"].items() if "enum" in v}
    ),
)
print(
    "INVALID_LOGIN",
    httpx.post("http://backend:8000/auth/login", json={}).status_code,
    httpx.post("http://backend:8000/auth/login", json={}).text,
)
