from typing import Optional, List
from pydantic import BaseModel

class HealthStatus(BaseModel):
    status: str # ok | warning | error
    details: Optional[str] = None

class SystemHealthResponse(BaseModel):
    status: str
    app_version: str
    database: HealthStatus
    ollama: HealthStatus
    email_provider: HealthStatus
    active_model: str
    test_mode: bool

class SettingsUpdate(BaseModel):
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None
    safe_test_mode: Optional[bool] = None
    auto_reply_enabled: Optional[bool] = None
    autopilot_enabled: Optional[bool] = None
    autopilot_hour: Optional[int] = None
    default_daily_limit: Optional[int] = None
    max_follow_ups_per_lead: Optional[int] = None
    min_follow_up_days: Optional[int] = None
    email_provider: Optional[str] = None
    resend_api_key: Optional[str] = None
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_from_email: Optional[str] = None
    search_provider: Optional[str] = None
