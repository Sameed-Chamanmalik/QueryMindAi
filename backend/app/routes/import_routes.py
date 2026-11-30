"""
QueryMind AI - CSV Import Routes
"""
import logging
from fastapi import APIRouter, Depends, File, UploadFile, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import ImportResponse
from app.services.csv_import_service import import_csv, get_imported_tables, CSVImportError
from app.config import get_settings

router = APIRouter()
logger = logging.getLogger(__name__)
settings = get_settings()


@router.post("/import/csv", response_model=ImportResponse, tags=["Import"])
async def upload_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """
    Upload a CSV file and import it as a queryable database table.

    - Validates file type and size.
    - Sanitises column names.
    - Detects data types automatically.
    - Creates a new table with a unique name.
    - Records the import in imported_tables.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided.")

    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail="Only CSV files are accepted. Please upload a .csv file.",
        )

    content = await file.read()

    if len(content) > settings.max_upload_size_mb * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {settings.max_upload_size_mb} MB.",
        )

    try:
        result = import_csv(content, file.filename, db)
    except CSVImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        logger.exception("Unexpected error during CSV import: %s", exc)
        raise HTTPException(status_code=500, detail="CSV import failed due to an internal error.")

    return ImportResponse(**result)


@router.get("/import/status", tags=["Import"])
def import_status(db: Session = Depends(get_db)):
    """List all previously imported CSV datasets."""
    tables = get_imported_tables(db)
    return {"imported_tables": tables}
