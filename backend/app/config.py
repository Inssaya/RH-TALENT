"""Application settings, read from environment variables (see .env.example)."""
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "development"  # development | test | production
    public_url: str = "http://localhost:3000"
    secret_key: str = "change-me-in-production-please-use-64-random-chars"
    database_url: str = "postgresql+psycopg://talentmatch:talentmatch@localhost:5432/talentmatch"
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:3000"
    tavily_api_key: str = ""
    # daily site scrapers (ai/scrape_runner.py)
    scrape_max_new_per_run: int = 150  # new offers fetched per site per day: a dial for "more jobs"
    scrape_delay_s: float = 3.0        # polite gap between two requests to the same host
    scrape_time_budget_s: int = 1800   # a run stops starting new batches after this long
    # sessions
    session_minutes: int = 60 * 24 * 7
    cookie_secure: bool = False
    magic_link_days: int = 30

    # background tasks: when true, tasks run inline (tests, single-process dev)
    tasks_eager: bool = False

    # storage
    storage_backend: str = "local"  # local | s3
    storage_dir: str = "./var/storage"
    s3_endpoint: str = ""
    s3_bucket: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "eu-central"
    max_upload_mb: int = 10

    # AI providers. Without a key the platform runs in rule-based "degraded" mode.
    mistral_api_key: str = ""
    # Hybrid mode: comma-separated list of LLM call kinds allowed to use the model; empty = all kinds.
    # Used with a small local model (Ollama) so it only touches low-stakes wording, never scoring.
    llm_kinds: str = ""
    # Speech-to-text for the voice interview (OpenAI-compatible /audio/transcriptions). Empty key = voice disabled.
    stt_api_key: str = ""
    stt_base_url: str = "https://api.openai.com/v1"
    stt_model: str = "whisper-1"
    stt_max_seconds: int = 240
    llm_timeout: int = 60
    mistral_base_url: str = "https://api.mistral.ai/v1"
    llm_model: str = "mistral-small-latest"
    ocr_model: str = "mistral-ocr-latest"
    # OCR is a Mistral-only endpoint. These default to the Mistral settings above, but can be set apart
    # (e.g. when the chat model runs on another OpenAI-compatible provider, OCR must still hit Mistral).
    ocr_base_url: str = ""
    ocr_api_key: str = ""
    embeddings_provider: str = "hash"  # hash | bge-m3 | mistral
    embed_url: str = ""  # embedding service (docker compose `embed`), used when embeddings_provider = bge-m3
    embedding_dim: int = 1024
    sem_low: float = 0.05   # cosine mapped to 0 (calibrated per embeddings provider)
    sem_high: float = 0.55  # cosine mapped to 1
    # Relevance floor of the "AI search" (short query vs job text). A different population from CV vs job, so it can
    # be set on its own; unset = use sem_low. With bge-m3, nonsense queries peak around 0.39 and real ones start near 0.52.
    ai_search_min_cos: float | None = None

    @field_validator("ai_search_min_cos", mode="before")
    @classmethod
    def _empty_means_unset(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    # cosine at which a CV experience counts as "relevant to the job" (scoring._relevant_months)
    exp_relevance_cos: float = 0.6
    ai_daily_cv_cap_per_org: int = 2000
    ai_daily_chat_cap_per_org: int = 300

    # e-mail (SMTP, e.g. Brevo). Empty host = log to console.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = "TalentMatch <no-reply@talentmatch.local>"

    # anti-abuse
    turnstile_secret: str = ""
    clamav_host: str = ""
    clamav_port: int = 3310
    rate_limit_enabled: bool = True

    # GDPR
    notice_version: str = "2026-11"
    retention_months: int = 24
    erasure_days: int = 30
    reject_undo_minutes: int = 10

    # bootstrap admin (created by `tm bootstrap`)
    admin_email: str = ""
    admin_password: str = ""

    sentry_dsn: str = ""

    @property
    def is_prod(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
