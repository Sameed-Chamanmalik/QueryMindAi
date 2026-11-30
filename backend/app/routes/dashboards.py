"""
QueryMind AI - Saved Dashboards Routes

Endpoints for pinning/saving queries as named dashboards, per authenticated user.
"""
import json
import logging
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.orm_models import SavedDashboard, User
from app.routes.auth import get_current_user
from app.schemas.schemas import SavedDashboardCreate, SavedDashboardResponse

router = APIRouter(prefix="/dashboards", tags=["Dashboards"])
logger = logging.getLogger(__name__)


@router.post("", response_model=SavedDashboardResponse, status_code=status.HTTP_201_CREATED)
def save_dashboard(
    payload: SavedDashboardCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save a pinned query result as a named dashboard (requires authentication)."""
    dashboard = SavedDashboard(
        user_id=current_user.id,
        title=payload.title.strip(),
        question=payload.question.strip(),
        sql_query=payload.sql_query.strip(),
        chart_type=payload.chart_type or "table",
        chart_config_json=json.dumps(payload.chart_config) if payload.chart_config else None,
        created_at=datetime.now(timezone.utc),
    )
    db.add(dashboard)
    db.commit()
    db.refresh(dashboard)
    logger.info("User %s saved dashboard: %s", current_user.email, dashboard.title)
    return SavedDashboardResponse.model_validate(dashboard)


@router.get("", response_model=List[SavedDashboardResponse])
def list_dashboards(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all saved dashboards for the authenticated user, newest first."""
    dashboards = (
        db.query(SavedDashboard)
        .filter(SavedDashboard.user_id == current_user.id)
        .order_by(SavedDashboard.created_at.desc())
        .all()
    )
    return [SavedDashboardResponse.model_validate(d) for d in dashboards]


@router.delete("/{dashboard_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dashboard(
    dashboard_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a saved dashboard (only the owner can delete)."""
    dashboard = (
        db.query(SavedDashboard)
        .filter(
            SavedDashboard.id == dashboard_id,
            SavedDashboard.user_id == current_user.id,
        )
        .first()
    )
    if not dashboard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dashboard not found or you do not have permission to delete it.",
        )
    db.delete(dashboard)
    db.commit()
    logger.info("User %s deleted dashboard id=%d", current_user.email, dashboard_id)


@router.get("/{dashboard_id}/data")
def get_live_dashboard_data(
    dashboard_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Re-execute the pinned dashboard's SQL safely and return live chart data."""
    dashboard = (
        db.query(SavedDashboard)
        .filter(
            SavedDashboard.id == dashboard_id,
            SavedDashboard.user_id == current_user.id,
        )
        .first()
    )
    if not dashboard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dashboard not found.",
        )

    from app.routes.query import _build_chart_config
    from app.services.query_executor import execute_query
    from app.services.schema_service import get_schema

    schema = get_schema(db, include_imported=True)
    imported_names = {
        t["table_name"] for t in schema
        if t["table_name"] not in {"customers", "products", "orders", "order_items"}
    }

    try:
        exec_res = execute_query(
            dashboard.sql_query,
            max_rows=100,
            extra_allowed_tables=imported_names,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to refresh dashboard: {exc}")

    columns = exec_res["columns"]
    rows = exec_res["rows"]
    chart_config = _build_chart_config(dashboard.chart_type, columns, rows)

    return {
        "id": dashboard.id,
        "chart_type": dashboard.chart_type,
        "columns": columns,
        "rows": rows,
        "row_count": exec_res["row_count"],
        "chart_config": chart_config,
    }
