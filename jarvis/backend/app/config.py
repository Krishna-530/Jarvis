"""
config.py — Centralised settings loader for Jarvis backend.
Reads all environment variables from the .env file via pydantic-settings.

Phase 1 keys: GROQ_API_KEY, SUPABASE_URL, SUPABASE_KEY
Phase 2 keys: TAVILY_API_KEY, OPENWEATHER_API_KEY, NEWSAPI_KEY, ALPHAVANTAGE_API_KEY
"""

from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    All runtime configuration for Jarvis.
    Values are loaded from environment variables or a .env file automatically.
    """

    # ── Groq LLM ──────────────────────────────────────────────────────────────
    groq_api_key: str

    # ── Supabase ──────────────────────────────────────────────────────────────
    supabase_url: str
    supabase_key: str

    # ── App Behaviour ─────────────────────────────────────────────────────────
    default_user_id: str = "default_user"
    summary_threshold: int = 10          # Summarise after every N messages

    # ── LLM Model ─────────────────────────────────────────────────────────────
    groq_model: str = "llama-3.1-8b-instant"
    llm_temperature: float = 0.0
    llm_max_tokens: int = 512

    # ── Phase 2: Real-Time Tool API Keys ──────────────────────────────────────
    # Optional so the server boots even if some keys are not yet configured.
    # Each tool validates its own key at call time and returns a graceful error.

    # Tavily web search — https://app.tavily.com
    tavily_api_key: Optional[str] = None

    # OpenWeatherMap current weather — https://openweathermap.org/api
    openweather_api_key: Optional[str] = None

    # NewsAPI top headlines — https://newsapi.org
    newsapi_key: Optional[str] = None

    # Alpha Vantage stock quotes — https://www.alphavantage.co
    alphavantage_api_key: Optional[str] = None

    # Picovoice access key for wake word detection
    picovoice_access_key: Optional[str] = None

    model_config = SettingsConfigDict(
        env_file=".env",          # Load from .env in the working directory
        env_file_encoding="utf-8",
        case_sensitive=False,     # GROQ_API_KEY == groq_api_key
        extra="ignore",           # Silently ignore unknown env vars
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Returns a cached singleton Settings instance.
    Using lru_cache ensures .env is read only once per process lifetime.
    """
    return Settings()


# Module-level convenience export
settings: Settings = get_settings()
