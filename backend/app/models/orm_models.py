"""
QueryMind AI - ORM Models
SQLAlchemy table definitions for the e-commerce sample database
and application-level tables (QueryHistory).

NOTE: All sample customer/order data is SYNTHETIC DEMO DATA —
      not real customer information.
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, DateTime,
    ForeignKey, Enum, Text, Boolean, Index,
)
from sqlalchemy.orm import relationship
import enum

from app.database import Base


# ── Business domain tables ──────────────────────────────────────────────────

class Customer(Base):
    __tablename__ = "customers"

    customer_id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(200), nullable=False, unique=True, index=True)
    city = Column(String(100))
    region = Column(String(50))
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    orders = relationship("Order", back_populates="customer")

    def __repr__(self):
        return f"<Customer id={self.customer_id} name={self.name!r}>"


class Product(Base):
    __tablename__ = "products"

    product_id = Column(Integer, primary_key=True, index=True)
    product_name = Column(String(200), nullable=False)
    category = Column(String(100), nullable=False, index=True)
    price = Column(Float, nullable=False)
    stock = Column(Integer, default=0, nullable=False)

    order_items = relationship("OrderItem", back_populates="product")

    def __repr__(self):
        return f"<Product id={self.product_id} name={self.product_name!r}>"


class OrderStatus(str, enum.Enum):
    pending = "pending"
    processing = "processing"
    shipped = "shipped"
    delivered = "delivered"
    cancelled = "cancelled"


class Order(Base):
    __tablename__ = "orders"

    order_id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.customer_id"), nullable=False, index=True)
    order_date = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    status = Column(String(20), default=OrderStatus.pending.value, nullable=False)
    total_amount = Column(Float, nullable=False, default=0.0)

    customer = relationship("Customer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_orders_date_status", "order_date", "status"),
    )

    def __repr__(self):
        return f"<Order id={self.order_id} customer={self.customer_id} total={self.total_amount}>"


class OrderItem(Base):
    __tablename__ = "order_items"

    item_id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.order_id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.product_id"), nullable=False, index=True)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Float, nullable=False)

    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")

    def __repr__(self):
        return f"<OrderItem id={self.item_id} order={self.order_id} product={self.product_id}>"


# ── Application tables ───────────────────────────────────────────────────────

class UserRole(str, enum.Enum):
    admin = "admin"
    viewer = "viewer"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(200), nullable=False, unique=True, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(120), nullable=False)
    role = Column(String(20), default=UserRole.viewer.value, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    reset_token = Column(String(100), nullable=True, index=True)
    reset_token_expires_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    queries = relationship("QueryHistory", back_populates="user")
    imported_tables = relationship("ImportedTable", back_populates="user")
    saved_dashboards = relationship("SavedDashboard", back_populates="user", cascade="all, delete-orphan")
    database_connections = relationship("DatabaseConnection", back_populates="user", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<User id={self.id} email={self.email!r} role={self.role}>"


class QueryStatus(str, enum.Enum):
    success = "success"
    error = "error"
    validation_failed = "validation_failed"
    timeout = "timeout"


class QueryHistory(Base):
    __tablename__ = "query_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    session_id = Column(Integer, ForeignKey("conversation_sessions.id"), nullable=True, index=True)
    user_question = Column(Text, nullable=False)
    generated_sql = Column(Text)
    sql_explanation = Column(Text)
    ai_explanation = Column(Text)
    status = Column(String(30), default=QueryStatus.success.value, nullable=False)
    error_message = Column(Text)
    row_count = Column(Integer, default=0)
    execution_duration_ms = Column(Integer, default=0)
    chart_type = Column(String(30))
    share_token = Column(String(64), nullable=True, unique=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    user = relationship("User", back_populates="queries")
    session = relationship("ConversationSession", back_populates="queries")

    def __repr__(self):
        return f"<QueryHistory id={self.id} user_id={self.user_id} status={self.status}>"


class ImportedTable(Base):
    """Tracks CSV files imported by users."""
    __tablename__ = "imported_tables"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    original_filename = Column(String(300), nullable=False)
    table_name = Column(String(100), nullable=False, unique=True, index=True)
    row_count = Column(Integer, default=0)
    column_count = Column(Integer, default=0)
    file_size_bytes = Column(Integer, default=0)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="imported_tables")

    def __repr__(self):
        return f"<ImportedTable id={self.id} table={self.table_name!r}>"


class SavedDashboard(Base):
    """Pinned / Saved KPI items for individual users."""
    __tablename__ = "saved_dashboards"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    question = Column(Text, nullable=False)
    sql_query = Column(Text, nullable=False)
    chart_type = Column(String(30), default="bar", nullable=False)
    chart_config_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="saved_dashboards")

    def __repr__(self):
        return f"<SavedDashboard id={self.id} user_id={self.user_id} title={self.title!r}>"


class ConversationSession(Base):
    """Multi-turn conversation session grouping related queries together."""
    __tablename__ = "conversation_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    session_token = Column(String(64), nullable=False, unique=True, index=True)
    title = Column(String(200), nullable=True, default="New Conversation")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_active_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", foreign_keys=[user_id])
    queries = relationship("QueryHistory", back_populates="session", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<ConversationSession id={self.id} token={self.session_token[:8]}>"


class DatabaseConnection(Base):
    """User-defined external database connections (Postgres, MySQL, Supabase, SQLite)."""
    __tablename__ = "database_connections"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    db_type = Column(String(30), nullable=False, default="postgresql")
    connection_string_encrypted = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    last_tested_at = Column(DateTime, nullable=True)
    is_verified = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="database_connections")

    def __repr__(self):
        return f"<DatabaseConnection id={self.id} name={self.name!r} type={self.db_type}>"


class ScheduledReport(Base):
    """Scheduled SQL reports & anomaly alerts configured by users."""
    __tablename__ = "scheduled_reports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    dashboard_id = Column(Integer, ForeignKey("saved_dashboards.id"), nullable=True, index=True)
    name = Column(String(150), nullable=False)
    sql_query = Column(Text, nullable=False)
    frequency = Column(String(20), nullable=False, default="daily")  # hourly | daily | weekly
    schedule_time = Column(String(10), nullable=False, default="09:00")  # HH:MM
    condition_type = Column(String(20), nullable=False, default="always")  # always | below | above
    threshold_value = Column(Float, nullable=True)
    webhook_url = Column(String(500), nullable=True)  # Optional Slack/Discord webhook
    is_active = Column(Boolean, default=True, nullable=False)
    last_run_at = Column(DateTime, nullable=True)
    next_run_at = Column(DateTime, nullable=True)
    last_summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", foreign_keys=[user_id])
    notifications = relationship("AlertNotification", back_populates="report", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<ScheduledReport id={self.id} name={self.name!r} freq={self.frequency}>"


class AlertNotification(Base):
    """In-app notifications generated by scheduled reports & anomaly alerts."""
    __tablename__ = "alert_notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    report_id = Column(Integer, ForeignKey("scheduled_reports.id"), nullable=True, index=True)
    title = Column(String(200), nullable=False)
    summary = Column(Text, nullable=False)
    severity = Column(String(20), default="info", nullable=False)  # info | warning | anomaly
    metric_value = Column(Float, nullable=True)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    user = relationship("User", foreign_keys=[user_id])
    report = relationship("ScheduledReport", back_populates="notifications")

    def __repr__(self):
        return f"<AlertNotification id={self.id} title={self.title!r} read={self.is_read}>"
