"""
QueryMind AI - Database Schema Inspector

Retrieves the live schema of the business tables for the
Database Explorer UI and for constructing AI prompts.
"""
import logging
from typing import Optional
from sqlalchemy import text, inspect as sa_inspect
from sqlalchemy.orm import Session

from app.database import engine
from app.services.sql_validator import APPROVED_TABLES

logger = logging.getLogger(__name__)

# Tables exposed through the Database Explorer and to Gemini
_BUSINESS_TABLES = list(APPROVED_TABLES)


def get_schema(db: Session, include_imported: bool = False) -> list[dict]:
    """
    Return schema information for all business tables.

    Returns a list of table dicts compatible with the SchemaResponse model
    and suitable for inclusion in Gemini prompts.
    """
    inspector = sa_inspect(engine)
    result = []

    # Get imported table names if requested
    extra_tables = []
    if include_imported:
        rows = db.execute(
            text("SELECT table_name FROM imported_tables WHERE is_active = 1")
        ).fetchall()
        extra_tables = [r[0] for r in rows]

    all_tables = sorted(_BUSINESS_TABLES) + extra_tables

    for table_name in all_tables:
        try:
            columns_info = inspector.get_columns(table_name)
            pk_columns = set(inspector.get_pk_constraint(table_name).get("constrained_columns", []))
            fk_map: dict[str, str] = {}
            for fk in inspector.get_foreign_keys(table_name):
                for local_col in fk.get("constrained_columns", []):
                    referred = f"{fk['referred_table']}.{fk['referred_columns'][0]}"
                    fk_map[local_col] = referred

            columns = [
                {
                    "name": col["name"],
                    "type": str(col["type"]),
                    "nullable": bool(col.get("nullable", True)),
                    "primary_key": col["name"] in pk_columns,
                    "foreign_key": fk_map.get(col["name"]),
                }
                for col in columns_info
            ]

            # Row count
            row_count = db.execute(
                text(f"SELECT COUNT(*) FROM {table_name}")
            ).scalar() or 0

            # Sample rows (5 rows, ordered by PK if exists)
            pk_col = next((c["name"] for c in columns if c["primary_key"]), None)
            order_clause = f"ORDER BY {pk_col} LIMIT 5" if pk_col else "LIMIT 5"
            sample_result = db.execute(
                text(f"SELECT * FROM {table_name} {order_clause}")
            ).fetchall()
            sample_col_names = [c["name"] for c in columns_info]
            sample_rows = [
                dict(zip(sample_col_names, row)) for row in sample_result
            ]

            result.append({
                "table_name": table_name,
                "row_count": row_count,
                "columns": columns,
                "sample_rows": sample_rows,
            })
        except Exception as exc:
            logger.warning("Could not inspect table %r: %s", table_name, exc)

    return result
