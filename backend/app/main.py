"""
QueryMind AI - FastAPI Application Entry Point
"""
import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Ensure backend directory is in sys.path so 'app.*' imports work from anywhere
_backend_dir = Path(__file__).resolve().parent.parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import init_db

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle events."""
    logger.info("=" * 60)
    logger.info("QueryMind AI v%s starting up...", settings.app_version)

    # Create database tables
    init_db()

    # Seed sample data if the database is empty
    from app.utils.seeder import seed_if_empty
    seed_if_empty()

    # Create upload directory
    Path(settings.upload_dir).mkdir(exist_ok=True)

    # Start background scheduled-reports loop
    import asyncio
    from app.services.scheduler_service import scheduler_loop
    scheduler_task = asyncio.create_task(scheduler_loop())

    logger.info("QueryMind AI is ready.")
    logger.info("=" * 60)
    yield
    scheduler_task.cancel()
    try:
        await scheduler_task
    except asyncio.CancelledError:
        pass
    logger.info("QueryMind AI shutting down.")


app = FastAPI(
    title="QueryMind AI",
    description=(
        "An AI-powered business analytics platform. "
        "Ask questions in plain English and get SQL-powered answers with visualizations."
    ),
    version=settings.app_version,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# ── CORS ────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production: restrict to your frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Global exception handler ─────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    from app.services.gemini_service import sanitize_secret
    safe_err = sanitize_secret(str(exc))
    logger.error("Unhandled exception on %s: %s", request.url, safe_err)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred.", "type": "internal_error"},
    )

# ── Register API routes ───────────────────────────────────────────────────────
from app.routes.health import router as health_router
from app.routes.database import router as database_router
from app.routes.query import router as query_router
from app.routes.import_routes import router as import_router
from app.routes.auth import router as auth_router
from app.routes.dashboards import router as dashboards_router
from app.routes.connections import router as connections_router
from app.routes.export import router as export_router
from app.routes.conversations import router as conversations_router
from app.routes.alerts import router as alerts_router

app.include_router(health_router, prefix="/api")
app.include_router(database_router, prefix="/api")
app.include_router(query_router, prefix="/api")
app.include_router(import_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(dashboards_router, prefix="/api")
app.include_router(connections_router, prefix="/api")
app.include_router(export_router, prefix="/api")
app.include_router(conversations_router, prefix="/api")
app.include_router(alerts_router, prefix="/api")

# ── Serve frontend static files ──────────────────────────────────────────────
frontend_path = Path(__file__).resolve().parent.parent.parent / "frontend"
if not frontend_path.exists():
    # Fallback to local sibling directory
    frontend_path = Path.cwd() / "frontend"
if frontend_path.exists():
    app.mount("/", StaticFiles(directory=str(frontend_path), html=True), name="frontend")
    logger.info("Serving frontend from: %s", frontend_path)
else:
    logger.warning("Frontend directory not found at: %s", frontend_path)
