"""Environment-based configuration for VERITAS AI.

Configuration precedence (highest to lowest):
1. Process / OS environment variables (never overwritten by .env files)
2. backend/.env (overrides root .env for unset variables)
3. Project root .env (fallback defaults)
4. Built-in Pydantic defaults

Never hardcode API keys or secrets in this file.
"""

from pathlib import Path
import os

from dotenv import dotenv_values
from pydantic import BaseModel, Field, SecretStr

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
ROOT_ENV_PATH = ROOT_DIR / ".env"
BACKEND_ENV_PATH = BACKEND_DIR / ".env"

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

_PLACEHOLDER_KEY_VALUES = frozenset(
    {
        "your_gemini_api_key_here",
        "your_api_key_here",
        "your-api-key-here",
        "changeme",
        "replace_me",
        "placeholder",
        "none",
        "null",
    }
)


def _load_env_files() -> None:
    """Load root .env and backend/.env without overriding existing OS env vars."""
    merged: dict[str, str] = {}
    for env_path in (ROOT_ENV_PATH, BACKEND_ENV_PATH):
        if env_path.is_file():
            for key, value in dotenv_values(env_path).items():
                if value is not None:
                    merged[key] = value
    for key, value in merged.items():
        os.environ.setdefault(key, value)


_load_env_files()


def _parse_cors_origins(raw_value: str) -> list[str]:
    return [origin.strip() for origin in raw_value.split(",") if origin.strip()]


def is_placeholder_api_key(value: str) -> bool:
    """Return True if value is empty or looks like an unedited placeholder."""
    cleaned = value.strip()
    if not cleaned:
        return True
    lowered = cleaned.lower()
    if lowered in _PLACEHOLDER_KEY_VALUES:
        return True
    if lowered.startswith("your_") or lowered.startswith("<your"):
        return True
    return False


class Settings(BaseModel):
    """Typed application settings loaded from environment variables."""

    app_name: str = Field(default="VERITAS AI")
    app_version: str = Field(default="0.2.0")
    app_env: str = Field(default="development")
    app_host: str = Field(default="127.0.0.1")
    app_port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    database_url: str = Field(default="sqlite:///./backend/veritas_ai.db")

    # Gemini configuration (masked via SecretStr; never returned in API responses)
    gemini_api_key: SecretStr = Field(default_factory=lambda: SecretStr(""), repr=False)
    gemini_model: str = Field(default=DEFAULT_GEMINI_MODEL)
    gemini_timeout_seconds: int = Field(default=30, ge=1, le=300)
    gemini_max_retries: int = Field(default=2, ge=0, le=5)
    gemini_retry_initial_delay: float = Field(default=0.75, ge=0.0, le=30.0)
    gemini_retry_max_delay: float = Field(default=8.0, ge=0.0, le=60.0)

    # Input & API protection limits
    research_max_question_length: int = Field(default=2000, ge=100, le=10000)
    rate_limit_rpm: int = Field(default=30, ge=1, le=1000)

    # Tavily web evidence retrieval (backend-only; masked via SecretStr)
    tavily_api_key: SecretStr = Field(default_factory=lambda: SecretStr(""), repr=False)
    tavily_base_url: str = Field(default="https://api.tavily.com")
    tavily_timeout_seconds: int = Field(default=20, ge=1, le=120)
    tavily_max_retries: int = Field(default=2, ge=0, le=4)
    tavily_retry_initial_delay: float = Field(default=0.6, ge=0.0, le=15.0)
    tavily_retry_max_delay: float = Field(default=6.0, ge=0.0, le=30.0)
    tavily_max_results_per_debate: int = Field(default=5, ge=1, le=10)
    tavily_max_extract_urls: int = Field(default=5, ge=1, le=10)
    tavily_max_excerpt_chars: int = Field(default=3000, ge=200, le=4000)

    @property
    def gemini_configured(self) -> bool:
        """Return True only when a non-placeholder Gemini API key is set."""
        return not is_placeholder_api_key(self.get_gemini_api_key())

    def get_gemini_api_key(self) -> str:
        """Return the raw API key for backend-only SDK initialization."""
        return self.gemini_api_key.get_secret_value().strip()

    @property
    def tavily_configured(self) -> bool:
        """Return True only when a non-placeholder Tavily API key is set."""
        return not is_placeholder_api_key(self.get_tavily_api_key())

    def get_tavily_api_key(self) -> str:
        """Return the raw Tavily API key for backend-only HTTP calls."""
        return self.tavily_api_key.get_secret_value().strip()

    def masked_summary(self) -> dict[str, object]:
        """Return a log-safe dictionary of configuration without secret values."""
        return {
            "app_name": self.app_name,
            "app_version": self.app_version,
            "app_env": self.app_env,
            "gemini_configured": self.gemini_configured,
            "gemini_model": self.gemini_model,
            "gemini_timeout_seconds": self.gemini_timeout_seconds,
            "gemini_max_retries": self.gemini_max_retries,
            "tavily_configured": self.tavily_configured,
            "tavily_max_results_per_debate": self.tavily_max_results_per_debate,
            "tavily_max_extract_urls": self.tavily_max_extract_urls,
            "research_max_question_length": self.research_max_question_length,
            "env_files_found": [
                str(p.relative_to(ROOT_DIR))
                for p in (ROOT_ENV_PATH, BACKEND_ENV_PATH)
                if p.is_file()
            ],
        }


def get_settings() -> Settings:
    """Build settings from the current environment."""
    return Settings(
        app_name=os.getenv("APP_NAME", "VERITAS AI"),
        app_version=os.getenv("APP_VERSION", "0.1.0"),
        app_env=os.getenv("APP_ENV", "development"),
        app_host=os.getenv("APP_HOST", "127.0.0.1"),
        app_port=int(os.getenv("APP_PORT", "8000")),
        cors_origins=_parse_cors_origins(
            os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        ),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./backend/veritas_ai.db"),
        gemini_api_key=SecretStr(os.getenv("GEMINI_API_KEY", "")),
        gemini_model=os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip()
        or DEFAULT_GEMINI_MODEL,
        gemini_timeout_seconds=int(os.getenv("GEMINI_TIMEOUT_SECONDS", "30")),
        gemini_max_retries=int(os.getenv("GEMINI_MAX_RETRIES", "2")),
        gemini_retry_initial_delay=float(os.getenv("GEMINI_RETRY_INITIAL_DELAY", "0.75")),
        gemini_retry_max_delay=float(os.getenv("GEMINI_RETRY_MAX_DELAY", "8.0")),
        research_max_question_length=int(
            os.getenv("RESEARCH_MAX_QUESTION_LENGTH", "2000")
        ),
        rate_limit_rpm=int(os.getenv("RATE_LIMIT_RPM", "30")),
        tavily_api_key=SecretStr(os.getenv("TAVILY_API_KEY", "")),
        tavily_base_url=os.getenv("TAVILY_BASE_URL", "https://api.tavily.com").strip().rstrip("/")
        or "https://api.tavily.com",
        tavily_timeout_seconds=int(os.getenv("TAVILY_TIMEOUT_SECONDS", "20")),
        tavily_max_retries=int(os.getenv("TAVILY_MAX_RETRIES", "2")),
        tavily_retry_initial_delay=float(os.getenv("TAVILY_RETRY_INITIAL_DELAY", "0.6")),
        tavily_retry_max_delay=float(os.getenv("TAVILY_RETRY_MAX_DELAY", "6.0")),
        tavily_max_results_per_debate=int(os.getenv("TAVILY_MAX_RESULTS_PER_DEBATE", "5")),
        tavily_max_extract_urls=int(os.getenv("TAVILY_MAX_EXTRACT_URLS", "5")),
        tavily_max_excerpt_chars=int(os.getenv("TAVILY_MAX_EXCERPT_CHARS", "3000")),
    )
