"""
QueryMind AI - Scheduled Reports & Anomaly Alert Engine
Executes scheduled SQL queries on a background cadence, generates 2-line AI
or data summaries, creates in-app notifications, and dispatches optional
Slack/Discord webhooks.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.orm_models import AlertNotification, ScheduledReport
from app.services.gemini_service import gemini_service
from app.services.query_executor import execute_query
from app.services.schema_service import get_schema

logger = logging.getLogger(__name__)


def compute_next_run(frequency: str, from_dt: Optional[datetime] = None) -> datetime:
    """Compute next scheduled UTC timestamp based on frequency."""
    base = from_dt or datetime.now(timezone.utc).replace(tzinfo=None)
    if frequency == "hourly":
        return base + timedelta(hours=1)
    if frequency == "weekly":
        return base + timedelta(days=7)
    return base + timedelta(days=1)


def _extract_primary_metric(rows: list) -> Optional[float]:
    """Return the first numeric value from the first result row, if any."""
    if not rows:
        return None
    for val in rows[0]:
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return float(val)
        try:
            if val is not None:
                return float(val)
        except (TypeError, ValueError):
            continue
    return None


def _build_summary(report: ScheduledReport, columns: list, rows: list, row_count: int) -> str:
    """Generate a concise 2-line AI summary or deterministic fallback."""
    if gemini_service.is_configured:
        try:
            prompt_q = f"Give a concise 2-line executive summary for scheduled report '{report.name}'."
            return gemini_service.generate_explanation(
                question=prompt_q,
                sql=report.sql_query,
                columns=columns,
                rows=rows,
                row_count=row_count,
            )
        except Exception as exc:
            logger.warning("Gemini summary fallback for report %d: %s", report.id, exc)

    if not rows:
        return f"Report '{report.name}' ran successfully and returned 0 rows."
    preview = ", ".join(f"{col}: {val}" for col, val in zip(columns[:3], rows[0][:3]))
    return f"Report '{report.name}' returned {row_count} row(s). Top result — {preview}."


def _dispatch_webhook(webhook_url: str, title: str, summary: str, severity: str) -> None:
    """Best-effort Slack / Discord compatible webhook dispatch."""
    if not webhook_url or not webhook_url.startswith(("http://", "https://")):
        return
    icon = "🚨" if severity == "anomaly" else "📊"
    text_msg = f"{icon} **{title}**\n{summary}"
    try:
        with httpx.Client(timeout=5.0) as client:
            # Payload compatible with both Slack ('text') and Discord ('content')
            client.post(webhook_url, json={"text": text_msg, "content": text_msg})
    except Exception as exc:
        logger.warning("Webhook delivery failed for %s: %s", webhook_url[:40], exc)


def execute_scheduled_report(report: ScheduledReport, db: Session) -> Optional[AlertNotification]:
    """Run a single scheduled report, evaluate threshold, and emit notification."""
    schema = get_schema(db, include_imported=True)
    imported_names = {
        t["table_name"] for t in schema
        if t["table_name"] not in {"customers", "products", "orders", "order_items"}
    }

    exec_res = execute_query(report.sql_query, max_rows=100, extra_allowed_tables=imported_names)
    columns = exec_res["columns"]
    rows = exec_res["rows"]
    row_count = exec_res["row_count"]

    metric_val = _extract_primary_metric(rows)
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    triggered = True
    severity = "info"
    title_prefix = "Scheduled Report"

    if report.condition_type == "below" and report.threshold_value is not None:
        triggered = metric_val is not None and metric_val < report.threshold_value
        severity = "anomaly"
        title_prefix = f"Anomaly Alert (< {report.threshold_value:g})"
    elif report.condition_type == "above" and report.threshold_value is not None:
        triggered = metric_val is not None and metric_val > report.threshold_value
        severity = "anomaly"
        title_prefix = f"Threshold Alert (> {report.threshold_value:g})"

    summary = _build_summary(report, columns, rows, row_count)
    report.last_run_at = now
    report.next_run_at = compute_next_run(report.frequency, now)
    report.last_summary = summary

    notification = None
    if triggered:
        title = f"{title_prefix}: {report.name}"
        notification = AlertNotification(
            user_id=report.user_id,
            report_id=report.id,
            title=title,
            summary=summary,
            severity=severity,
            metric_value=metric_val,
            is_read=False,
            created_at=now,
        )
        db.add(notification)
        if report.webhook_url:
            _dispatch_webhook(report.webhook_url, title, summary, severity)

    db.commit()
    if notification:
        db.refresh(notification)
    return notification


async def scheduler_loop() -> None:
    """Background asyncio loop checking due scheduled reports every 60 seconds."""
    logger.info("Scheduled Reports background loop started.")
    while True:
        try:
            await asyncio.sleep(60)
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            db = SessionLocal()
            try:
                due_reports = (
                    db.query(ScheduledReport)
                    .filter(
                        ScheduledReport.is_active == True,
                        ScheduledReport.next_run_at != None,
                        ScheduledReport.next_run_at <= now,
                    )
                    .all()
                )
                for rep in due_reports:
                    try:
                        execute_scheduled_report(rep, db)
                        logger.info("Executed due scheduled report id=%d", rep.id)
                    except Exception as exc:
                        logger.error("Failed scheduled report id=%d: %s", rep.id, exc)
            finally:
                db.close()
        except asyncio.CancelledError:
            logger.info("Scheduled Reports background loop stopped.")
            break
        except Exception as exc:
            logger.error("Scheduler loop error: %s", exc)
