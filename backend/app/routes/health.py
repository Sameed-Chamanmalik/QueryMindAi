"""
QueryMind AI - Health & Dashboard Routes
"""
import logging
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import HealthResponse, DashboardOverview
from app.services.analytics_service import get_dashboard_overview
from app.services.gemini_service import gemini_service
from app.config import get_settings

router = APIRouter()
logger = logging.getLogger(__name__)
settings = get_settings()


@router.get("/health", response_model=HealthResponse, tags=["Health"])
def health_check(db: Session = Depends(get_db)):
    """Check application health — database connectivity and Gemini API status."""
    db_status = "connected"
    try:
        from sqlalchemy import text
        db.execute(text("SELECT 1"))
    except Exception as exc:
        db_status = f"error: {exc}"

    return HealthResponse(
        status="ok",
        version=settings.app_version,
        database=db_status,
        gemini_configured=gemini_service.is_configured,
    )


@router.get("/dashboard/overview", response_model=DashboardOverview, tags=["Dashboard"])
def dashboard_overview(db: Session = Depends(get_db)):
    """
    Return real-time KPIs, charts data, and recent queries from the database.
    All values are computed from actual records — never hardcoded.
    """
    data = get_dashboard_overview(db)
    return DashboardOverview(**data)
