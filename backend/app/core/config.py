from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv
from sqlalchemy.engine import URL

# Pick up a .env from the project root so a local run sees the same values
# docker compose passes in as environment variables.
load_dotenv()


class Settings(BaseSettings):
    # Defaults below are plain literals on purpose. Calling os.getenv() in a
    # field default freezes the value at import time — before the process
    # environment or .env can be overridden — which made settings depend on
    # import order. pydantic-settings reads the environment when Settings()
    # is constructed instead.
    APP_NAME: str = "Laycall Interviewer"
    APP_ENV: str = "development"
    DEBUG: bool = False

    # Public origin used in email links and OAuth redirects.
    APP_PUBLIC_URL: str = "http://localhost:3000"

    DB_USER: str = "pasal_user"
    DB_PASSWORD: str = "pasal_password"
    DB_HOST: str = "localhost"
    DB_PORT: str = "5432"
    DB_NAME: str = "pasal_db"

    # A complete SQLAlchemy URL. When set it wins over the DB_* parts, so a
    # deployment can point at a managed database — and the test suite at
    # SQLite — without restating every component.
    DB_URL: str | None = Field(
        default=None,
        validation_alias=AliasChoices("DATABASE_URL", "DB_URL"),
        description="Full SQLAlchemy URL; overrides the DB_* components.",
    )

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------
    SECRET_KEY: str = "dev-only-secret-change-me"
    ACCESS_TOKEN_TTL_MINUTES: int = 15
    REFRESH_TOKEN_TTL_DAYS: int = 30
    PASSWORD_RESET_TTL_MINUTES: int = 30
    EMAIL_VERIFICATION_TTL_HOURS: int = 24

    REFRESH_COOKIE_NAME: str = "laycall_refresh"
    # None means "secure unless we are explicitly running in development or
    # testing", which keeps localhost HTTP working without weakening prod.
    COOKIE_SECURE: bool | None = None
    COOKIE_SAMESITE: str = "strict"

    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]

    LOGIN_RATE_LIMIT_ATTEMPTS: int = 5
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 900
    REQUIRE_EMAIL_VERIFICATION: bool = False
    AUTO_VERIFY_EMAIL_IN_DEVELOPMENT: bool = True

    EMAIL_BACKEND: str = "console"  # console | smtp | memory
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str = "Laycall <no-reply@laycall.local>"
    SMTP_STARTTLS: bool = True

    GOOGLE_CLIENT_ID: str | None = None
    GOOGLE_CLIENT_SECRET: str | None = None
    GOOGLE_REDIRECT_URI: str | None = None

    # ------------------------------------------------------------------
    # Per-user AI credentials
    # ------------------------------------------------------------------
    # Comma-separated Fernet keys. The first key encrypts new credentials;
    # all listed keys decrypt, enabling rotation without invalidating saved
    # user keys. Required in production.
    AI_CREDENTIALS_ENCRYPTION_KEYS: str = ""

    # ------------------------------------------------------------------
    # LLM providers
    # ------------------------------------------------------------------
    OPENROUTER_API_KEY: str = "your_default_api_key"
    OPENROUTER_MODEL: str = "google/gemma-4-26b-a4b-it:free"
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    # Explicit free-only policy. The old client silently forced free models
    # for every request; model selection is now respected unless this is on.
    OPENROUTER_FREE_ONLY: bool = False
    # When the configured OpenRouter key/model fails (credit, auth, outage),
    # fall back to a shuffled free-model pool. This is an explicit policy.
    OPENROUTER_FALLBACK_TO_FREE: bool = True

    OPENROUTER_TIMEOUT: float = 90.0
    OPENROUTER_CONNECT_TIMEOUT: float = 10.0
    OPENROUTER_MAX_RETRIES: int = 3

    OPENAI_API_KEY: str | None = None
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    ANTHROPIC_API_KEY: str | None = None
    ANTHROPIC_BASE_URL: str = "https://api.anthropic.com"
    GEMINI_API_KEY: str | None = Field(default=None, validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"))
    GEMINI_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta"
    OLLAMA_BASE_URL: str | None = None
    # Any additional OpenAI-compatible endpoint (vLLM, LM Studio, a gateway).
    OPENAI_COMPATIBLE_BASE_URL: str | None = None
    OPENAI_COMPATIBLE_API_KEY: str | None = None
    OPENAI_COMPATIBLE_NAME: str = "openai-compatible"

    AI_DEFAULT_PROVIDER: str = "openrouter"
    AI_DEFAULT_MODEL: str | None = None
    # Per-task routing overrides, e.g. {"answer_evaluation": "anthropic/claude-..."}
    AI_TASK_MODELS: dict[str, str] = {}
    AI_PROVIDER_PRIORITY: list[str] = ["openrouter", "openai", "anthropic", "gemini", "ollama"]
    AI_CROSS_PROVIDER_FALLBACK: bool = True

    # Ceiling for the whole five-call question generation pipeline. Must stay
    # below the reverse proxy's read timeout (300s in frontend/nginx.conf) so
    # the request fails with a real message instead of a dropped connection.
    QUESTION_GENERATION_TIMEOUT: float = 240.0

    # ------------------------------------------------------------------
    # Storage (MinIO / S3 compatible)
    # ------------------------------------------------------------------
    MINIO_ENDPOINT: str | None = None
    MINIO_ACCESS_KEY: str | None = None
    MINIO_SECRET_KEY: str | None = None
    MINIO_BUCKET: str = "interview"
    MINIO_SECURE: bool = True
    MINIO_PUBLIC_URL: str | None = None
    MAX_RESUME_SIZE_MB: int = 10
    MAX_DOCX_UNCOMPRESSED_MB: int = 50
    RESUME_PRESIGN_TTL_SECONDS: int = 300

    # ------------------------------------------------------------------
    # Background jobs
    # ------------------------------------------------------------------
    REDIS_URL: str | None = None
    JOBS_INLINE: bool = True
    JOB_MAX_ATTEMPTS: int = 3
    WORKER_POLL_INTERVAL: float = 2.0

    # ------------------------------------------------------------------
    # AI observability / prompts
    # ------------------------------------------------------------------
    AI_TRACING_ENABLED: bool = True
    AI_TRACE_PROMPTS: bool = False
    AI_TRACE_RETENTION_DAYS: int = 30
    PROMPT_REGISTRY_ENABLED: bool = True

    # ------------------------------------------------------------------
    # Coding sandbox
    # ------------------------------------------------------------------
    CODING_SANDBOX_ENABLED: bool = False
    CODING_SANDBOX_RUNTIME: str = "docker"
    CODING_EXECUTION_TIMEOUT_SECONDS: int = 10
    CODING_MEMORY_LIMIT: str = "256m"
    CODING_CPU_LIMIT: str = "0.5"
    CODING_WORKDIR: str = "/tmp/laycall-sandbox"

    # ------------------------------------------------------------------
    # Notifications
    # ------------------------------------------------------------------
    PUSH_NOTIFICATIONS_ENABLED: bool = False
    FCM_PROJECT_ID: str | None = None
    FCM_CREDENTIALS_JSON: str | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @property
    def DATABASE_CONFIG(self) -> dict:
        return {
            "user": self.DB_USER,
            "password": self.DB_PASSWORD,
            "host": self.DB_HOST,
            "port": self.DB_PORT,
            "database": self.DB_NAME,
        }

    @property
    def DATABASE_URL(self) -> str:
        if self.DB_URL:
            return self.DB_URL
        return URL.create(
            "postgresql+asyncpg",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=int(self.DB_PORT),
            database=self.DB_NAME,
        ).render_as_string(hide_password=False)

    @property
    def IS_DEVELOPMENT(self) -> bool:
        return self.APP_ENV.lower() in {"development", "dev", "local", "testing", "test"}

    @property
    def IS_TESTING(self) -> bool:
        return self.APP_ENV.lower() in {"testing", "test"}

    @property
    def COOKIE_SECURE_EFFECTIVE(self) -> bool:
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return not self.IS_DEVELOPMENT

    @property
    def EMAIL_VERIFICATION_REQUIRED_EFFECTIVE(self) -> bool:
        if self.IS_TESTING or (self.IS_DEVELOPMENT and self.AUTO_VERIFY_EMAIL_IN_DEVELOPMENT):
            return False
        return self.REQUIRE_EMAIL_VERIFICATION

    @property
    def OAUTH_GOOGLE_ENABLED(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID and self.GOOGLE_CLIENT_SECRET)

    @property
    def STORAGE_CONFIGURED(self) -> bool:
        return bool(self.MINIO_ENDPOINT and self.MINIO_ACCESS_KEY and self.MINIO_SECRET_KEY)


@lru_cache()
def get_settings() -> Settings:
    return Settings()