"""
QueryMind AI - Multi-Turn Conversation Session Routes
Tracks conversation state and provides historical context to Gemini for follow-up questions.
"""
import logging
import secrets
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.orm_models import ConversationSession, QueryHistory, User
from app.routes.auth import get_optional_current_user
from app.schemas.schemas import ConversationSessionResponse, ConversationTurn

router = APIRouter(prefix="/conversations", tags=["Conversations"])
logger = logging.getLogger(__name__)

MAX_CONTEXT_TURNS = 5


@router.post("/start", response_model=ConversationSessionResponse)
def start_conversation(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Start a new multi-turn conversation session."""
    token = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    session = ConversationSession(
        user_id=current_user.id if current_user else None,
        session_token=token,
        title="New Conversation",
        created_at=now,
        last_active_at=now,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return ConversationSessionResponse(
        session_token=session.session_token,
        title=session.title,
        created_at=str(session.created_at),
        last_active_at=str(session.last_active_at),
        turns=[],
    )


@router.get("/{session_token}/history", response_model=ConversationSessionResponse)
def get_session_history(session_token: str, db: Session = Depends(get_db)):
    """Retrieve all turns for a specific conversation session."""
    session = db.query(ConversationSession).filter(
        ConversationSession.session_token == session_token
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Conversation session not found.")

    queries = (
        db.query(QueryHistory)
        .filter(QueryHistory.session_id == session.id)
        .order_by(QueryHistory.created_at.asc())
        .all()
    )

    turns = [
        ConversationTurn(
            id=q.id,
            question=q.user_question,
            sql=q.generated_sql,
            explanation=q.ai_explanation,
            status=q.status,
            created_at=str(q.created_at),
        )
        for q in queries
    ]

    return ConversationSessionResponse(
        session_token=session.session_token,
        title=session.title,
        created_at=str(session.created_at),
        last_active_at=str(session.last_active_at),
        turns=turns,
    )


@router.get("", response_model=List[ConversationSessionResponse])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """List recent conversation sessions for the authenticated user."""
    if not current_user:
        return []
    sessions = (
        db.query(ConversationSession)
        .filter(ConversationSession.user_id == current_user.id)
        .order_by(ConversationSession.last_active_at.desc())
        .limit(20)
        .all()
    )
    return [
        ConversationSessionResponse(
            session_token=s.session_token,
            title=s.title,
            created_at=str(s.created_at),
            last_active_at=str(s.last_active_at),
        )
        for s in sessions
    ]


def get_conversation_context(session_id: int, db: Session) -> list:
    """Helper: Retrieve last N successful turns for Gemini prompt context."""
    recent_turns = (
        db.query(QueryHistory)
        .filter(
            QueryHistory.session_id == session_id,
            QueryHistory.status == "success",
        )
        .order_by(QueryHistory.created_at.desc())
        .limit(MAX_CONTEXT_TURNS)
        .all()
    )
    return [
        {
            "question": t.user_question,
            "sql": t.generated_sql or "",
            "explanation": t.ai_explanation or "",
        }
        for t in reversed(recent_turns)
    ]
