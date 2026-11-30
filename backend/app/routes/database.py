"""
QueryMind AI - Database Explorer Routes
"""
import logging
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import SchemaResponse
from app.services.schema_service import get_schema

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/database/tables", tags=["Database"])
def list_tables(db: Session = Depends(get_db)):
    """List available tables (business + imported) with row counts."""
    schema = get_schema(db, include_imported=True)
    return {
        "tables": [
            {
                "table_name": t["table_name"],
                "row_count": t["row_count"],
                "column_count": len(t["columns"]),
            }
            for t in schema
        ]
    }


@router.get("/database/schema", response_model=SchemaResponse, tags=["Database"])
def get_full_schema(db: Session = Depends(get_db)):
    """
    Return full schema including columns, types, relationships, and sample rows.
    Used by the Database Explorer UI and internally for AI prompt construction.
    """
    schema = get_schema(db, include_imported=True)
    return SchemaResponse(tables=schema)
