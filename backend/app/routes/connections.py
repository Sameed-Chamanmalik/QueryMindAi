"""
QueryMind AI - External Database Connection Routes
Allows users to connect external databases (PostgreSQL, MySQL, Supabase, Neon, SQLite)
and query them via the natural language to SQL engine.
"""
import logging
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import create_engine, inspect, text as sa_text
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.orm_models import DatabaseConnection, User
from app.routes.auth import get_current_user
from app.schemas.schemas import (
    ConnectionTestRequest,
    DatabaseConnectionCreate,
    DatabaseConnectionResponse,
)
from app.utils.db_crypto import encrypt_connection_string, decrypt_connection_string

router = APIRouter(prefix="/connections", tags=["Connections"])
logger = logging.getLogger(__name__)


def _sanitize_conn_url(conn_str: str) -> str:
    """Normalize custom protocols (e.g. supabase://, postgres://)."""
    s = conn_str.strip()
    if s.startswith("supabase://"):
        s = s.replace("supabase://", "postgresql://", 1)
    elif s.startswith("postgres://"):
        s = s.replace("postgres://", "postgresql://", 1)
    return s


def _test_connection(conn_str: str) -> dict:
    """Test connecting and running a lightweight ping query."""
    normalized = _sanitize_conn_url(conn_str)
    try:
        engine = create_engine(
            normalized,
            connect_args={"connect_timeout": 5} if "sqlite" not in normalized else {},
            pool_pre_ping=True,
        )
        with engine.connect() as conn:
            conn.execute(sa_text("SELECT 1"))
        engine.dispose()
        return {"success": True, "error": None}
    except Exception as exc:
        return {"success": False, "error": str(exc)[:250]}


def _inspect_remote_schema(conn_str: str) -> list:
    """Inspect tables and columns from the specified database connection."""
    normalized = _sanitize_conn_url(conn_str)
    engine = create_engine(
        normalized,
        connect_args={"connect_timeout": 8} if "sqlite" not in normalized else {},
    )
    try:
        inspector = inspect(engine)
        table_names = inspector.get_table_names()
        schema_data = []
        for tbl in table_names:
            cols = []
            for c in inspector.get_columns(tbl):
                cols.append({
                    "name": c["name"],
                    "type": str(c["type"]),
                    "nullable": c.get("nullable", True),
                })
            schema_data.append({"table_name": tbl, "columns": cols})
        return schema_data
    finally:
        engine.dispose()


@router.post("/test")
def test_connection_endpoint(payload: ConnectionTestRequest):
    """Test a database connection string before saving."""
    result = _test_connection(payload.connection_string)
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Connection failed: {result['error']}",
        )
    return {"success": True, "message": "Connection verified successfully!"}


@router.post("", response_model=DatabaseConnectionResponse, status_code=status.HTTP_201_CREATED)
def add_connection(
    payload: DatabaseConnectionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save and verify a new external database connection."""
    test = _test_connection(payload.connection_string)
    if not test["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot connect to database: {test['error']}",
        )

    encrypted = encrypt_connection_string(payload.connection_string)
    conn = DatabaseConnection(
        user_id=current_user.id,
        name=payload.name.strip(),
        db_type=payload.db_type.lower(),
        connection_string_encrypted=encrypted,
        is_active=True,
        is_verified=True,
        last_tested_at=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
    )
    db.add(conn)
    db.commit()
    db.refresh(conn)
    logger.info("User %s added connection '%s' (%s)", current_user.email, conn.name, conn.db_type)
    return DatabaseConnectionResponse.model_validate(conn)


@router.get("", response_model=List[DatabaseConnectionResponse])
def list_connections(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all active saved database connections for the current user."""
    conns = (
        db.query(DatabaseConnection)
        .filter(
            DatabaseConnection.user_id == current_user.id,
            DatabaseConnection.is_active == True,
        )
        .order_by(DatabaseConnection.created_at.desc())
        .all()
    )
    return [DatabaseConnectionResponse.model_validate(c) for c in conns]


@router.get("/{conn_id}/schema")
def get_connection_schema(
    conn_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Inspect schema for a saved external connection."""
    conn = db.query(DatabaseConnection).filter(
        DatabaseConnection.id == conn_id,
        DatabaseConnection.user_id == current_user.id,
        DatabaseConnection.is_active == True,
    ).first()
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found.")

    try:
        conn_str = decrypt_connection_string(conn.connection_string_encrypted)
        tables = _inspect_remote_schema(conn_str)
        return {
            "connection_id": conn.id,
            "name": conn.name,
            "db_type": conn.db_type,
            "tables": tables,
        }
    except Exception as exc:
        logger.error("Failed to inspect schema for connection %d: %s", conn_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Schema inspection failed: {str(exc)[:200]}",
        )


@router.delete("/{conn_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_connection(
    conn_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Soft delete an external database connection."""
    conn = db.query(DatabaseConnection).filter(
        DatabaseConnection.id == conn_id,
        DatabaseConnection.user_id == current_user.id,
    ).first()
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found.")
    conn.is_active = False
    db.commit()
    logger.info("User %s deleted connection %d", current_user.email, conn_id)
