# QueryMind AI 🧠⚡
### Natural Language to SQL Business Analyst

> **Ask questions in plain English. Get SQL-powered answers with charts and AI explanations.**

[![Python 3.13](https://img.shields.io/badge/Python-3.13-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green.svg)](https://fastapi.tiangolo.com)
[![Google Gemini](https://img.shields.io/badge/AI-Gemini%203.8%20Flash-orange.svg)](https://ai.google.dev)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 📋 Problem Statement

Business analysts spend hours writing SQL queries to extract insights from databases. Most team members can't query data directly — they depend on developers. This creates bottlenecks and slows down decision-making.

## 💡 Solution

QueryMind AI bridges the gap between business questions and database answers. Users type natural language questions, and the system:

1. Converts the question to SQL using Google Gemini AI
2. Validates the SQL for safety (no write operations, injection protection)
3. Executes the validated query against real data
4. Returns results as tables and interactive charts
5. Provides a human-readable business explanation

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🤖 **AI-Powered NL→SQL** | Google Gemini converts English questions to SQL |
| 🔒 **SQL Safety Engine** | SQLGlot AST-level validation — only SELECT allowed |
| 📊 **Interactive Dashboard** | Real KPIs, revenue trends, top products, regional analysis |
| 📈 **Dynamic Visualizations** | Bar, line, pie, doughnut charts with Chart.js |
| 🗄️ **Database Explorer** | Browse tables, columns, relationships, and sample data |
| 🕒 **Query History** | Track all previous AI queries with status and timing |
| 📂 **CSV Import** | Upload datasets and query them instantly with AI |
| 💡 **Business Explanations** | Gemini explains what results mean in plain English |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                 Browser (Frontend)                       │
│       HTML5 · CSS3 · JavaScript · Chart.js              │
└──────────────────────┬──────────────────────────────────┘
                       │  REST API (JSON)
┌──────────────────────▼──────────────────────────────────┐
│            FastAPI Backend (Python 3.13)                 │
│                                                          │
│  Routes: /api/health, /api/dashboard, /api/query,        │
│          /api/database, /api/import                      │
│                                                          │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │gemini_service│  │sql_validator │  │query_executor│  │
│  │(AI prompt    │  │(SQLGlot AST  │  │(read-only,   │  │
│  │engineering)  │  │validation)   │  │timeout, limit│  │
│  └──────────────┘  └──────────────┘  └──────────────┘  │
│                                                          │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │analytics_    │  │schema_service│  │csv_import_   │  │
│  │service       │  │              │  │service       │  │
│  └──────────────┘  └──────────────┘  └──────────────┘  │
└──────┬───────────────────────────────────────┬──────────┘
       ▼                                       ▼
┌──────────────┐                     ┌──────────────────┐
│ Google Gemini│                     │  SQLite Database  │
│ API (AI)     │                     │  (SQLAlchemy ORM) │
└──────────────┘                     └──────────────────┘
```

---

## 🛠️ Technology Stack

### Backend
- **Python 3.13** — Runtime
- **FastAPI** — Web framework with automatic OpenAPI docs
- **Uvicorn** — ASGI server
- **SQLAlchemy 2.0** — ORM and database abstraction
- **SQLGlot** — SQL AST parsing and validation
- **Pydantic v2** — Data validation and settings

### AI
- **Google Gemini 3.8 Flash** — NL→SQL generation and explanation
- **google-genai SDK** — Official Google GenAI Python SDK
- **Prompt engineering** — Structured JSON response from Gemini

### Database
- **SQLite** — Development database (PostgreSQL-compatible architecture)
- **Sample Data** — Synthetic e-commerce dataset (200 customers, 27 products, 800 orders)

### Frontend
- **HTML5 / CSS3 / JavaScript** — No framework dependency
- **Chart.js** — Interactive data visualizations
- **Responsive Design** — Works on desktop and tablet

---

## 📁 Project Structure

```
QueryMind-AI/
│
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app entry point
│   │   ├── config.py            # Pydantic settings
│   │   ├── database.py          # SQLAlchemy engine & session
│   │   ├── models/
│   │   │   └── orm_models.py    # Customer, Product, Order, OrderItem, etc.
│   │   ├── schemas/
│   │   │   └── schemas.py       # Pydantic request/response models
│   │   ├── routes/
│   │   │   ├── health.py        # GET /api/health, /api/dashboard/overview
│   │   │   ├── database.py      # GET /api/database/tables, /api/database/schema
│   │   │   ├── query.py         # POST /api/query/ask, GET /api/query/history
│   │   │   └── import_routes.py # POST /api/import/csv, GET /api/import/status
│   │   ├── services/
│   │   │   ├── gemini_service.py    # Google Gemini API integration
│   │   │   ├── sql_validator.py     # SQL safety validation (SQLGlot)
│   │   │   ├── query_executor.py    # Safe query execution with timeout
│   │   │   ├── analytics_service.py # Dashboard KPI calculations
│   │   │   ├── schema_service.py    # DB schema inspection
│   │   │   └── csv_import_service.py # CSV upload and table creation
│   │   └── utils/
│   │       └── seeder.py        # Synthetic demo data seeder
│   ├── tests/
│   │   └── test_app.py          # Pytest test suite (40+ tests)
│   ├── requirements.txt
│   ├── pytest.ini
│   └── .env                     # Your environment variables (not in git)
│
├── frontend/
│   ├── index.html               # Single-page dashboard
│   ├── css/
│   │   └── style.css            # Professional SaaS UI styles
│   └── js/
│       └── app.js               # Frontend application logic
│
├── .env.example                 # Environment variable template
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── start.bat                    # Windows startup script
└── README.md
```

---

## 🚀 Installation (Windows)

### Prerequisites

- Python 3.12 or 3.13
- pip (included with Python)
- A Google Gemini API key (free tier available)

### Step 1 — Clone or Download the Project

```bash
git clone https://github.com/your-username/QueryMind-AI.git
cd QueryMind-AI
```

### Step 2 — Set Up Environment Variables

```bash
# Copy the template
copy .env.example backend\.env

# Open backend\.env and add your Gemini API key:
# GEMINI_API_KEY=your_actual_gemini_api_key
```

### Step 3 — Install Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### Step 4 — Get a Gemini API Key

1. Visit [Google AI Studio](https://aistudio.google.com)
2. Click **Get API Key**
3. Copy the key into `backend/.env`:
   ```
   GEMINI_API_KEY=AIza...your_key_here
   ```

---

## ▶️ Running the Application

### Option A — Windows Batch Script (Easiest)

```
Double-click: start.bat
```

Then open your browser at: **http://localhost:8000**

### Option B — Command Line

```bash
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Option C — Docker

```bash
# From the project root
cp .env.example .env
# Edit .env to add your GEMINI_API_KEY

docker-compose up --build
```

Then open: **http://localhost:8000**

---

## 📡 API Documentation

FastAPI auto-generates interactive API documentation:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Key Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/health` | App health, DB status, Gemini status |
| `GET` | `/api/dashboard/overview` | Real-time KPIs and chart data |
| `GET` | `/api/database/tables` | List available tables |
| `GET` | `/api/database/schema` | Full schema with columns and samples |
| `POST` | `/api/query/ask` | Submit a natural language question |
| `GET` | `/api/query/history` | Paginated query history |
| `GET` | `/api/query/history/{id}` | Query detail |
| `POST` | `/api/import/csv` | Upload a CSV file |
| `GET` | `/api/import/status` | List imported datasets |

### Example: Ask a Question

```bash
curl -X POST http://localhost:8000/api/query/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "Which product generated the highest revenue?"}'
```

**Response:**
```json
{
  "id": 1,
  "question": "Which product generated the highest revenue?",
  "sql": "SELECT p.product_name, SUM(oi.quantity * oi.unit_price) AS revenue FROM products p JOIN order_items oi ON p.product_id = oi.product_id JOIN orders o ON oi.order_id = o.order_id WHERE o.status != 'cancelled' GROUP BY p.product_id, p.product_name ORDER BY revenue DESC LIMIT 1",
  "sql_explanation": "...",
  "ai_explanation": "...",
  "columns": ["product_name", "revenue"],
  "rows": [["Smart Watch Series X", 24387.60]],
  "row_count": 1,
  "chart_type": "bar",
  "execution_duration_ms": 12,
  "status": "success"
}
```

---

## 🔒 Security Features

QueryMind AI implements multiple layers of SQL safety:

| Protection | Implementation |
|-----------|----------------|
| Only SELECT allowed | AST-level check with SQLGlot |
| Dangerous keywords blocked | Regex pre-filter + AST validation |
| System tables blocked | Allowlist of approved tables only |
| Multi-statement injection | Semicolon pattern detection |
| Row limit enforcement | LIMIT clause injection if missing |
| Query timeout | SQLite PRAGMA busy_timeout |
| API key security | Server-side only, never in frontend JS |
| CSV code execution | Pandas parsing only, never eval() |

---

## 🧪 Running Tests

```bash
cd backend
python -m pytest tests/ -v
```

**Test coverage includes:**
- API endpoint responses (health, dashboard, schema)
- SQL validator with safe queries
- SQL injection attempt blocking (INSERT, UPDATE, DELETE, DROP, etc.)
- System table access blocking
- Multi-statement injection blocking
- CSV import validation
- Query history pagination
- Gemini unavailability handling

---

## 💬 Sample Questions

Try these in the AI Query Assistant:

- "Which product generated the highest revenue?"
- "What were the total sales last month?"
- "Show the top 5 customers by total spend"
- "Which month had the lowest sales?"
- "What is the average order value by region?"
- "Compare sales across different product categories"
- "Which products are performing poorly?"
- "How many orders were delivered vs cancelled?"
- "What is the revenue breakdown by region?"
- "Who are my most loyal customers?"

---

## 📊 Sample Database

The application seeds a **synthetic e-commerce dataset** on first startup:

> ⚠️ All data is **artificially generated** — not real customer information.

| Table | Records | Description |
|-------|---------|-------------|
| `customers` | 200 | Synthetic customers across 5 US regions |
| `products` | 27 | Products across Electronics, Home, Clothing, Books, etc. |
| `orders` | 800 | Orders over the past 12 months |
| `order_items` | ~2,000 | Line items linking orders to products |

---

## 🔮 Future Improvements

- [ ] PostgreSQL support (architecture already compatible)
- [ ] User authentication and multi-tenant workspaces
- [ ] Natural language question suggestions based on schema
- [ ] Export query results as CSV or Excel
- [ ] Saved queries / query bookmarks
- [ ] Email digest of daily business KPIs
- [ ] Multi-database connection management
- [ ] Fine-tuned SQL model for domain-specific databases
- [ ] Streaming AI responses for large datasets
- [ ] Dashboard customization and widget pinning

---

## 📸 Screenshots

> Start the application and open http://localhost:8000 to see the live dashboard.

| Section | URL |
|---------|-----|
| Dashboard | http://localhost:8000/#overview |
| AI Query | http://localhost:8000/#query |
| Data Explorer | http://localhost:8000/#explorer |

---

## 📄 License

MIT License — feel free to use this project for your portfolio.

---

## 🙏 Acknowledgements

- [Google Gemini AI](https://ai.google.dev) for the AI backend
- [FastAPI](https://fastapi.tiangolo.com) for the excellent Python web framework
- [SQLGlot](https://github.com/tobymao/sqlglot) for SQL parsing and validation
- [Chart.js](https://www.chartjs.org) for client-side visualizations
