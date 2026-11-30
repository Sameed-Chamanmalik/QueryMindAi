"""
QueryMind AI - Export & Share Routes
Provides one-click export for query results:
- CSV
- Excel (.xlsx)
- PDF Summary Report
- Public Shareable Link
"""
import csv
import io
import json
import logging
import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db, read_only_engine
from app.models.orm_models import QueryHistory, User
from app.routes.auth import get_optional_current_user

router = APIRouter(prefix="/export", tags=["Export & Share"])
logger = logging.getLogger(__name__)


def _get_history_record(query_id: int, db: Session) -> dict:
    row = db.execute(
        text("""
            SELECT id, user_question, generated_sql, sql_explanation,
                   ai_explanation, status, row_count, chart_type, created_at, share_token
            FROM query_history WHERE id = :id
        """),
        {"id": query_id},
    ).fetchone()

    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Query record not found.")

    return {
        "id": row[0],
        "user_question": row[1],
        "generated_sql": row[2],
        "sql_explanation": row[3],
        "ai_explanation": row[4],
        "status": row[5],
        "row_count": row[6],
        "chart_type": row[7],
        "created_at": str(row[8]),
        "share_token": row[9],
    }


def _fetch_query_data(generated_sql: str) -> tuple[list, list]:
    if not generated_sql:
        return [], []
    with read_only_engine.connect() as conn:
        res = conn.execute(text(generated_sql))
        cols = list(res.keys())
        rows = [list(r) for r in res.fetchmany(1000)]
        return cols, rows


@router.get("/query/{query_id}/csv")
def export_csv(
    query_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Download query result dataset as standard CSV."""
    record = _get_history_record(query_id, db)
    if not record["generated_sql"]:
        raise HTTPException(status_code=400, detail="This query has no executable SQL.")

    columns, rows = _fetch_query_data(record["generated_sql"])

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(columns)
    for row in rows:
        writer.writerow([str(v) if v is not None else "" for v in row])

    csv_data = output.getvalue()
    filename = f"querymind_export_{query_id}.csv"
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/query/{query_id}/excel")
def export_excel(
    query_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Download query result dataset as styled Excel (.xlsx). Falls back to CSV if openpyxl not installed."""
    record = _get_history_record(query_id, db)
    columns, rows = _fetch_query_data(record["generated_sql"])

    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Query Data"

        # Headers
        header_fill = PatternFill("solid", fgColor="6366F1")
        header_font = Font(bold=True, color="FFFFFF")
        for c_idx, col in enumerate(columns, 1):
            cell = ws.cell(row=1, column=c_idx, value=col)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")

        # Rows
        for r_idx, row in enumerate(rows, 2):
            for c_idx, val in enumerate(row, 1):
                ws.cell(row=r_idx, column=c_idx, value=val)

        # Meta sheet
        ws_meta = wb.create_sheet("Summary & Insights")
        meta_items = [
            ("Question", record["user_question"]),
            ("Generated SQL", record["generated_sql"]),
            ("AI Business Insights", record["ai_explanation"] or "N/A"),
            ("Export Timestamp", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
            ("Rows Exported", len(rows)),
        ]
        for idx, (label, val) in enumerate(meta_items, 1):
            c1 = ws_meta.cell(row=idx, column=1, value=label)
            c1.font = Font(bold=True)
            ws_meta.cell(row=idx, column=2, value=str(val))

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        filename = f"querymind_export_{query_id}.xlsx"
        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ImportError:
        # Fallback to CSV format with Excel MIME type
        return export_csv(query_id, db, current_user)


@router.get("/query/{query_id}/pdf")
def export_pdf(
    query_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Download clean 1-page PDF summary report."""
    record = _get_history_record(query_id, db)
    columns, rows = _fetch_query_data(record["generated_sql"])

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable

        output = io.BytesIO()
        doc = SimpleDocTemplate(output, pagesize=A4, rightMargin=1.5*cm, leftMargin=1.5*cm, topMargin=1.5*cm, bottomMargin=1.5*cm)
        styles = getSampleStyleSheet()

        PURPLE = colors.HexColor("#6366F1")
        DARK = colors.HexColor("#0F172A")
        GRAY = colors.HexColor("#64748B")

        title_s = ParagraphStyle("title", fontSize=18, textColor=PURPLE, fontName="Helvetica-Bold", spaceAfter=4)
        sub_s = ParagraphStyle("sub", fontSize=9, textColor=GRAY, fontName="Helvetica", spaceAfter=10)
        h2_s = ParagraphStyle("h2", fontSize=12, textColor=DARK, fontName="Helvetica-Bold", spaceBefore=10, spaceAfter=4)
        body_s = ParagraphStyle("body", fontSize=9, textColor=DARK, fontName="Helvetica", spaceAfter=6, leading=13)
        code_s = ParagraphStyle("code", fontSize=8, textColor=DARK, fontName="Courier", backColor=colors.HexColor("#F1F5F9"), borderPadding=4, spaceAfter=8, leading=11)

        story = [
            Paragraph("QueryMind AI — Business Analysis Report", title_s),
            Paragraph(f"Generated on {datetime.now(timezone.utc).strftime('%B %d, %Y at %H:%M UTC')}", sub_s),
            HRFlowable(width="100%", thickness=1, color=PURPLE, spaceAfter=10),
            Paragraph("Business Question", h2_s),
            Paragraph(record["user_question"], body_s),
        ]

        if record["generated_sql"]:
            story.extend([
                Paragraph("Generated SQL Query", h2_s),
                Paragraph(record["generated_sql"].replace("\n", "<br/>"), code_s),
            ])

        if record["ai_explanation"]:
            story.extend([
                Paragraph("AI Insights & Interpretation", h2_s),
                Paragraph(record["ai_explanation"][:1200], body_s),
            ])

        if columns and rows:
            preview_rows = rows[:15]
            story.append(Paragraph(f"Data Preview (Top {len(preview_rows)} rows)", h2_s))
            tdata = [columns] + [[str(v) if v is not None else "" for v in r] for r in preview_rows]
            tbl = Table(tdata, repeatRows=1)
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), PURPLE),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 3),
            ]))
            story.append(tbl)

        story.extend([
            Spacer(1, 15),
            HRFlowable(width="100%", thickness=0.5, color=GRAY),
            Paragraph("Confidential · Generated by QueryMind AI Analytics Engine", sub_s),
        ])

        doc.build(story)
        output.seek(0)

        filename = f"querymind_report_{query_id}.pdf"
        return StreamingResponse(
            output,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ImportError:
        # Fallback to plain text report if reportlab is not installed
        report_text = f"""QUERYMIND AI — BUSINESS REPORT
Generated: {datetime.now(timezone.utc).isoformat()}
==================================================
QUESTION:
{record['user_question']}

GENERATED SQL:
{record['generated_sql']}

AI INSIGHTS:
{record['ai_explanation']}

DATA (first 20 rows):
{columns}
"""
        for r in rows[:20]:
            report_text += f"\n{r}"

        return Response(
            content=report_text,
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="querymind_report_{query_id}.txt"'},
        )


@router.post("/query/{query_id}/share")
def create_share_link(
    query_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Generate a shareable public read-only link for a query result."""
    record = _get_history_record(query_id, db)
    token = record["share_token"]
    if not token:
        token = secrets.token_urlsafe(16)
        db.execute(
            text("UPDATE query_history SET share_token = :t WHERE id = :id"),
            {"t": token, "id": query_id},
        )
        db.commit()

    return {
        "share_token": token,
        "share_url": f"/api/export/share/{token}",
        "message": "Share link ready. Anyone with this link can view the result and chart.",
    }


@router.get("/share/{token}")
def get_shared_query(token: str, db: Session = Depends(get_db)):
    """Public read-only view of a shared query result."""
    row = db.execute(
        text("""
            SELECT id, user_question, generated_sql, sql_explanation,
                   ai_explanation, status, row_count, chart_type, created_at
            FROM query_history WHERE share_token = :t
        """),
        {"t": token},
    ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Shared query link expired or not found.")

    record = {
        "id": row[0],
        "question": row[1],
        "sql": row[2],
        "sql_explanation": row[3],
        "ai_explanation": row[4],
        "status": row[5],
        "row_count": row[6],
        "chart_type": row[7],
        "created_at": str(row[8]),
    }

    cols, rows = _fetch_query_data(record["sql"])
    record["columns"] = cols
    record["rows"] = rows
    return record
