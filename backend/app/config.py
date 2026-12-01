import json
import os
from pathlib import Path
from typing import List, Union
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent
DATA_DIR = Path("/tmp/prospectai_data") if os.environ.get("VERCEL") else (ROOT_DIR / "data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

class Settings(BaseSettings):
    # App
    APP_NAME: str = "ProspectAI"
    VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    
    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000"
    ]

    # Database
    DATABASE_URL: str = f"sqlite+aiosqlite:///{DATA_DIR / 'prospectai.db'}"

    # Ollama / Local AI
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen3:1.7b"
    LLM_TIMEOUT_SECONDS: float = 60.0
    LLM_TEMPERATURE: float = 0.2
    MOCK_LLM_FALLBACK: bool = True  # Allows testing without blocking if Ollama is starting

    # Safety Controls (Mandatory)
    SAFE_TEST_MODE: bool = True
    AUTO_REPLY_ENABLED: bool = True
    AUTOPILOT_ENABLED: bool = True
    AUTOPILOT_HOUR: int = 0
    DEFAULT_DAILY_LIMIT: int = 20
    MAX_FOLLOW_UPS_PER_LEAD: int = 2
    MIN_FOLLOW_UP_DAYS: int = 3
    REQUIRE_HUMAN_APPROVAL: bool = True

    # Email Integrations
    EMAIL_PROVIDER: str = "test_mode"  # test_mode | resend | gmail | smtp
    GMAIL_CLIENT_ID: str = ""
    GMAIL_CLIENT_SECRET: str = ""
    GMAIL_REDIRECT_URI: str = "http://localhost:8000/api/auth/gmail/callback"
    RESEND_API_KEY: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "outreach@prospectai.local"

    # Search Provider
    SEARCH_PROVIDER: str = "duckduckgo"

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def resolve_db_url(cls, v: str) -> str:
        if not v or ("sqlite" in v and ("../data" in v or "prospectai.db" in v)):
            db_path = (DATA_DIR / "prospectai.db").resolve().as_posix()
            return f"sqlite+aiosqlite:///{db_path}"
        return v

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    return parsed
            except Exception:
                return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    model_config = SettingsConfigDict(
        env_file=[str(BASE_DIR / ".env"), str(ROOT_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
