"""Read one SQL request from stdin in a fresh interpreter. No application imports."""

import json
import math
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from offline import enable

    enable()

import _duckdb as duckdb

FUNCTIONS = set(
    "count count_star sum avg round min max nullif abs floor ceil lower upper length lag lead rank dense_rank row_number year month day date_trunc date_part + - * / %".split()
)
CLASSES = set(
    "COLUMN_REF CONSTANT STAR COMPARISON CONJUNCTION OPERATOR FUNCTION SUBQUERY CASE WINDOW BETWEEN".split()
)
RELATIONS = {
    "LoanFacts",
    "Applications",
    "Dates",
    "Aging",
    "Installments",
    "Repayments",
    "Vintage",
    "Funnel",
    "Quality",
    "KPIs",
    "Products",
    "Lenders",
    "Regions",
    "Borrowers",
    "Campaigns",
    "Complaints",
}
MAX_BYTES = 1024 * 1024
MAX_ROWS = 1000


class Rejected(ValueError):
    pass


def validate(db, sql):
    if not sql.strip() or len(sql) > 4000 or "\x00" in sql:
        raise Rejected("Use one SELECT of up to 4,000 characters.")
    parsed = db.extract_statements(sql)
    if len(parsed) != 1 or parsed[0].type != duckdb.StatementType.SELECT:
        raise Rejected("Only one SELECT or WITH query is allowed.")
    tree = json.loads(
        db.execute(
            "SELECT json_serialize_sql(?,skip_null:=true,skip_empty:=true,skip_default:=true)",
            [sql],
        ).fetchone()[0]
    )
    if tree.get("error") or len(tree.get("statements", [])) != 1:
        raise Rejected("Unable to validate this query.")
    names = {n.lower() for n in RELATIONS}
    references = []

    def walk(node, depth=0):
        if depth > 45:
            raise Rejected("Simplify the query.")
        if isinstance(node, list):
            for child in node:
                walk(child, depth + 1)
        if not isinstance(node, dict):
            return
        kind = node.get("type")
        if "node" in node and (
            not isinstance(node["node"], dict)
            or node["node"].get("type") != "SELECT_NODE"
        ):
            raise Rejected("Only non-recursive SELECT queries are supported.")
        if any(
            node.get(k)
            for k in (
                "schema",
                "schema_name",
                "catalog",
                "catalog_name",
                "sample",
                "pivot_aggregates",
                "export_state",
            )
        ):
            raise Rejected("Use unqualified workspace tables and functions.")
        if "class" in node and node["class"] not in CLASSES:
            raise Rejected("This expression is outside the supported SQL subset.")
        if "function_name" in node and node["function_name"].lower() not in FUNCTIONS:
            raise Rejected("Function is outside the approved set.")
        if kind == "SELECT_NODE":
            for entry in node.get("cte_map", {}).get("map", []):
                names.add(entry["key"].lower())
        for key in ("from_table", "left", "right"):
            table = node.get(key)
            if not isinstance(table, dict) or "class" in table:
                continue
            if table.get("type") not in ("BASE_TABLE", "JOIN", "SUBQUERY"):
                raise Rejected("Use a workspace table or a SELECT subquery.")
        if kind == "JOIN" and (
            node.get("join_type") not in ("INNER", "LEFT")
            or node.get("ref_type") != "REGULAR"
            or not node.get("condition")
        ):
            raise Rejected("Use INNER or LEFT JOIN with ON.")
        if kind == "BASE_TABLE":
            references.append(node["table_name"].lower())
        if kind in (
            "TABLE_FUNCTION",
            "PIVOT",
            "EXPRESSION_LIST",
            "SHOW_REF",
            "RECURSIVE_CTE_NODE",
            "SET_OPERATION_NODE",
        ):
            raise Rejected("Unsupported data source.")
        for v in node.values():
            walk(v, depth + 1)

    walk(tree["statements"])
    if not references or len(references) > 12 or not set(references) <= names:
        raise Rejected("Choose only tables listed in the workspace.")
    if not set(references) & {v.lower() for v in RELATIONS}:
        raise Rejected("Choose an approved table.")


def execute(path, sql):
    config = dict(
        threads=1,
        memory_limit="128MB",
        max_temp_directory_size="0B",
        enable_external_access=False,
        autoload_known_extensions=False,
        autoinstall_known_extensions=False,
        allow_community_extensions=False,
        python_enable_replacements=False,
    )
    with duckdb.connect(str(path), read_only=True, config=config) as db:
        db.execute("SET max_expression_depth=90")
        db.execute("SET lock_configuration=true")
        validate(db, sql)
        result = db.execute(sql)
        columns = [str(d[0]) for d in result.description]
        if len(columns) > 40 or any(len(col) > 128 for col in columns):
            raise Rejected("Choose up to 40 columns with short names.")
        rows = []
        budget = MAX_BYTES - len(json.dumps(columns)) - 1024
        truncated = False
        for row in result.fetchmany(MAX_ROWS + 1):
            values = [
                None if isinstance(v, float) and not math.isfinite(v) else v
                for v in row
            ]
            budget -= len(json.dumps(values, default=str)) + 2
            if budget < 0 or len(rows) >= MAX_ROWS:
                truncated = True
                break
            rows.append(values)
        return dict(columns=columns, rows=rows, truncated=truncated)


if __name__ == "__main__":
    # Wait for the parent to start its query deadline before accepting SQL.
    print("READY", flush=True)
    try:
        value = execute(sys.argv[1], json.loads(sys.stdin.buffer.read(30000))["sql"])
    except Rejected as exc:
        value = {"error": str(exc)}
    except Exception:
        value = {
            "error": "Query failed. Check table names, columns, syntax and result size."
        }
    print(json.dumps(value, default=str, allow_nan=False))
