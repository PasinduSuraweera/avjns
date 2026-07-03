"""Centralized configuration. Secrets come from env vars only (SUPER PROMPT §2)."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- LLM (Groq) ----
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-120b", alias="AVJNS_GROQ_MODEL")

    # ---- Reasoning-effort tiers (token optimization) ----
    # gpt-oss-120b is a reasoning model: it spends tokens on hidden reasoning
    # before emitting content, and those tokens count against the bill + latency.
    # We tier effort so simple/non-critical calls (triage, intake, chitchat)
    # reason minimally, while the safety gates (Safety Sentinel, Critic) keep
    # enough effort to never compromise recall. All three are env-overridable.
    reasoning_effort_minimal: str = Field(
        default="low", alias="AVJNS_REASONING_EFFORT_MINIMAL"
    )
    reasoning_effort_standard: str = Field(
        default="low", alias="AVJNS_REASONING_EFFORT_STANDARD"
    )
    reasoning_effort_critical: str = Field(
        default="medium", alias="AVJNS_REASONING_EFFORT_CRITICAL"
    )

    # ---- Supabase ----
    supabase_url: str = Field(default="", alias="SUPABASE_URL")
    supabase_service_key: str = Field(default="", alias="SUPABASE_SERVICE_KEY")

    # ---- Embeddings ----
    embed_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2", alias="AVJNS_EMBED_MODEL"
    )

    # ---- Agentic budgets (§3.4) ----
    # Retrieval loops default to 2: one direct pass, plus at most one broadened
    # reformulation if coverage is weak/none. (Was 3; combined with LLM per-chunk
    # grading that produced dozens of Groq calls per turn. Similarity grading is
    # now LLM-free and one extra loop is enough to recover weak coverage.)
    max_retrieval_loops: int = Field(default=2, alias="AVJNS_MAX_RETRIEVAL_LOOPS")
    max_critic_revisions: int = Field(default=2, alias="AVJNS_MAX_CRITIC_REVISIONS")
    max_clarify_questions: int = Field(default=4, alias="AVJNS_MAX_CLARIFY_QUESTIONS")

    # ---- Retrieval tuning ----
    retrieval_k: int = Field(default=5, alias="AVJNS_RETRIEVAL_K")
    relevance_threshold: float = Field(default=0.5, alias="AVJNS_RELEVANCE_THRESHOLD")

    # ---- Privacy / ops ----
    debug_logging: bool = Field(default=False, alias="AVJNS_DEBUG_LOGGING")
    enable_admin_ingest: bool = Field(default=False, alias="AVJNS_ENABLE_ADMIN_INGEST")

    # ---- CORS ----
    # Comma-separated allowlist of browser origins permitted to call the API.
    # Defaults to the local dev origins (static preview + Next.js dev server).
    # Set to "*" to allow any origin (NOT recommended in production).
    cors_origins: str = Field(
        default="http://127.0.0.1:3000,http://localhost:3000",
        alias="AVJNS_CORS_ORIGINS",
    )

    @field_validator("cors_origins")
    @classmethod
    def _strip_cors(cls, v: str) -> str:
        return v.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        """Parsed, de-duplicated list of allowed origins (or ['*'])."""
        items = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        if "*" in items:
            return ["*"]
        # preserve order, drop dupes
        return list(dict.fromkeys(items))

    @property
    def groq_configured(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
