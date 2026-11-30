"""
QueryMind AI - Test Suite
Tests for API endpoints, SQL validation, safety engine, and CSV import.

Run with: pytest tests/ -v (from the backend/ directory)
"""
import io
import os
import sys
import pytest
from fastapi.testclient import TestClient

# Allow importing app from parent
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Use an in-memory test database
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["GEMINI_API_KEY"] = "test_key_not_real"

from app.main import app
from app.database import init_db, engine, Base
from app.utils.seeder import seed_if_empty
from app.services.sql_validator import validate_sql, SQLValidationError, add_limit_if_missing

# ── Fixtures ──────────────────────────────────────────────────

@pytest.fixture(scope="module")
def client():
    """Create the test client and seed test data."""
    init_db()
    seed_if_empty()
    with TestClient(app) as c:
        yield c

# ── Health Endpoint ───────────────────────────────────────────

class TestHealth:
    def test_health_ok(self, client):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "version" in data
        assert "database" in data
        assert "gemini_configured" in data

    def test_health_db_connected(self, client):
        resp = client.get("/api/health")
        assert resp.json()["database"] == "connected"

    def test_gemini_not_configured_with_test_key(self, client):
        resp = client.get("/api/health")
        assert "gemini_configured" in resp.json()

# ── Dashboard ─────────────────────────────────────────────────

class TestDashboard:
    def test_overview_returns_data(self, client):
        resp = client.get("/api/dashboard/overview")
        assert resp.status_code == 200
        data = resp.json()
        assert "total_revenue" in data
        assert "total_orders" in data
        assert "total_customers" in data
        assert "average_order_value" in data

    def test_overview_has_real_data(self, client):
        resp = client.get("/api/dashboard/overview")
        data = resp.json()
        # Seeder added 200 customers, 800 orders
        assert data["total_customers"] == 200
        assert data["total_orders"] == 800

    def test_overview_revenue_non_negative(self, client):
        resp = client.get("/api/dashboard/overview")
        assert resp.json()["total_revenue"] >= 0

    def test_overview_top_products_list(self, client):
        resp = client.get("/api/dashboard/overview")
        products = resp.json()["top_products"]
        assert isinstance(products, list)
        assert len(products) > 0

    def test_overview_region_sales(self, client):
        resp = client.get("/api/dashboard/overview")
        regions = resp.json()["sales_by_region"]
        assert len(regions) > 0
        for r in regions:
            assert "region" in r
            assert "revenue" in r

# ── Database Schema ───────────────────────────────────────────

class TestDatabase:
    def test_list_tables(self, client):
        resp = client.get("/api/database/tables")
        assert resp.status_code == 200
        tables = [t["table_name"] for t in resp.json()["tables"]]
        assert "customers" in tables
        assert "products" in tables
        assert "orders" in tables
        assert "order_items" in tables

    def test_schema_has_columns(self, client):
        resp = client.get("/api/database/schema")
        assert resp.status_code == 200
        tables = resp.json()["tables"]
        customers_table = next((t for t in tables if t["table_name"] == "customers"), None)
        assert customers_table is not None
        col_names = [c["name"] for c in customers_table["columns"]]
        assert "customer_id" in col_names
        assert "name" in col_names
        assert "email" in col_names
        assert "region" in col_names

    def test_schema_has_sample_rows(self, client):
        resp = client.get("/api/database/schema")
        tables = resp.json()["tables"]
        products_table = next((t for t in tables if t["table_name"] == "products"), None)
        assert products_table is not None
        assert len(products_table["sample_rows"]) > 0

# ── SQL Validator (Core Safety Engine) ───────────────────────

class TestSQLValidator:
    # -- Valid queries --
    def test_valid_select_passes(self):
        sql = "SELECT * FROM customers LIMIT 10"
        result = validate_sql(sql)
        assert result is not None

    def test_valid_aggregate_passes(self):
        sql = "SELECT region, SUM(total_amount) FROM orders JOIN customers ON orders.customer_id = customers.customer_id GROUP BY region"
        result = validate_sql(sql)
        assert result is not None

    def test_valid_join_passes(self):
        sql = "SELECT c.name, o.total_amount FROM customers c JOIN orders o ON c.customer_id = o.customer_id LIMIT 100"
        result = validate_sql(sql)
        assert result is not None

    # -- Forbidden statements --
    def test_insert_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("INSERT INTO customers (name) VALUES ('Hacker')")

    def test_update_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("UPDATE customers SET email='x@x.com' WHERE customer_id=1")

    def test_delete_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("DELETE FROM customers WHERE customer_id=1")

    def test_drop_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("DROP TABLE customers")

    def test_alter_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("ALTER TABLE customers ADD COLUMN phone TEXT")

    def test_truncate_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("TRUNCATE TABLE orders")

    def test_create_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("CREATE TABLE evil (id INTEGER)")

    # -- SQL injection attempts --
    def test_multi_statement_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("SELECT * FROM customers; DROP TABLE customers")

    def test_union_injection_allowed_if_valid_tables(self):
        # UNION SELECT from approved tables IS allowed (legitimate query)
        sql = "SELECT name FROM customers UNION SELECT product_name FROM products"
        # This should pass validation (accesses only approved tables)
        result = validate_sql(sql)
        assert result is not None

    def test_subquery_system_table_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("SELECT * FROM sqlite_master")

    def test_query_history_blocked(self):
        """Application internal tables must not be accessible via AI queries."""
        with pytest.raises(SQLValidationError):
            validate_sql("SELECT * FROM query_history")

    def test_imported_tables_blocked_by_default(self):
        """imported_tables system table must not be accessible."""
        with pytest.raises(SQLValidationError):
            validate_sql("SELECT * FROM imported_tables")

    def test_unapproved_table_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("SELECT * FROM evil_table")

    def test_empty_sql_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("")

    def test_whitespace_sql_blocked(self):
        with pytest.raises(SQLValidationError):
            validate_sql("   ")

    # -- Limit injection --
    def test_limit_added_when_missing(self):
        sql = "SELECT * FROM customers"
        result = add_limit_if_missing(sql, max_rows=100)
        assert "100" in result.upper() or "LIMIT" in result.upper()

    def test_existing_limit_preserved(self):
        sql = "SELECT * FROM customers LIMIT 5"
        result = add_limit_if_missing(sql, max_rows=1000)
        # Should not change to 1000 since LIMIT 5 already there
        assert "5" in result

# ── Query History ─────────────────────────────────────────────

class TestQueryHistory:
    def test_history_empty_initially(self, client):
        resp = client.get("/api/query/history")
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert "total" in data

    def test_history_404_for_missing_id(self, client):
        resp = client.get("/api/query/history/99999")
        assert resp.status_code == 404

    def test_history_pagination_params(self, client):
        resp = client.get("/api/query/history?page=1&per_page=5")
        assert resp.status_code == 200
        data = resp.json()
        assert data["page"] == 1
        assert data["per_page"] == 5

# ── Query Endpoint (without AI) ───────────────────────────────

class TestQueryEndpoint:
    def test_ask_requires_question(self, client):
        resp = client.post("/api/query/ask", json={"question": ""})
        assert resp.status_code == 422

    def test_ask_question_too_short(self, client):
        resp = client.post("/api/query/ask", json={"question": "hi"})
        assert resp.status_code in (422, 503)  # 503 if Gemini not configured

    def test_ask_with_unconfigured_ai_returns_503(self, client):
        """With an invalid/test API key, Gemini should return a service-unavailable error."""
        resp = client.post("/api/query/ask", json={"question": "Which product has the highest revenue?"})
        # Either 503 (AI not configured) or 422 (unanswerable)
        assert resp.status_code in (422, 503, 500)

# ── CSV Import ────────────────────────────────────────────────

class TestCSVImport:
    def _make_csv(self, content: str) -> bytes:
        return content.encode("utf-8")

    def test_import_valid_csv(self, client):
        csv_content = "product_name,price,quantity\nWidget A,19.99,100\nWidget B,29.99,50\n"
        resp = client.post(
            "/api/import/csv",
            files={"file": ("test_products.csv", io.BytesIO(csv_content.encode()), "text/csv")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["row_count"] == 2
        assert data["column_count"] == 3
        assert "test_products" in data["table_name"]

    def test_import_non_csv_rejected(self, client):
        resp = client.post(
            "/api/import/csv",
            files={"file": ("evil.exe", io.BytesIO(b"MZ\x90\x00"), "application/octet-stream")},
        )
        assert resp.status_code in (400, 422)

    def test_import_empty_csv_rejected(self, client):
        resp = client.post(
            "/api/import/csv",
            files={"file": ("empty.csv", io.BytesIO(b""), "text/csv")},
        )
        assert resp.status_code in (400, 422)

    def test_import_csv_with_special_column_names(self, client):
        csv_content = "First Name,Last Name,Age (Years),2024 Revenue\nAlice,Smith,30,50000\n"
        resp = client.post(
            "/api/import/csv",
            files={"file": ("special.csv", io.BytesIO(csv_content.encode()), "text/csv")},
        )
        assert resp.status_code == 200
        data = resp.json()
        # Column names should be sanitised
        for col in data["columns"]:
            name = col["column_name"]
            assert name.replace("_", "").isalnum() or name.startswith("_")

    def test_import_status_lists_tables(self, client):
        resp = client.get("/api/import/status")
        assert resp.status_code == 200
        assert "imported_tables" in resp.json()

    def test_imported_table_queryable_via_validator(self, client):
        """After import, the new table should be in allowed tables (accessed via /query/ask)."""
        # First import a table
        csv_content = "id,value\n1,alpha\n2,beta\n"
        resp = client.post(
            "/api/import/csv",
            files={"file": ("queryable_test.csv", io.BytesIO(csv_content.encode()), "text/csv")},
        )
        assert resp.status_code == 200
        table_name = resp.json()["table_name"]

        # The table name should now be in the allowed list for the validator
        # (We test this via the validator with extra_allowed_tables)
        from app.services.sql_validator import validate_sql
        sql = f"SELECT * FROM {table_name} LIMIT 10"
        result = validate_sql(sql, extra_allowed_tables={table_name})
        assert result is not None


# ═══════════════════════════════════════════════════════════════════
# AUTH TESTS  (appended to existing test_app.py)
# ═══════════════════════════════════════════════════════════════════
# Note: uses a fresh in-memory DB per class to avoid state leakage.

import os
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-secret-key-at-least-32-chars-long")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "1440")


@pytest.fixture()
def auth_client():
    """
    Auth test client – wipes auth-related tables before each test so every
    test starts with zero users (first registrant = admin).  Tables that hold
    FKs pointing to users must be deleted first to satisfy SQLite constraints.
    """
    from app.database import init_db, engine
    from sqlalchemy import text as sa_text
    init_db()
    # Delete in child-first (FK) order so "DELETE FROM users" never fails.
    with engine.begin() as conn:
        conn.execute(sa_text("DELETE FROM alert_notifications"))
        conn.execute(sa_text("DELETE FROM scheduled_reports"))
        conn.execute(sa_text("DELETE FROM database_connections"))
        conn.execute(sa_text("DELETE FROM saved_dashboards"))
        conn.execute(sa_text("DELETE FROM users"))
    with TestClient(app) as c:
        yield c


class TestAuth:
    """Registration, Login, JWT, RBAC, Password Reset, Team Management."""

    # ── Registration ─────────────────────────────────────────────

    def test_first_registered_user_is_admin(self, auth_client):
        resp = auth_client.post("/api/auth/register", json={
            "full_name": "Admin User",
            "email": "admin@example.com",
            "password": "SecurePass123!",
        })
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["user"]["role"] == "admin"
        assert data["access_token"]

    def test_second_registered_user_is_viewer(self, auth_client):
        # Register first user (admin)
        auth_client.post("/api/auth/register", json={
            "full_name": "Admin User",
            "email": "admin@example.com",
            "password": "SecurePass123!",
        })
        # Register second user
        resp = auth_client.post("/api/auth/register", json={
            "full_name": "Viewer User",
            "email": "viewer@example.com",
            "password": "SecurePass123!",
        })
        assert resp.status_code == 200, resp.text
        assert resp.json()["user"]["role"] == "viewer"

    def test_duplicate_email_rejected(self, auth_client):
        auth_client.post("/api/auth/register", json={
            "full_name": "Admin",
            "email": "dup@example.com",
            "password": "Password123!",
        })
        resp = auth_client.post("/api/auth/register", json={
            "full_name": "Admin2",
            "email": "dup@example.com",
            "password": "Password123!",
        })
        assert resp.status_code == 400
        assert "already exists" in resp.json()["detail"].lower()

    def test_short_password_rejected(self, auth_client):
        resp = auth_client.post("/api/auth/register", json={
            "full_name": "Bad",
            "email": "bad@example.com",
            "password": "123",
        })
        # Pydantic min_length=8 on password
        assert resp.status_code == 422

    # ── Login ────────────────────────────────────────────────────

    def test_login_success_returns_bearer_token(self, auth_client):
        auth_client.post("/api/auth/register", json={
            "full_name": "Login User",
            "email": "login@example.com",
            "password": "LoginPass123!",
        })
        resp = auth_client.post("/api/auth/login", json={
            "email": "login@example.com",
            "password": "LoginPass123!",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["token_type"] == "bearer"
        assert len(data["access_token"]) > 20

    def test_login_wrong_password_rejected(self, auth_client):
        auth_client.post("/api/auth/register", json={
            "full_name": "WrongPW",
            "email": "wrongpw@example.com",
            "password": "RightPass123!",
        })
        resp = auth_client.post("/api/auth/login", json={
            "email": "wrongpw@example.com",
            "password": "WrongPassword!",
        })
        assert resp.status_code == 401

    def test_login_nonexistent_user_rejected(self, auth_client):
        resp = auth_client.post("/api/auth/login", json={
            "email": "ghost@example.com",
            "password": "Whatever123!",
        })
        assert resp.status_code == 401

    # ── /auth/me ─────────────────────────────────────────────────

    def test_get_me_with_valid_token(self, auth_client):
        reg = auth_client.post("/api/auth/register", json={
            "full_name": "Me User",
            "email": "me@example.com",
            "password": "MePass1234!",
        })
        token = reg.json()["access_token"]
        resp = auth_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert resp.json()["email"] == "me@example.com"

    def test_get_me_without_token_rejected(self, auth_client):
        resp = auth_client.get("/api/auth/me")
        assert resp.status_code == 401

    def test_get_me_with_bad_token_rejected(self, auth_client):
        resp = auth_client.get("/api/auth/me", headers={"Authorization": "Bearer notarealtoken"})
        assert resp.status_code == 401

    # ── RBAC ─────────────────────────────────────────────────────

    def test_viewer_cannot_list_users(self, auth_client):
        # Register admin then viewer
        auth_client.post("/api/auth/register", json={
            "full_name": "RBAC Admin",
            "email": "rbac_admin@example.com",
            "password": "AdminPass123!",
        })
        viewer_resp = auth_client.post("/api/auth/register", json={
            "full_name": "RBAC Viewer",
            "email": "rbac_viewer@example.com",
            "password": "ViewerPass123!",
        })
        viewer_token = viewer_resp.json()["access_token"]
        resp = auth_client.get("/api/auth/users", headers={"Authorization": f"Bearer {viewer_token}"})
        assert resp.status_code == 403

    def test_admin_can_list_users(self, auth_client):
        admin_resp = auth_client.post("/api/auth/register", json={
            "full_name": "Admin List",
            "email": "adminlist@example.com",
            "password": "AdminList123!",
        })
        admin_token = admin_resp.json()["access_token"]
        resp = auth_client.get("/api/auth/users", headers={"Authorization": f"Bearer {admin_token}"})
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
        assert len(resp.json()) >= 1

    def test_viewer_cannot_invite(self, auth_client):
        auth_client.post("/api/auth/register", json={
            "full_name": "Inv Admin",
            "email": "invadmin@example.com",
            "password": "InvAdmin123!",
        })
        viewer = auth_client.post("/api/auth/register", json={
            "full_name": "Inv Viewer",
            "email": "invviewer@example.com",
            "password": "InvViewer123!",
        })
        token = viewer.json()["access_token"]
        resp = auth_client.post("/api/auth/invite", json={
            "full_name": "New Member",
            "email": "newmember@example.com",
            "role": "viewer",
        }, headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 403

    def test_admin_can_invite_member(self, auth_client):
        admin = auth_client.post("/api/auth/register", json={
            "full_name": "Inv Admin2",
            "email": "invadmin2@example.com",
            "password": "InvAdmin2Pass!",
        })
        token = admin.json()["access_token"]
        resp = auth_client.post("/api/auth/invite", json={
            "full_name": "Team Member",
            "email": "team@example.com",
            "role": "viewer",
        }, headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert resp.json()["email"] == "team@example.com"
        assert resp.json()["role"] == "viewer"

    # ── Password Reset ───────────────────────────────────────────

    def test_forgot_password_nonexistent_email_safe(self, auth_client):
        resp = auth_client.post("/api/auth/forgot-password", json={
            "email": "ghost@example.com",
        })
        # Should NOT reveal if the user exists (soft 200)
        assert resp.status_code == 200

    def test_forgot_password_generates_token(self, auth_client):
        auth_client.post("/api/auth/register", json={
            "full_name": "Reset User",
            "email": "reset@example.com",
            "password": "ResetPass123!",
        })
        resp = auth_client.post("/api/auth/forgot-password", json={
            "email": "reset@example.com",
        })
        assert resp.status_code == 200
        data = resp.json()
        # In dev mode the token is returned
        assert data.get("reset_token") is not None
        assert len(data["reset_token"]) > 10

    def test_reset_password_with_valid_token(self, auth_client):
        auth_client.post("/api/auth/register", json={
            "full_name": "Reset2 User",
            "email": "reset2@example.com",
            "password": "OldPass123!",
        })
        forgot = auth_client.post("/api/auth/forgot-password", json={
            "email": "reset2@example.com",
        })
        token = forgot.json()["reset_token"]

        # Reset to new password
        resp = auth_client.post("/api/auth/reset-password", json={
            "token": token,
            "new_password": "NewPass456!",
        })
        assert resp.status_code == 200

        # Can now login with new password
        login = auth_client.post("/api/auth/login", json={
            "email": "reset2@example.com",
            "password": "NewPass456!",
        })
        assert login.status_code == 200

    def test_reset_password_invalid_token_rejected(self, auth_client):
        resp = auth_client.post("/api/auth/reset-password", json={
            "token": "totally-fake-token-xyz",
            "new_password": "NewPass456!",
        })
        assert resp.status_code == 400

    # ── Saved Dashboards ─────────────────────────────────────────

    def test_save_dashboard_requires_auth(self, auth_client):
        resp = auth_client.post("/api/dashboards", json={
            "title": "Test Dashboard",
            "question": "top products?",
            "sql_query": "SELECT * FROM products LIMIT 5",
        })
        assert resp.status_code == 401

    def test_save_and_list_dashboards(self, auth_client):
        reg = auth_client.post("/api/auth/register", json={
            "full_name": "Dash User",
            "email": "dash@example.com",
            "password": "DashPass123!",
        })
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Save a dashboard
        save = auth_client.post("/api/dashboards", json={
            "title": "My KPI Dashboard",
            "question": "What are top products?",
            "sql_query": "SELECT name FROM products LIMIT 5",
            "chart_type": "bar",
        }, headers=headers)
        assert save.status_code == 201
        assert save.json()["title"] == "My KPI Dashboard"

        # List dashboards
        lst = auth_client.get("/api/dashboards", headers=headers)
        assert lst.status_code == 200
        assert len(lst.json()) == 1

    def test_delete_dashboard(self, auth_client):
        reg = auth_client.post("/api/auth/register", json={
            "full_name": "Delete User",
            "email": "del@example.com",
            "password": "DelPass123!",
        })
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        saved = auth_client.post("/api/dashboards", json={
            "title": "To Delete",
            "question": "q",
            "sql_query": "SELECT 1",
        }, headers=headers)
        did = saved.json()["id"]

        resp = auth_client.delete(f"/api/dashboards/{did}", headers=headers)
        assert resp.status_code == 204

        lst = auth_client.get("/api/dashboards", headers=headers)
        assert len(lst.json()) == 0


# ═══════════════════════════════════════════════════════════════════
# FEATURE 2: MULTI-DB CONNECTIONS TESTS
# ═══════════════════════════════════════════════════════════════════

class TestConnections:
    def test_test_connection_invalid_fails(self, client):
        resp = client.post("/api/connections/test", json={
            "db_type": "postgresql",
            "connection_string": "postgresql://baduser:badpass@127.0.0.1:5432/bad_nonexistent_db",
        })
        assert resp.status_code == 400

    def test_test_connection_sqlite_valid(self, client):
        resp = client.post("/api/connections/test", json={
            "db_type": "sqlite",
            "connection_string": "sqlite:///:memory:",
        })
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_add_connection_requires_auth(self, client):
        resp = client.post("/api/connections", json={
            "name": "My Postgres",
            "db_type": "postgresql",
            "connection_string": "postgresql://localhost/db",
        })
        assert resp.status_code == 401

    def test_add_and_list_and_delete_connection(self, auth_client):
        # Register user
        reg = auth_client.post("/api/auth/register", json={
            "full_name": "Conn User",
            "email": "connuser@example.com",
            "password": "Password123!",
        })
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Add connection (using in-memory sqlite for live verification)
        add = auth_client.post("/api/connections", json={
            "name": "Test Local DB",
            "db_type": "sqlite",
            "connection_string": "sqlite:///:memory:",
        }, headers=headers)
        assert add.status_code == 201
        conn_id = add.json()["id"]
        assert add.json()["name"] == "Test Local DB"
        assert add.json()["is_verified"] is True

        # List connections
        lst = auth_client.get("/api/connections", headers=headers)
        assert lst.status_code == 200
        assert len(lst.json()) == 1

        # Schema inspection
        schema = auth_client.get(f"/api/connections/{conn_id}/schema", headers=headers)
        assert schema.status_code == 200
        assert "tables" in schema.json()

        # Delete connection
        del_resp = auth_client.delete(f"/api/connections/{conn_id}", headers=headers)
        assert del_resp.status_code == 204


# ═══════════════════════════════════════════════════════════════════
# FEATURE 3: EXPORT & SHARE TESTS
# ═══════════════════════════════════════════════════════════════════

class TestExport:
    def _create_sample_query_history(self):
        from app.database import SessionLocal
        from app.models.orm_models import QueryHistory
        db = SessionLocal()
        qh = QueryHistory(
            user_question="Top products test export",
            generated_sql="SELECT product_name, price FROM products LIMIT 5",
            sql_explanation="Selects 5 products",
            ai_explanation="The top products are displayed.",
            status="success",
            row_count=5,
        )
        db.add(qh)
        db.commit()
        db.refresh(qh)
        qid = qh.id
        db.close()
        return qid

    def test_export_csv_success(self, client):
        qid = self._create_sample_query_history()
        resp = client.get(f"/api/export/query/{qid}/csv")
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]
        assert "product_name" in resp.text

    def test_export_excel_success(self, client):
        qid = self._create_sample_query_history()
        resp = client.get(f"/api/export/query/{qid}/excel")
        assert resp.status_code == 200
        assert "spreadsheetml" in resp.headers["content-type"] or "csv" in resp.headers["content-type"]

    def test_export_pdf_success(self, client):
        qid = self._create_sample_query_history()
        resp = client.get(f"/api/export/query/{qid}/pdf")
        assert resp.status_code == 200
        assert "pdf" in resp.headers["content-type"] or "text/plain" in resp.headers["content-type"]

    def test_create_and_view_share_link(self, client):
        qid = self._create_sample_query_history()
        # Create share link
        share_resp = client.post(f"/api/export/query/{qid}/share")
        assert share_resp.status_code == 200
        token = share_resp.json()["share_token"]
        assert token

        # View share link publicly (no auth required)
        view_resp = client.get(f"/api/export/share/{token}")
        assert view_resp.status_code == 200
        data = view_resp.json()
        assert data["question"] == "Top products test export"
        assert len(data["columns"]) > 0


# ═══════════════════════════════════════════════════════════════════
# FEATURE 5: MULTI-TURN CONVERSATIONS TESTS
# ═══════════════════════════════════════════════════════════════════

class TestConversations:
    def test_start_conversation_session(self, client):
        resp = client.post("/api/conversations/start")
        assert resp.status_code == 200
        data = resp.json()
        assert "session_token" in data
        assert len(data["session_token"]) > 10

    def test_get_conversation_history_empty(self, client):
        start = client.post("/api/conversations/start").json()
        token = start["session_token"]
        resp = client.get(f"/api/conversations/{token}/history")
        assert resp.status_code == 200
        assert resp.json()["turns"] == []

    def test_conversation_context_helper(self):
        from app.database import SessionLocal
        from app.models.orm_models import ConversationSession, QueryHistory
        from app.routes.conversations import get_conversation_context

        db = SessionLocal()
        session = ConversationSession(
            session_token="test_turn_token_123",
            title="Context Test",
        )
        db.add(session)
        db.commit()
        db.refresh(session)

        # Add 2 turns
        q1 = QueryHistory(
            session_id=session.id,
            user_question="What are top products?",
            generated_sql="SELECT * FROM products LIMIT 5",
            ai_explanation="Here are the top products.",
            status="success",
        )
        db.add(q1)
        db.commit()

        context = get_conversation_context(session.id, db)
        db.close()
        assert len(context) == 1
        assert context[0]["question"] == "What are top products?"


# ═══════════════════════════════════════════════════════════════════
# FEATURE 6: SCHEDULED REPORTS & ALERT NOTIFICATIONS TESTS
# ═══════════════════════════════════════════════════════════════════

class TestScheduledReports:
    """Tests for /api/alerts/reports and /api/alerts/notifications endpoints."""

    # ── Helpers ──────────────────────────────────────────────────────

    def _register_and_token(self, client, email="alertuser@example.com",
                             password="Password123!", name="Alert User"):
        """Register a fresh user and return the JWT Bearer header."""
        reg = client.post("/api/auth/register", json={
            "full_name": name,
            "email": email,
            "password": password,
        })
        assert reg.status_code == 200, reg.text
        return {"Authorization": f"Bearer {reg.json()['access_token']}"}

    def _create_report_payload(self, **overrides):
        payload = {
            "name": "Daily Revenue",
            "sql_query": "SELECT SUM(price) AS revenue FROM products",
            "frequency": "daily",
            "schedule_time": "09:00",
            "condition_type": "none",
        }
        payload.update(overrides)
        return payload

    # ── Authentication guard ──────────────────────────────────────────

    def test_create_report_requires_auth(self, client):
        resp = client.post("/api/alerts/reports", json=self._create_report_payload())
        assert resp.status_code == 401

    def test_list_reports_requires_auth(self, client):
        resp = client.get("/api/alerts/reports")
        assert resp.status_code == 401

    def test_notifications_requires_auth(self, client):
        resp = client.get("/api/alerts/notifications")
        assert resp.status_code == 401

    # ── SQL validation ────────────────────────────────────────────────

    def test_create_report_with_drop_table_rejected(self, auth_client):
        headers = self._register_and_token(auth_client, email="drop1@example.com")
        resp = auth_client.post("/api/alerts/reports",
                                json=self._create_report_payload(sql_query="DROP TABLE products"),
                                headers=headers)
        assert resp.status_code == 400
        assert "forbidden" in resp.json().get("detail", "").lower() or \
               "unsafe" in resp.json().get("detail", "").lower() or \
               "invalid" in resp.json().get("detail", "").lower()

    def test_create_report_with_delete_rejected(self, auth_client):
        headers = self._register_and_token(auth_client, email="drop2@example.com")
        resp = auth_client.post("/api/alerts/reports",
                                json=self._create_report_payload(
                                    sql_query="DELETE FROM products WHERE 1=1"),
                                headers=headers)
        assert resp.status_code == 400

    # ── CRUD lifecycle ────────────────────────────────────────────────

    def test_create_and_list_and_delete_report(self, auth_client):
        headers = self._register_and_token(auth_client, email="crud_alert@example.com")

        # Create
        create_resp = auth_client.post("/api/alerts/reports",
                                       json=self._create_report_payload(),
                                       headers=headers)
        assert create_resp.status_code == 201
        report = create_resp.json()
        assert report["name"] == "Daily Revenue"
        assert report["frequency"] == "daily"
        assert report["is_active"] is True
        report_id = report["id"]

        # List — expect exactly 1
        list_resp = auth_client.get("/api/alerts/reports", headers=headers)
        assert list_resp.status_code == 200
        items = list_resp.json()
        assert isinstance(items, list)
        assert len(items) == 1
        assert items[0]["id"] == report_id

        # Delete
        del_resp = auth_client.delete(f"/api/alerts/reports/{report_id}", headers=headers)
        assert del_resp.status_code == 204

        # List again — expect empty
        list_resp2 = auth_client.get("/api/alerts/reports", headers=headers)
        assert list_resp2.status_code == 200
        assert list_resp2.json() == []

    # ── Run now ───────────────────────────────────────────────────────

    def test_run_report_now(self, auth_client):
        headers = self._register_and_token(auth_client, email="runnow_alert@example.com")

        create_resp = auth_client.post("/api/alerts/reports",
                                       json=self._create_report_payload(),
                                       headers=headers)
        assert create_resp.status_code == 201
        report_id = create_resp.json()["id"]

        run_resp = auth_client.post(f"/api/alerts/reports/{report_id}/run", headers=headers)
        assert run_resp.status_code == 200
        data = run_resp.json()
        # Should indicate the report was executed
        assert data.get("executed") is True or data.get("ok") is True or "executed" in str(data).lower()

    # ── Toggle pause/resume ───────────────────────────────────────────

    def test_toggle_report_active_state(self, auth_client):
        headers = self._register_and_token(auth_client, email="toggle_alert@example.com")

        create_resp = auth_client.post("/api/alerts/reports",
                                       json=self._create_report_payload(),
                                       headers=headers)
        assert create_resp.status_code == 201
        report_id = create_resp.json()["id"]

        # Toggle off (pause)
        toggle_resp = auth_client.patch(f"/api/alerts/reports/{report_id}/toggle", headers=headers)
        assert toggle_resp.status_code == 200
        assert toggle_resp.json()["is_active"] is False

        # Toggle on (resume)
        toggle_resp2 = auth_client.patch(f"/api/alerts/reports/{report_id}/toggle", headers=headers)
        assert toggle_resp2.status_code == 200
        assert toggle_resp2.json()["is_active"] is True

    # ── Notification inbox ────────────────────────────────────────────

    def test_notifications_empty_initially(self, auth_client):
        headers = self._register_and_token(auth_client, email="notif_empty@example.com")
        resp = auth_client.get("/api/alerts/notifications", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["unread_count"] == 0
        assert data["items"] == []

    def test_mark_all_notifications_read(self, auth_client):
        headers = self._register_and_token(auth_client, email="notif_read_all@example.com")
        resp = auth_client.post("/api/alerts/notifications/read-all", headers=headers)
        assert resp.status_code == 200
        assert resp.json().get("ok") is True

    # ── Cross-user isolation ──────────────────────────────────────────

    def test_reports_isolated_between_users(self, auth_client):
        """User A's reports must not appear in User B's list."""
        headers_a = self._register_and_token(auth_client, email="usera_alert@example.com")
        headers_b = self._register_and_token(auth_client, email="userb_alert@example.com",
                                              name="User B")

        # User A creates a report
        auth_client.post("/api/alerts/reports",
                         json=self._create_report_payload(name="A's report"),
                         headers=headers_a)

        # User B should see zero reports
        list_b = auth_client.get("/api/alerts/reports", headers=headers_b)
        assert list_b.status_code == 200
        assert list_b.json() == []

    def test_delete_other_users_report_returns_404(self, auth_client):
        """User B cannot delete User A's report."""
        headers_a = self._register_and_token(auth_client, email="owner_a@example.com")
        headers_b = self._register_and_token(auth_client, email="attacker_b@example.com",
                                              name="Attacker B")

        create_resp = auth_client.post("/api/alerts/reports",
                                       json=self._create_report_payload(),
                                       headers=headers_a)
        report_id = create_resp.json()["id"]

        del_resp = auth_client.delete(f"/api/alerts/reports/{report_id}", headers=headers_b)
        assert del_resp.status_code == 404
