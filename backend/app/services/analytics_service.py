"""
QueryMind AI - Analytics Service

Provides real, DB-backed statistics for the dashboard overview.
All numbers are computed from actual database records — never hardcoded.
"""
import logging
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def get_dashboard_overview(db: Session) -> dict:
    """Compute all dashboard KPIs from real database records."""

    # -- Total revenue (delivered orders only? Use all non-cancelled)
    total_revenue = db.execute(text(
        "SELECT COALESCE(SUM(total_amount), 0.0) FROM orders WHERE status != 'cancelled'"
    )).scalar() or 0.0

    # -- Total orders
    total_orders = db.execute(text(
        "SELECT COUNT(*) FROM orders"
    )).scalar() or 0

    # -- Total customers
    total_customers = db.execute(text(
        "SELECT COUNT(*) FROM customers"
    )).scalar() or 0

    # -- Average order value (non-cancelled)
    avg_order_value = db.execute(text(
        "SELECT COALESCE(AVG(total_amount), 0.0) FROM orders WHERE status != 'cancelled'"
    )).scalar() or 0.0

    # -- Revenue by month (last 12 months)
    revenue_by_month = [
        {"month": row[0], "revenue": round(row[1], 2)}
        for row in db.execute(text("""
            SELECT
                strftime('%Y-%m', order_date) AS month,
                SUM(total_amount) AS revenue
            FROM orders
            WHERE status != 'cancelled'
              AND order_date >= date('now', '-12 months')
            GROUP BY month
            ORDER BY month
        """)).fetchall()
    ]

    # -- Top 10 products by revenue
    top_products = [
        {
            "product_name": row[0],
            "category": row[1],
            "revenue": round(row[2], 2),
            "units_sold": row[3],
        }
        for row in db.execute(text("""
            SELECT
                p.product_name,
                p.category,
                SUM(oi.quantity * oi.unit_price) AS revenue,
                SUM(oi.quantity) AS units_sold
            FROM order_items oi
            JOIN products p ON p.product_id = oi.product_id
            JOIN orders o ON o.order_id = oi.order_id
            WHERE o.status != 'cancelled'
            GROUP BY p.product_id, p.product_name, p.category
            ORDER BY revenue DESC
            LIMIT 10
        """)).fetchall()
    ]

    # -- Sales by region
    sales_by_region = [
        {"region": row[0], "revenue": round(row[1], 2), "order_count": row[2]}
        for row in db.execute(text("""
            SELECT
                c.region,
                SUM(o.total_amount) AS revenue,
                COUNT(o.order_id) AS order_count
            FROM orders o
            JOIN customers c ON c.customer_id = o.customer_id
            WHERE o.status != 'cancelled'
            GROUP BY c.region
            ORDER BY revenue DESC
        """)).fetchall()
    ]

    # -- Orders by status
    orders_by_status = [
        {"status": row[0], "count": row[1]}
        for row in db.execute(text("""
            SELECT status, COUNT(*) AS count
            FROM orders
            GROUP BY status
            ORDER BY count DESC
        """)).fetchall()
    ]

    # -- Recent queries (last 10)
    recent_queries = [
        {
            "id": row[0],
            "question": row[1],
            "status": row[2],
            "created_at": row[3],
        }
        for row in db.execute(text("""
            SELECT id, user_question, status, created_at
            FROM query_history
            ORDER BY created_at DESC
            LIMIT 10
        """)).fetchall()
    ]

    return {
        "total_revenue": round(total_revenue, 2),
        "total_orders": total_orders,
        "total_customers": total_customers,
        "average_order_value": round(avg_order_value, 2),
        "revenue_by_month": revenue_by_month,
        "top_products": top_products,
        "sales_by_region": sales_by_region,
        "recent_queries": recent_queries,
        "orders_by_status": orders_by_status,
    }
