from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Anthropic
    anthropic_api_key: str

    # Supabase
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str

    # Gmail OAuth2
    gmail_client_id: str
    gmail_client_secret: str
    gmail_redirect_uri: str = "http://localhost:8000/api/auth/gmail/callback"

    # Tavily
    tavily_api_key: str

    # Redis / Celery
    redis_url: str = "redis://localhost:6379/0"

    # Stripe
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""

    # App
    secret_key: str
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"

    # Email polling interval (seconds)
    gmail_poll_interval: int = 300

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()
