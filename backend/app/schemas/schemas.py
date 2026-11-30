"""
QueryMind AI - Pydantic Schemas
Request/response models for the FastAPI layer.
"""
from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, Field, field_validator


# ── Health ───────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
    gemini_configured: bool


# ── Dashboard ────────────────────────────────────────────────────────────────

class DashboardOverview(BaseModel):
    total_revenue: float
    total_orders: int
    total_customers: int
    average_order_value: float
    revenue_by_month: List[dict]
    top_products: List[dict]
    sales_by_region: List[dict]
    recent_queries: List[dict]
    orders_by_status: List[dict]


# ── Database Explorer ────────────────────────────────────────────────────────

class ColumnInfo(BaseModel):
    name: str
    type: str
    nullable: bool
    primary_key: bool
    foreign_key: Optional[str] = None


class TableInfo(BaseModel):
    table_name: str
    row_count: int
    columns: List[ColumnInfo]
    sample_rows: List[dict]


class SchemaResponse(BaseModel):
    tables: List[TableInfo]


# ── AI Query ─────────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000, description="Natural language question")
    max_rows: Optional[int] = Field(None, ge=1, le=1000)
    session_token: Optional[str] = Field(None, description="Conversation session token for multi-turn chat")
    connection_id: Optional[int] = Field(None, description="External database connection ID if querying external DB")

    @field_validator("question")
    @classmethod
    def question_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Question must not be empty")
        return v


class QueryResponse(BaseModel):
    id: int
    question: str
    sql: str
    sql_explanation: str
    ai_explanation: str
    columns: List[str]
    rows: List[List[Any]]
    row_count: int
    chart_type: str
    chart_config: Optional[dict] = None
    execution_duration_ms: int
    status: str


class QueryErrorResponse(BaseModel):
    id: Optional[int] = None
    question: str
    status: str
    error: str
    error_type: str


# ── Query History ─────────────────────────────────────────────────────────────

class QueryHistoryItem(BaseModel):
    id: int
    user_question: str
    generated_sql: Optional[str]
    status: str
    row_count: int
    execution_duration_ms: int
    chart_type: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class QueryHistoryDetail(QueryHistoryItem):
    sql_explanation: Optional[str]
    ai_explanation: Optional[str]
    error_message: Optional[str]


# ── CSV Import ────────────────────────────────────────────────────────────────

class ImportResponse(BaseModel):
    table_name: str
    original_filename: str
    row_count: int
    column_count: int
    columns: List[dict]
    message: str


class ImportedTableInfo(BaseModel):
    id: int
    original_filename: str
    table_name: str
    row_count: int
    column_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


# ── User Authentication & Multi-Tenancy ──────────────────────────────────────

class UserRoleEnum(str):
    admin = "admin"
    viewer = "viewer"


class UserRegister(BaseModel):
    email: str = Field(..., min_length=5, max_length=150)
    password: str = Field(..., min_length=8, max_length=100)
    full_name: str = Field(..., min_length=2, max_length=100)
    role: Optional[str] = "viewer"


class UserLogin(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8, max_length=100)


class InviteUserRequest(BaseModel):
    email: str
    full_name: str
    role: str = "viewer"


# ── Saved Dashboards (Pinned KPIs) ───────────────────────────────────────────

class SavedDashboardCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    question: str
    sql_query: str
    chart_type: str = "bar"
    chart_config: Optional[dict] = None  # Raw dict; serialized to JSON on save


class SavedDashboardResponse(BaseModel):
    id: int
    user_id: int
    title: str
    question: str
    sql_query: str
    chart_type: str
    chart_config_json: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Database Connections (Feature 2) ─────────────────────────────────────────

class ConnectionTestRequest(BaseModel):
    db_type: str = "postgresql"
    connection_string: str


class DatabaseConnectionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    db_type: str = "postgresql"
    connection_string: str = Field(..., min_length=10)


class DatabaseConnectionResponse(BaseModel):
    id: int
    name: str
    db_type: str
    is_active: bool
    is_verified: bool
    last_tested_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Multi-Turn Conversations (Feature 5) ─────────────────────────────────────

class ConversationTurn(BaseModel):
    id: int
    question: str
    sql: Optional[str] = None
    explanation: Optional[str] = None
    status: str
    created_at: str


class ConversationSessionResponse(BaseModel):
    session_token: str
    title: Optional[str] = "New Conversation"
    created_at: str
    last_active_at: str
    turns: Optional[List[ConversationTurn]] = None


# ── Scheduled Reports & Anomaly Alerts ───────────────────────────────────────

class ScheduledReportCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    sql_query: str = Field(..., min_length=5)
    dashboard_id: Optional[int] = None
    frequency: str = "daily"  # hourly | daily | weekly
    schedule_time: str = "09:00"
    condition_type: str = "always"  # always | below | above
    threshold_value: Optional[float] = None
    webhook_url: Optional[str] = None


class ScheduledReportResponse(BaseModel):
    id: int
    user_id: int
    dashboard_id: Optional[int] = None
    name: str
    sql_query: str
    frequency: str
    schedule_time: str
    condition_type: str
    threshold_value: Optional[float] = None
    webhook_url: Optional[str] = None
    is_active: bool
    last_run_at: Optional[datetime] = None
    next_run_at: Optional[datetime] = None
    last_summary: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AlertNotificationResponse(BaseModel):
    id: int
    report_id: Optional[int] = None
    title: str
    summary: str
    severity: str
    metric_value: Optional[float] = None
    is_read: bool
    created_at: datetime

    model_config = {"from_attributes": True}
