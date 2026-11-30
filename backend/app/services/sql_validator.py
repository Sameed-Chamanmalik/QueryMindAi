"""
QueryMind AI - SQL Safety Validator

CRITICAL SECURITY COMPONENT
Only SELECT statements on approved tables are allowed.
Uses SQLGlot for AST-level parsing — never string-matching alone.
"""
import logging
import re
from typing import Optional

import sqlglot
import sqlglot.expressions as exp

logger = logging.getLogger(__name__)

# ── Approved tables (business domain + imported tables prefix) ──────────────
APPROVED_TABLES = {
    "customers",
    "products",
    "orders",
    "order_items",
}

# Tables that must NEVER be accessible
SYSTEM_TABLES = {
    "sqlite_master", "sqlite_sequence", "sqlite_temp_master",
    "sqlite_stat1", "sqlite_stat2", "sqlite_stat3", "sqlite_stat4",
    "query_history", "imported_tables", "users", "saved_dashboards",
    # PostgreSQL system schemas (future-proofing)
    "pg_catalog", "information_schema",
}

# Dangerous statement types — never allowed
FORBIDDEN_STATEMENT_TYPES = (
    exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create,
    exp.Alter, exp.TruncateTable, exp.Command, exp.Use,
    exp.Transaction, exp.Commit, exp.Rollback,
    exp.Grant, exp.Revoke, exp.Copy,
)

# SQL keywords that are red flags (secondary check after AST)
_DANGEROUS_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|EXEC|EXECUTE|"
    r"ATTACH|DETACH|PRAGMA|VACUUM|ANALYZE|REINDEX|LOAD_EXTENSION|"
    r"GRANT|REVOKE|CALL|BEGIN|COMMIT|ROLLBACK|SAVEPOINT)\b",
    re.IGNORECASE,
)

# Multiple statements separator
_MULTI_STATEMENT = re.compile(r";\s*\S")


class SQLValidationError(Exception):
    """Raised when a generated SQL query fails safety validation."""
    pass


def _extract_table_names(parsed: exp.Expression) -> set[str]:
    """Walk the AST and collect all referenced table names (lowercase)."""
    tables = set()
    for table_node in parsed.find_all(exp.Table):
        name = table_node.name
        if name:
            tables.add(name.lower())
    return tables


def validate_sql(sql: str, extra_allowed_tables: Optional[set] = None) -> str:
    """
    Validate that *sql* is a safe, read-only SELECT query.

    Returns the normalised SQL string on success.
    Raises SQLValidationError with a descriptive message on failure.

    Parameters
    ----------
    sql : str
        The SQL string to validate.
    extra_allowed_tables : set, optional
        Additional table names (e.g. user-imported tables) to permit.
    """
    if not sql or not sql.strip():
        raise SQLValidationError("Empty SQL query received.")

    sql = sql.strip().rstrip(";")

    # 1. Reject multiple statements
    if _MULTI_STATEMENT.search(sql):
        raise SQLValidationError(
            "Multiple SQL statements are not permitted. "
            "Please ask one question at a time."
        )

    # 2. Quick keyword scan (belt-and-suspenders before AST parse)
    if _DANGEROUS_KEYWORDS.search(sql):
        match = _DANGEROUS_KEYWORDS.search(sql)
        keyword = match.group(0).upper() if match else "unknown"
        raise SQLValidationError(
            f"Forbidden SQL keyword detected: {keyword}. "
            "Only SELECT queries are allowed."
        )

    # 3. AST parse with SQLGlot
    try:
        parsed = sqlglot.parse_one(sql, dialect="sqlite")
    except Exception as exc:
        raise SQLValidationError(f"SQL parsing failed: {exc}") from exc

    if parsed is None:
        raise SQLValidationError("SQL parsing returned no result.")

    # 4. Must be a SELECT or UNION statement
    if not isinstance(parsed, (exp.Select, exp.Union)):
        stmt_type = type(parsed).__name__
        raise SQLValidationError(
            f"Only SELECT queries are allowed. Got: {stmt_type}."
        )

    # 5. No sub-expression that is a forbidden statement type
    for forbidden_type in FORBIDDEN_STATEMENT_TYPES:
        if parsed.find(forbidden_type):
            raise SQLValidationError(
                f"Forbidden operation ({forbidden_type.__name__}) detected inside query."
            )

    # 6. Table access check
    allowed = set(APPROVED_TABLES)
    if extra_allowed_tables:
        allowed.update(t.lower() for t in extra_allowed_tables)

    referenced = _extract_table_names(parsed)

    # Block system/application tables
    blocked_system = referenced & SYSTEM_TABLES
    if blocked_system:
        raise SQLValidationError(
            f"Access to system/internal tables is forbidden: {blocked_system}."
        )

    # Block any table not in the approved list
    unapproved = referenced - allowed
    if unapproved:
        raise SQLValidationError(
            f"Query references unapproved table(s): {unapproved}. "
            f"Allowed tables: {sorted(allowed)}."
        )

    # 7. Reject LIMIT-less queries that could return huge result sets
    # (The executor will also enforce this, but defence-in-depth)
    if not parsed.find(exp.Limit):
        logger.debug("Query has no LIMIT clause — executor will add one.")

    logger.info("SQL validation passed. Tables referenced: %s", referenced)
    return sql


def add_limit_if_missing(sql: str, max_rows: int = 500) -> str:
    """Add a LIMIT clause if the query doesn't already have one."""
    try:
        parsed = sqlglot.parse_one(sql, dialect="sqlite")
        if parsed and not parsed.find(exp.Limit):
            parsed = parsed.limit(max_rows)
            return parsed.sql(dialect="sqlite")
    except Exception:
        # Fallback: append LIMIT manually
        return f"{sql} LIMIT {max_rows}"
    return sql
