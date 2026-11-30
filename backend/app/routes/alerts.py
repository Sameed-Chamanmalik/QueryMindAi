"""
QueryMind AI - Scheduled Reports & Anomaly Alerts Routes
"""
import logging
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.orm_models import AlertNotification, ScheduledReport, User
from app.routes.auth import get_current_user
from app.schemas.schemas import (
    AlertNotificationResponse,
    ScheduledReportCreate,
    ScheduledReportResponse,
)
from app.services.scheduler_service import compute_next_run, execute_scheduled_report
from app.services.schema_service import get_schema
from app.services.sql_validator import SQLValidationError, validate_sql

router = APIRouter(prefix="/alerts", tags=["Alerts & Schedules"])
logger = logging.getLogger(__name__)


@router.post("/reports", response_model=ScheduledReportResponse, status_code=status.HTTP_201_CREATED)
def create_scheduled_report(
    payload: ScheduledReportCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new scheduled report or anomaly alert after validating its SQL."""
    schema = get_schema(db, include_imported=True)
    imported_names = {
        t["table_name"] for t in schema
        if t["table_name"] not in {"customers", "products", "orders", "order_items"}
    }
    try:
        validated_sql = validate_sql(payload.sql_query, extra_allowed_tables=imported_names)
    except SQLValidationError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid SQL for schedule: {exc}")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    freq = payload.frequency if payload.frequency in ("hourly", "daily", "weekly") else "daily"
    cond = payload.condition_type if payload.condition_type in ("always", "below", "above") else "always"

    report = ScheduledReport(
        user_id=current_user.id,
        dashboard_id=payload.dashboard_id,
        name=payload.name.strip(),
        sql_query=validated_sql,
        frequency=freq,
        schedule_time=payload.schedule_time.strip() or "09:00",
        condition_type=cond,
        threshold_value=payload.threshold_value,
        webhook_url=payload.webhook_url.strip() if payload.webhook_url else None,
        is_active=True,
        next_run_at=compute_next_run(freq, now),
        created_at=now,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    logger.info("User %s created scheduled report '%s' (%s)", current_user.email, report.name, freq)
    return ScheduledReportResponse.model_validate(report)


@router.get("/reports", response_model=List[ScheduledReportResponse])
def list_scheduled_reports(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all scheduled reports for the current user."""
    reports = (
        db.query(ScheduledReport)
        .filter(ScheduledReport.user_id == current_user.id)
        .order_by(ScheduledReport.created_at.desc())
        .all()
    )
    return [ScheduledReportResponse.model_validate(r) for r in reports]


@router.post("/reports/{report_id}/run")
def run_report_now(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Immediately execute a scheduled report and evaluate alert conditions."""
    report = (
        db.query(ScheduledReport)
        .filter(ScheduledReport.id == report_id, ScheduledReport.user_id == current_user.id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=404, detail="Scheduled report not found.")

    try:
        notif = execute_scheduled_report(report, db)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Report execution failed: {exc}")

    return {
        "executed": True,
        "triggered_alert": notif is not None,
        "summary": report.last_summary,
        "notification": AlertNotificationResponse.model_validate(notif) if notif else None,
    }


@router.patch("/reports/{report_id}/toggle", response_model=ScheduledReportResponse)
def toggle_scheduled_report(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Pause or resume a scheduled report."""
    report = (
        db.query(ScheduledReport)
        .filter(ScheduledReport.id == report_id, ScheduledReport.user_id == current_user.id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=404, detail="Scheduled report not found.")
    report.is_active = not report.is_active
    db.commit()
    db.refresh(report)
    return ScheduledReportResponse.model_validate(report)


@router.delete("/reports/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scheduled_report(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete a scheduled report."""
    report = (
        db.query(ScheduledReport)
        .filter(ScheduledReport.id == report_id, ScheduledReport.user_id == current_user.id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=404, detail="Scheduled report not found.")
    db.delete(report)
    db.commit()


@router.get("/notifications")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get user's in-app alert notifications and unread count."""
    items = (
        db.query(AlertNotification)
        .filter(AlertNotification.user_id == current_user.id)
        .order_by(AlertNotification.created_at.desc())
        .limit(30)
        .all()
    )
    unread_count = (
        db.query(AlertNotification)
        .filter(AlertNotification.user_id == current_user.id, AlertNotification.is_read == False)
        .count()
    )
    return {
        "unread_count": unread_count,
        "items": [AlertNotificationResponse.model_validate(n) for n in items],
    }


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mark a notification as read."""
    notif = (
        db.query(AlertNotification)
        .filter(AlertNotification.id == notif_id, AlertNotification.user_id == current_user.id)
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mark all notifications for the current user as read."""
    db.query(AlertNotification).filter(
        AlertNotification.user_id == current_user.id,
        AlertNotification.is_read == False,
    ).update({"is_read": True})
    db.commit()
    return {"ok": True}
