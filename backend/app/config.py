"""
QueryMind AI - Application Configuration
Loads settings securely from environment variables using python-dotenv and Pydantic Settings.
"""
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings

# ── Securely load .env using python-dotenv ─────────────────────────────────
# Searches: 1) backend/.env, 2) project root .env, 3) current working directory
_backend_dir = Path(__file__).resolve().parent.parent  # backend/
_project_root = _backend_dir.parent                    # QueryMind-AI/

_env_candidates = [
    _backend_dir / ".env",
    _project_root / ".env",
    Path.cwd() / ".env",
]

for _candidate in _env_candidates:
    if _candidate.is_file():
        load_dotenv(dotenv_path=_candidate, override=False)


class Settings(BaseSettings):
    # App
    app_name: str = "QueryMind AI"
    app_version: str = "1.0.0"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    debug: bool = True

    # Gemini
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"

    # Database
    database_url: str = "sqlite:///./querymind.db"

    # Query Safety
    max_rows: int = 500
    query_timeout_seconds: int = 30

    # File Upload
    max_upload_size_mb: int = 10
    allowed_extensions: str = "csv"

    # Upload directory
    upload_dir: str = "uploads"

    # JWT Authentication & Multi-Tenancy
    jwt_secret_key: str = "querymind-super-secure-production-secret-key-change-in-env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 24 hours

    model_config = {
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


@lru_cache()
def get_settings() -> Settings:
    return Settings()
