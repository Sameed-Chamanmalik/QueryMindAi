"""
QueryMind AI - AI Query Routes

Handles POST /api/query/ask — the core NL→SQL→Execute→Explain pipeline.
Also exposes query history endpoints.
"""
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.orm_models import QueryHistory, QueryStatus, ImportedTable, User, ConversationSession, DatabaseConnection
from app.schemas import (
    QueryRequest, QueryResponse, QueryErrorResponse,
    QueryHistoryItem, QueryHistoryDetail,
)
from app.services.gemini_service import gemini_service, sanitize_secret
from app.services.schema_service import get_schema
from app.services.query_executor import (
    execute_query, QueryTimeoutError, QueryExecutionError,
)
from app.services.sql_validator import SQLValidationError
from app.routes.auth import get_optional_current_user

router = APIRouter()
logger = logging.getLogger(__name__)


def _build_follow_up_questions(question: str, columns: list, chart_type: str) -> list[str]:
    """Generate 3 contextual, clickable follow-up questions for multi-turn exploration."""
    q_low = question.lower()
    suggestions = []

    if "month" not in q_low and "week" not in q_low and "day" not in q_low:
        suggestions.append("Filter this for the last 30 days only")
    else:
        suggestions.append("Compare this trend month-over-month")

    if "region" not in q_low and "city" not in q_low:
        suggestions.append("Break this down by region")
    elif "category" not in q_low:
        suggestions.append("Break this down by product category")

    if chart_type != "pie":
        suggestions.append("Show this as a pie chart")
    else:
        suggestions.append("Show only the top 5 results")

    if len(suggestions) < 3:
        suggestions.append("Which customers contributed the most to this?")

    return suggestions[:3]


def _build_chart_config(chart_type: str, columns: list, rows: list) -> Optional[dict]:
    """Build a Chart.js-compatible config dict from query results."""
    if not rows or not columns:
        return None

    labels = [str(row[0]) for row in rows]
    datasets = []

    if len(columns) >= 2:
        COLORS = [
            "rgba(99,102,241,0.8)", "rgba(16,185,129,0.8)", "rgba(245,158,11,0.8)",
            "rgba(239,68,68,0.8)", "rgba(59,130,246,0.8)", "rgba(236,72,153,0.8)",
            "rgba(14,165,233,0.8)", "rgba(168,85,247,0.8)",
        ]
        for i, col in enumerate(columns[1:], 0):
            values = []
            for row in rows:
                try:
                    values.append(float(row[i + 1]) if row[i + 1] is not None else 0)
                except (TypeError, ValueError):
                    values.append(0)
            datasets.append({
                "label": col,
                "data": values,
                "backgroundColor": COLORS[i % len(COLORS)],
                "borderColor": COLORS[i % len(COLORS)].replace("0.8", "1"),
                "borderWidth": 2,
                "tension": 0.3,
            })

    return {
        "type": chart_type if chart_type in ("bar", "line", "pie", "doughnut") else "bar",
        "data": {"labels": labels, "datasets": datasets},
        "options": {
            "responsive": True,
            "maintainAspectRatio": False,
            "plugins": {
                "legend": {"position": "top"},
                "tooltip": {"mode": "index", "intersect": False},
            },
        },
    }


@router.post("/query/ask", tags=["Query"])
def ask_question(
    request: QueryRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """
    Convert a natural language question into SQL, execute it, and explain the results.

    Pipeline:
    1. Retrieve live database schema (including imported tables)
    2. Send question + schema to Gemini → get SQL + chart suggestion
    3. Validate SQL with SQLGlot (safety engine)
    4. Execute validated SQL on read-only engine with timeout + row limit
    5. Send results to Gemini → get business explanation
    6. Store in query_history
    7. Return structured response
    """
    # Resolve conversation session if token provided
    session_obj = None
    if request.session_token:
        session_obj = db.query(ConversationSession).filter(
            ConversationSession.session_token == request.session_token
        ).first()

    history_entry = QueryHistory(
        user_question=request.question,
        user_id=current_user.id if current_user else None,
        session_id=session_obj.id if session_obj else None,
        status=QueryStatus.error.value,
        created_at=datetime.utcnow(),
    )
    db.add(history_entry)
    if session_obj:
        session_obj.last_active_at = datetime.utcnow()
    db.commit()
    db.refresh(history_entry)

    try:
        # --- Step 1: Get schema (business + imported tables) ---
        schema = get_schema(db, include_imported=True)

        # Collect imported table names for the validator allow-list
        imported_names = {
            t["table_name"] for t in schema
            if t["table_name"] not in {"customers", "products", "orders", "order_items"}
        }

        # --- Step 2: Fetch Conversation Context (Multi-Turn) ---
        conversation_context = []
        if session_obj:
            from app.routes.conversations import get_conversation_context
            conversation_context = get_conversation_context(session_obj.id, db)

        # --- Step 3: Generate SQL with Gemini ---
        ai_result = gemini_service.generate_sql(
            request.question,
            schema,
            conversation_context=conversation_context,
        )
        generated_sql = ai_result.get("sql", "").strip()
        sql_explanation = ai_result.get("sql_explanation", "")
        chart_type = ai_result.get("chart_type", "table")

        if not generated_sql:
            # Gemini couldn't generate SQL (ambiguous or unanswerable question)
            explanation_text = (
                ai_result.get("assumptions", "")
                or "The question could not be answered from the available data."
            )
            history_entry.status = QueryStatus.validation_failed.value
            history_entry.error_message = explanation_text
            history_entry.sql_explanation = sql_explanation
            db.commit()
            raise HTTPException(
                status_code=422,
                detail={
                    "type": "unanswerable",
                    "message": explanation_text,
                    "sql_explanation": sql_explanation,
                }
            )

        history_entry.generated_sql = generated_sql
        history_entry.sql_explanation = sql_explanation
        history_entry.chart_type = chart_type

        # --- Step 3 & 4: Validate + Execute ---
        exec_result = execute_query(
            generated_sql,
            max_rows=request.max_rows,
            extra_allowed_tables=imported_names,
        )

        columns = exec_result["columns"]
        rows = exec_result["rows"]
        row_count = exec_result["row_count"]
        duration_ms = exec_result["execution_duration_ms"]

        # --- Step 5: AI explanation of results ---
        ai_explanation = gemini_service.generate_explanation(
            question=request.question,
            sql=exec_result["sql_executed"],
            columns=columns,
            rows=rows,
            row_count=row_count,
        )

        # --- Step 6: Build chart config & follow-up pills ---
        chart_config = _build_chart_config(chart_type, columns, rows)
        follow_ups = _build_follow_up_questions(request.question, columns, chart_type)

        # --- Step 7: Persist to history ---
        history_entry.status = QueryStatus.success.value
        history_entry.ai_explanation = ai_explanation
        history_entry.row_count = row_count
        history_entry.execution_duration_ms = duration_ms
        db.commit()
        db.refresh(history_entry)

        return {
            "id": history_entry.id,
            "question": request.question,
            "sql": exec_result["sql_executed"],
            "sql_explanation": sql_explanation,
            "ai_explanation": ai_explanation,
            "columns": columns,
            "rows": rows,
            "row_count": row_count,
            "chart_type": chart_type,
            "chart_config": chart_config,
            "follow_up_questions": follow_ups,
            "execution_duration_ms": duration_ms,
            "status": "success",
        }

    except HTTPException:
        db.commit()
        raise

    except SQLValidationError as exc:
        history_entry.status = QueryStatus.validation_failed.value
        history_entry.error_message = str(exc)
        db.commit()
        raise HTTPException(
            status_code=400,
            detail={"type": "validation_error", "message": str(exc)},
        )

    except QueryTimeoutError as exc:
        history_entry.status = QueryStatus.timeout.value
        history_entry.error_message = str(exc)
        db.commit()
        raise HTTPException(
            status_code=408,
            detail={"type": "timeout", "message": str(exc)},
        )

    except QueryExecutionError as exc:
        history_entry.status = QueryStatus.error.value
        history_entry.error_message = str(exc)
        db.commit()
        raise HTTPException(
            status_code=500,
            detail={"type": "execution_error", "message": str(exc)},
        )

    except RuntimeError as exc:
        # Gemini API errors
        safe_msg = sanitize_secret(str(exc))
        history_entry.status = QueryStatus.error.value
        history_entry.error_message = safe_msg
        db.commit()
        raise HTTPException(
            status_code=503,
            detail={"type": "ai_error", "message": safe_msg},
        )

    except Exception as exc:
        logger.exception("Unexpected error handling query: %s", exc)
        safe_msg = sanitize_secret(f"Internal error: {exc}")
        history_entry.status = QueryStatus.error.value
        history_entry.error_message = safe_msg
        db.commit()
        raise HTTPException(
            status_code=500,
            detail={"type": "internal_error", "message": "An unexpected error occurred."},
        )


@router.get("/query/history", tags=["Query"])
def get_query_history(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """List query history with pagination, most recent first. Filtered per user when authenticated."""
    offset = (page - 1) * per_page

    if current_user:
        # Authenticated: show only this user's history
        total = db.execute(
            text("SELECT COUNT(*) FROM query_history WHERE user_id = :uid"),
            {"uid": current_user.id},
        ).scalar() or 0
        rows = db.execute(
            text("""
                SELECT id, user_question, status, row_count,
                       execution_duration_ms, chart_type, created_at
                FROM query_history
                WHERE user_id = :uid
                ORDER BY created_at DESC
                LIMIT :limit OFFSET :offset
            """),
            {"uid": current_user.id, "limit": per_page, "offset": offset},
        ).fetchall()
    else:
        # Anonymous: show all (demo mode)
        total = db.execute(text("SELECT COUNT(*) FROM query_history")).scalar() or 0
        rows = db.execute(
            text("""
                SELECT id, user_question, status, row_count,
                       execution_duration_ms, chart_type, created_at
                FROM query_history
                ORDER BY created_at DESC
                LIMIT :limit OFFSET :offset
            """),
            {"limit": per_page, "offset": offset},
        ).fetchall()

    items = [
        {
            "id": r[0],
            "user_question": r[1],
            "status": r[2],
            "row_count": r[3],
            "execution_duration_ms": r[4],
            "chart_type": r[5],
            "created_at": str(r[6]),
        }
        for r in rows
    ]
    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "items": items,
    }


@router.get("/query/history/{query_id}", tags=["Query"])
def get_query_detail(query_id: int, db: Session = Depends(get_db)):
    """Retrieve full details of a specific historical query."""
    row = db.execute(
        text("""
            SELECT id, user_question, generated_sql, sql_explanation,
                   ai_explanation, status, error_message, row_count,
                   execution_duration_ms, chart_type, created_at
            FROM query_history WHERE id = :id
        """),
        {"id": query_id},
    ).fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Query not found.")

    return {
        "id": row[0],
        "user_question": row[1],
        "generated_sql": row[2],
        "sql_explanation": row[3],
        "ai_explanation": row[4],
        "status": row[5],
        "error_message": row[6],
        "row_count": row[7],
        "execution_duration_ms": row[8],
        "chart_type": row[9],
        "created_at": str(row[10]),
    }
