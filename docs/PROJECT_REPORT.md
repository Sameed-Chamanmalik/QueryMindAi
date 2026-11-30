# QueryMind AI — Technical Specification & Delivery Report

> **Natural Language to SQL Business Analyst**  
> *A production-grade analytics platform powered by FastAPI, SQLAlchemy, SQLGlot, and Google Gemini 3.8 Flash.*

---

## 1. Executive Summary

QueryMind AI allows business users to query structured relational databases in plain English without writing SQL. The platform converts natural language questions into safe, read-only SQL queries, executes them against a verified database, renders interactive Chart.js visualizations, and generates plain-language business insights via Google Gemini.

> [!IMPORTANT]
> **Safety Guarantee**: The platform never executes raw AI-generated text. Every query is parsed into an Abstract Syntax Tree (AST) using SQLGlot and verified against strict safety constraints (only SELECT statements, no write operations, approved business tables only, system tables blocked, multi-statement injection prevented).

---

## 2. System Architecture

```mermaid
flowchart TD
    User([Business User]) -->|English Question| UI[Frontend Dashboard\nHTML5 / CSS3 / Vanilla JS]
    UI -->|POST /api/query/ask| FastAPI[FastAPI Backend\nPython 3.13]
    
    subgraph Core Pipeline
        FastAPI --> SchemaSvc[Schema Inspector]
        SchemaSvc -->|Table Schema| Gemini[Gemini 3.8 Flash\ngoogle-genai SDK]
        FastAPI -->|Question + Schema| Gemini
        Gemini -->|Structured JSON\nSQL + Chart Suggestion| Validator[SQL Safety Engine\nSQLGlot AST Parser]
        
        Validator -->|Forbidden Operation| Blocked[Reject Query\nHTTP 400]
        Validator -->|Approved SELECT| Executor[Safe Query Executor\nRead-Only Connection]
        
        Executor -->|Timeout / Limit| SQLite[(SQLite Database\ne-commerce Schema)]
        SQLite -->|Result Set| Formatter[Data Formatter]
        Formatter --> GeminiExplain[Gemini Explainer]
        GeminiExplain -->|Business Insights| Response[Structured API Response]
    end
    
    Response -->|JSON Data + Chart Config| UI
    UI -->|Render| Chart[Chart.js / Data Table]
```

---

## 3. SQL Safety Engine Specifications

The safety engine in `app/services/sql_validator.py` implements defense-in-depth:

| Security Layer | Mechanism | Action on Violation |
|---|---|---|
| **Multi-statement Defense** | Regex check for `;` followed by non-whitespace | Query rejected |
| **Keyword Pre-filter** | Case-insensitive regex scan for dangerous statements (`DROP`, `ALTER`, etc.) | Query rejected |
| **AST Type Verification** | SQLGlot parses string into typed expression tree; enforces `isinstance(parsed, (exp.Select, exp.Union))` | Query rejected |
| **Forbidden Node Inspection** | AST search for `Insert`, `Update`, `Delete`, `Drop`, `Alter`, `TruncateTable`, `Command`, `Use`, `Grant`, etc. | Query rejected |
| **Table Allowlist** | Only approved tables (`customers`, `products`, `orders`, `order_items`, and user-imported tables) | Query rejected |
| **System Table Blacklist** | Blocks `sqlite_master`, `sqlite_sequence`, `query_history`, `imported_tables` | Query rejected |
| **Row Limit Enforcement** | Injects `LIMIT 500` if the generated query lacks a limit | Auto-patched |
| **Timeout Protection** | SQLite `PRAGMA busy_timeout` set to 30,000ms | Query aborted (HTTP 408) |

---

## 4. Database Schema (Synthetic Demo Dataset)

The e-commerce database is pre-seeded with synthetic demo data:
- **`customers`** (200 records): `customer_id`, `name`, `email`, `city`, `region`, `created_at`
- **`products`** (27 records): `product_id`, `product_name`, `category`, `price`, `stock`
- **`orders`** (800 records): `order_id`, `customer_id`, `order_date`, `status`, `total_amount`
- **`order_items`** (1,975 records): `item_id`, `order_id`, `product_id`, `quantity`, `unit_price`
- **`query_history`**: Audit trail of questions, executed SQL, durations, and AI explanations
- **`imported_tables`**: Metadata catalog for user-uploaded CSV datasets

---

## 5. Verification & Test Suite Results

The comprehensive test suite in `tests/test_app.py` was executed using Pytest:

```
====================== 43 passed, 1004 warnings in 9.04s ======================
```

- **Health checks**: DB connectivity and Gemini status
- **Dashboard metrics**: Live KPI calculations, top products, sales by region
- **Schema inspector**: Column data types, primary keys, foreign keys, and sample rows
- **SQL Safety Engine**: 18 distinct security tests covering `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, multi-statement injection, system table leaks, and union queries
- **Query History**: Pagination and retrieval endpoints
- **CSV Importer**: Type detection, column sanitization, file-size enforcement, and dynamic table creation

---

## 6. How to Run on Windows

### Quick Start (One Click)
Double-click `start.bat` in the project directory.

### Manual Command Line
```powershell
cd "c:\Users\moham\Documents\Text Ai Sql Project\QueryMind-AI\backend"
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Then visit:
- **Dashboard**: http://localhost:8000
- **Interactive API Documentation (Swagger)**: http://localhost:8000/docs
