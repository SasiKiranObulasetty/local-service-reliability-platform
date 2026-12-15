"""Application configuration loaded from environment variables with safe local defaults."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
FRONTEND_DIR = BASE_DIR / "frontend"


def get_database_url() -> str:
    return os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'local_service_platform.db').as_posix()}")


def get_auth_secret() -> str:
    return os.getenv("AUTH_SECRET", "dev-local-service-reliability-secret-key-change-in-prod")


def get_token_ttl_seconds() -> int:
    try:
        return max(300, int(os.getenv("TOKEN_TTL_SECONDS", "86400")))
    except ValueError:
        return 86400


def get_seed_data_path() -> Path:
    custom = os.getenv("SEED_DATA_PATH")
    return Path(custom) if custom else DATA_DIR / "seed_data.json"


def should_auto_seed() -> bool:
    return os.getenv("AUTO_SEED_DEMO_DATA", "true").lower() in {"1", "true", "yes"}
