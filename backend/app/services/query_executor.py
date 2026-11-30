"""
QueryMind AI - Query Executor

Runs validated, read-only SELECT queries against the database
with timeout enforcement and row limiting.
"""
import logging
import time
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.config import get_settings
from app.database import read_only_engine
from app.services.sql_validator import validate_sql, add_limit_if_missing, SQLValidationError

logger = logging.getLogger(__name__)
settings = get_settings()


class QueryTimeoutError(Exception):
    pass


class QueryExecutionError(Exception):
    pass


def execute_query(
    sql: str,
    max_rows: Optional[int] = None,
    extra_allowed_tables: Optional[set] = None,
) -> dict[str, Any]:
    """
    Validate and execute a SELECT query safely.

    Parameters
    ----------
    sql : str
        The SQL query to execute.
    max_rows : int, optional
        Maximum rows to return. Falls back to settings.max_rows.
    extra_allowed_tables : set, optional
        Additional table names to permit (e.g. imported CSV tables).

    Returns
    -------
    dict with keys: columns, rows, row_count, execution_duration_ms
    """
    limit = max_rows or settings.max_rows

    # --- Validate first ---
    validated_sql = validate_sql(sql, extra_allowed_tables=extra_allowed_tables)

    # --- Add LIMIT if missing ---
    safe_sql = add_limit_if_missing(validated_sql, max_rows=limit)

    start = time.monotonic()
    try:
        with read_only_engine.connect() as conn:
            # Set SQLite busy timeout (milliseconds)
            conn.execute(text(f"PRAGMA busy_timeout = {settings.query_timeout_seconds * 1000}"))

            result = conn.execute(text(safe_sql))
            columns = list(result.keys())
            rows = [list(row) for row in result.fetchall()]

    except OperationalError as exc:
        error_str = str(exc).lower()
        if "timeout" in error_str or "interrupted" in error_str:
            raise QueryTimeoutError(
                f"Query exceeded the {settings.query_timeout_seconds}s timeout."
            ) from exc
        raise QueryExecutionError(f"Database error: {exc}") from exc
    except ProgrammingError as exc:
        raise QueryExecutionError(f"SQL error: {exc}") from exc
    except Exception as exc:
        raise QueryExecutionError(f"Unexpected error during query execution: {exc}") from exc

    duration_ms = int((time.monotonic() - start) * 1000)
    row_count = len(rows)

    logger.info(
        "Query executed: %d rows in %dms | SQL: %.80s...",
        row_count, duration_ms, safe_sql,
    )

    return {
        "columns": columns,
        "rows": rows,
        "row_count": row_count,
        "execution_duration_ms": duration_ms,
        "sql_executed": safe_sql,
    }
