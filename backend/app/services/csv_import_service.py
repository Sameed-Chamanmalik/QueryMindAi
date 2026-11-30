"""
QueryMind AI - CSV Import Service

Safely imports CSV files into dynamically created SQLite tables.
Never executes uploaded content as code.
Validates file type, size, column names, and detects data types.
"""
import io
import logging
import re
import unicodedata
from pathlib import Path
from typing import IO, Optional

import pandas as pd
from sqlalchemy import text, inspect as sa_inspect
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import engine
from app.models.orm_models import ImportedTable

logger = logging.getLogger(__name__)
settings = get_settings()

# Allowed extensions
_ALLOWED_EXT = {".csv"}

# Max file size in bytes
_MAX_BYTES = settings.max_upload_size_mb * 1024 * 1024

# Column name sanitisation
_UNSAFE_COL_CHARS = re.compile(r"[^\w]")
_SQL_RESERVED = {
    "select", "from", "where", "insert", "update", "delete",
    "drop", "create", "alter", "table", "index", "view",
    "order", "group", "by", "join", "on", "as", "and", "or",
    "not", "null", "true", "false", "primary", "key", "foreign",
}


class CSVImportError(Exception):
    pass


def _sanitise_name(name: str, prefix: str = "col") -> str:
    """Sanitise a column or table name for safe SQL use."""
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    name = _UNSAFE_COL_CHARS.sub("_", name).strip("_").lower()
    name = re.sub(r"_+", "_", name)
    if not name:
        name = prefix
    if name[0].isdigit():
        name = f"_{name}"
    if name in _SQL_RESERVED:
        name = f"{name}_col"
    return name


def _make_table_name(filename: str, existing_tables: set[str]) -> str:
    """Derive a unique, safe table name from the uploaded filename."""
    stem = Path(filename).stem
    base = _sanitise_name(stem, prefix="imported")
    base = f"csv_{base}"[:50]  # Prefix + truncate

    name = base
    counter = 1
    while name in existing_tables:
        name = f"{base}_{counter}"
        counter += 1
    return name


def _detect_dtype_sql(series: pd.Series) -> str:
    """Map a pandas dtype to a SQLite-compatible column type."""
    dtype = series.dtype
    if pd.api.types.is_integer_dtype(dtype):
        return "INTEGER"
    if pd.api.types.is_float_dtype(dtype):
        return "REAL"
    if pd.api.types.is_bool_dtype(dtype):
        return "INTEGER"
    if pd.api.types.is_datetime64_any_dtype(dtype):
        return "TEXT"  # Store as ISO8601 strings
    return "TEXT"


def import_csv(
    file_content: bytes,
    filename: str,
    db: Session,
) -> dict:
    """
    Import a CSV file into a new SQLite table.

    Parameters
    ----------
    file_content : bytes
        Raw bytes of the uploaded CSV file.
    filename : str
        Original filename (used for table name derivation).
    db : Session
        SQLAlchemy session (for recording the import).

    Returns
    -------
    dict with table_name, row_count, column_count, columns, etc.
    """
    # 1. Validate file size
    if len(file_content) > _MAX_BYTES:
        raise CSVImportError(
            f"File too large. Maximum allowed size is {settings.max_upload_size_mb} MB."
        )

    # 2. Validate extension
    ext = Path(filename).suffix.lower()
    if ext not in _ALLOWED_EXT:
        raise CSVImportError(
            f"Invalid file type {ext!r}. Only CSV files are accepted."
        )

    # 3. Parse CSV with pandas (never execute content)
    try:
        df = pd.read_csv(io.BytesIO(file_content), nrows=50001)
    except Exception as exc:
        raise CSVImportError(f"Failed to parse CSV: {exc}") from exc

    if df.empty:
        raise CSVImportError("The CSV file contains no data rows.")

    if len(df) > 50000:
        raise CSVImportError("CSV exceeds the 50,000 row limit.")

    # 4. Sanitise column names
    original_cols = list(df.columns)
    sanitised_cols = [_sanitise_name(str(c), prefix=f"col_{i}") for i, c in enumerate(original_cols)]

    # Ensure uniqueness
    seen: dict[str, int] = {}
    final_cols = []
    for col in sanitised_cols:
        if col in seen:
            seen[col] += 1
            final_cols.append(f"{col}_{seen[col]}")
        else:
            seen[col] = 0
            final_cols.append(col)
    df.columns = final_cols

    # 5. Determine table name (unique)
    inspector = sa_inspect(engine)
    existing = set(inspector.get_table_names())
    table_name = _make_table_name(filename, existing)

    # 6. Write to SQLite using pandas (safe — uses parameterised inserts internally)
    try:
        df.to_sql(table_name, con=engine, if_exists="fail", index=False)
    except Exception as exc:
        raise CSVImportError(f"Failed to write data to database: {exc}") from exc

    # 7. Record import in imported_tables
    col_info = [
        {
            "original_name": orig,
            "column_name": san,
            "data_type": _detect_dtype_sql(df[san]),
        }
        for orig, san in zip(original_cols, final_cols)
    ]

    imported = ImportedTable(
        original_filename=filename,
        table_name=table_name,
        row_count=len(df),
        column_count=len(final_cols),
        file_size_bytes=len(file_content),
        is_active=True,
    )
    db.add(imported)
    db.commit()
    db.refresh(imported)

    logger.info(
        "CSV imported: %r → table %r (%d rows, %d cols)",
        filename, table_name, len(df), len(final_cols),
    )

    return {
        "table_name": table_name,
        "original_filename": filename,
        "row_count": len(df),
        "column_count": len(final_cols),
        "columns": col_info,
        "message": f"Successfully imported {len(df):,} rows into table '{table_name}'.",
    }


def get_imported_tables(db: Session) -> list[dict]:
    """Return all active imported tables."""
    rows = db.execute(
        text("SELECT id, original_filename, table_name, row_count, column_count, created_at "
             "FROM imported_tables WHERE is_active = 1 ORDER BY created_at DESC")
    ).fetchall()
    return [
        {
            "id": r[0],
            "original_filename": r[1],
            "table_name": r[2],
            "row_count": r[3],
            "column_count": r[4],
            "created_at": str(r[5]),
        }
        for r in rows
    ]
