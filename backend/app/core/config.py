from pydantic_settings import BaseSettings
from functools import lru_cache
from pathlib import Path

# .env lives at project root (one level above backend/)
_ENV_FILE = Path(__file__).parent.parent.parent.parent / ".env"


class Settings(BaseSettings):
    # LLM: Anthropic is used if set, otherwise Groq
    anthropic_api_key: str = ""
    groq_api_key: str = ""

    # Supabase (optional at startup — required for auth/db features)
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""

    # Gmail OAuth2
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_redirect_uri: str = "http://localhost:8000/api/auth/gmail/callback"

    # Tavily
    tavily_api_key: str = ""

    # Redis / Celery
    redis_url: str = "redis://localhost:6379/0"

    # Stripe
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""

    # App
    secret_key: str = "dev-secret-change-in-production"
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"

    # Email polling interval (seconds)
    gmail_poll_interval: int = 300

    class Config:
        env_file = str(_ENV_FILE)
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()
