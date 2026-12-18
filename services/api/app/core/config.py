from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET = "dev-only-secret-change-me-dev-only-secret"  # noqa: S105
_DEV_FIELD_KEY = "ZGV2LW9ubHktZmllbGQta2V5LTMyLWJ5dGVzLXh4eHg="  # noqa: S105
# The demo seed's development password (app/demo_seed.py), refused for staging accounts.
_PUBLISHED_DEMO_PASSWORD = "Demo-pass-2026!"  # noqa: S105


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AAROGYA_", env_file=".env", extra="ignore")

    # "staging" is a test server on the internet: production's security rules, invented patients
    # only (AAROGYA_TEST_DATA_ONLY must confirm it), and stand-in providers allowed.
    environment: Literal["development", "test", "staging", "production"] = "development"
    # Staging only: the operator's confirmation that no real patient's data will be entered.
    test_data_only: bool = False
    # Staging only: the password `demo-seed` gives the demo accounts (12+ characters, not the
    # published development password). Empty: demo-seed refuses to run.
    demo_password: SecretStr = SecretStr("")
    database_url: str = "postgresql+psycopg://aarogya_app:aarogya_app@localhost:5432/aarogya"
    jwt_secret: str = _DEV_SECRET
    jwt_algorithm: str = "HS256"
    # Base64 of 32 random bytes. Encrypts sensitive identifiers (e.g. ABHA numbers) and keys
    # their blind index. Losing it makes those identifiers unrecoverable: back it up.
    field_encryption_key: str = _DEV_FIELD_KEY
    # Older keys, comma separated, kept only while data is re-encrypted after a rotation.
    field_encryption_previous_keys: str = ""
    # Keys for the prescription seal: base64 of 32 random bytes each, comma separated; the first
    # signs new seals and all are accepted when checking. Empty: derived from the field
    # encryption key (the original behaviour), so rotating that key also affects seals.
    seal_keys: str = ""
    access_token_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_days: int = Field(default=14, ge=1, le=90)
    max_failed_logins: int = Field(default=5, ge=3)
    lockout_minutes: int = Field(default=15, ge=1)
    cors_origins: list[str] = []
    # Shared store for rate limits across API processes. Empty: limits are kept per process.
    redis_url: str = ""
    log_level: str = "INFO"
    # Bearer token for GET /metrics. Empty: the endpoint is disabled in production and open in dev.
    metrics_token: str = ""
    max_request_bytes: int = Field(default=5_000_000, ge=10_000, le=50_000_000)
    # Speech. No default provider in production: a deployment must choose one deliberately.
    llm_provider: str = ""
    # Anthropic (Claude), official SDK (app/ai/anthropic_llm.py). Registered only with a key.
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: str = "claude-opus-5-5"
    # A model you run yourself (vLLM, Ollama, ...): app/ai/self_hosted.py. Off without an address.
    self_hosted_llm_url: str = ""
    self_hosted_llm_model: str = ""
    self_hosted_llm_api_key: SecretStr = SecretStr("")
    self_hosted_llm_json_mode: bool = False
    # Let a reasoning model (MedGemma 2, Gemma 4) reason before answering. Slower; only the final
    # answer is used. Raise AAROGYA_LLM_TIMEOUT_SECONDS when this is on.
    self_hosted_llm_thinking: bool = False
    # Extra fields for the server's request, as JSON, e.g. {"top_p": 0.95}. Cannot replace the
    # model, messages or streaming. Server-specific; check your server's documentation.
    self_hosted_llm_extra_body: dict[str, Any] = {}
    embedding_provider: str = ""
    llm_timeout_seconds: float = Field(default=60.0, gt=0, le=120)
    ai_analyses_per_minute: int = Field(default=6, ge=1, le=60)
    # Reading outside reports into proposals (app/modules/documents). "" is off; "development"
    # returns invented reports; "medical_data_toolkit" calls Google Health's toolkit at the URL.
    document_extractor: Literal["", "development", "medical_data_toolkit"] = ""
    document_extractor_url: str = ""
    # Google Health's MedASR on your own server, for evaluating dictation (app/speech/medasr.py).
    medasr_url: str = ""
    speech_provider: str = ""
    # Sarvam AI streaming speech-to-text (see app/speech/sarvam.py). Registered only with a key.
    sarvam_api_key: SecretStr = SecretStr("")
    sarvam_model: str = "saaras:v4"
    sarvam_mode: Literal["transcribe", "verbatim", "translit", "codemix"] = "transcribe"
    # Live test: a fixed language wrote Hindi in Roman letters; auto-detect did better.
    sarvam_use_language_hint: bool = False
    # Per worker process, per minute; 0 turns a limit off. See app/core/ratelimit.py.
    login_attempts_per_minute_per_ip: int = 60
    patient_searches_per_minute_per_user: int = 60
    sarvam_url: str = "wss://api.sarvam.ai/speech-to-text/ws"
    # The same key serves Sarvam's REST services. Each is chosen explicitly: nothing is sent to
    # Sarvam unless its provider is set to "sarvam".
    sarvam_rest_url: str = "https://api.sarvam.ai"
    sarvam_llm_model: str = "sarvam-105b"
    translation_provider: str = ""  # "" (off) or "sarvam"
    tts_provider: str = ""  # "" (off) or "sarvam"
    speech_fallback_provider: str = ""
    speech_monitor_interval_seconds: float = Field(default=2.0, gt=0, le=30)
    speech_max_session_seconds: int = Field(default=3600, ge=60, le=14400)
    # Retained audio. "local": encrypted files under audio_store_path. "s3": encrypted objects in
    # S3-compatible storage, spooled under audio_store_path while a recording is open. Credentials
    # come from the standard AWS chain (environment or role), never from these settings.
    audio_store: Literal["local", "s3"] = "local"
    audio_store_path: str = "/tmp/aarogya-audio"  # noqa: S108
    audio_s3_bucket: str = ""
    audio_s3_prefix: str = "audio/"
    audio_s3_endpoint_url: str = ""  # for S3-compatible services; empty means AWS
    audio_s3_region: str = ""
    audio_s3_server_side_encryption: Literal["", "AES256", "aws:kms"] = ""
    audio_s3_kms_key_id: str = ""
    # Vendors approved to receive patient data: each needs a signed data-processing agreement
    # covering residency, retention and training for the exact service used. Production refuses to
    # start if any configured provider, including the speech fallback, is missing from this list.
    patient_data_providers: list[str] = []
    # Refuse to serve recordings from more than one process (see app/core/instance.py).
    # None means on in production and off elsewhere.
    single_instance_guard: bool | None = None

    @model_validator(mode="after")
    def _defaults_and_production_rules(self) -> "Settings":
        if self.environment in ("development", "test"):
            self.speech_provider = self.speech_provider or "development"
            self.llm_provider = self.llm_provider or "development"
            self.embedding_provider = self.embedding_provider or "development"
        if self.self_hosted_llm_url:
            from app.ai.self_hosted import address_problem

            problem = address_problem(self.self_hosted_llm_url)
            if problem:
                raise ValueError(f"AAROGYA_SELF_HOSTED_LLM_URL {problem}")
            from app.ai.self_hosted import PROTECTED

            clash = PROTECTED & set(self.self_hosted_llm_extra_body)
            if clash:
                raise ValueError(
                    "AAROGYA_SELF_HOSTED_LLM_EXTRA_BODY may not set " + ", ".join(sorted(clash))
                )
            if not self.self_hosted_llm_model:
                raise ValueError("AAROGYA_SELF_HOSTED_LLM_MODEL is required with a model address")
        if self.document_extractor == "medical_data_toolkit":
            from app.modules.documents.extractor import address_problem

            problem = (
                address_problem(self.document_extractor_url)
                if self.document_extractor_url
                else "is required"
            )
            if problem:
                raise ValueError(f"AAROGYA_DOCUMENT_EXTRACTOR_URL {problem}")
        if self.medasr_url:
            from app.ai.self_hosted import address_problem as medasr_problem

            problem = medasr_problem(self.medasr_url)
            if problem:
                raise ValueError(f"AAROGYA_MEDASR_URL {problem}")
        if self.audio_store == "s3" and not self.audio_s3_bucket:
            raise ValueError("AAROGYA_AUDIO_S3_BUCKET is required with AAROGYA_AUDIO_STORE=s3")
        if self.audio_s3_kms_key_id and self.audio_s3_server_side_encryption != "aws:kms":
            raise ValueError(
                "AAROGYA_AUDIO_S3_KMS_KEY_ID needs AAROGYA_AUDIO_S3_SERVER_SIDE_ENCRYPTION=aws:kms"
            )
        if self.internet_facing:
            where = self.environment
            if self.jwt_secret == _DEV_SECRET or len(self.jwt_secret) < 32:
                raise ValueError(f"AAROGYA_JWT_SECRET must be set to a strong secret in {where}")
            if not self.sarvam_rest_url.startswith("https://"):
                raise ValueError(f"AAROGYA_SARVAM_REST_URL must be https:// in {where}")
            if not self.sarvam_url.startswith("wss://"):
                raise ValueError(f"AAROGYA_SARVAM_URL must be a wss:// URL in {where}")
            if "*" in self.cors_origins:
                raise ValueError(f"AAROGYA_CORS_ORIGINS must list origins explicitly in {where}")
            if self.database_url.startswith("postgresql+psycopg://aarogya_app:aarogya_app@"):
                raise ValueError("AAROGYA_DATABASE_URL still uses the development password")
            if self.field_encryption_key == _DEV_FIELD_KEY:
                raise ValueError(f"AAROGYA_FIELD_ENCRYPTION_KEY must be set in {where}")
        if self.environment == "staging":
            if not self.test_data_only:
                raise ValueError(
                    "AAROGYA_TEST_DATA_ONLY=true is required in staging: it confirms that only "
                    "invented patients will be entered. A staging server has no data-processing "
                    "agreements behind it and must never hold a real patient's data."
                )
            demo = self.demo_password.get_secret_value()
            if demo and (len(demo) < 12 or demo == _PUBLISHED_DEMO_PASSWORD):
                raise ValueError(
                    "AAROGYA_DEMO_PASSWORD must be 12 or more characters and not the published "
                    "development password"
                )
        if self.environment == "production":
            if self.document_extractor == "development":
                raise ValueError(
                    "AAROGYA_DOCUMENT_EXTRACTOR=development invents reports; not in production"
                )
            approved = {p.strip().lower() for p in self.patient_data_providers}
            for setting, value in self.external_providers().items():
                if value not in approved:
                    raise ValueError(
                        f"AAROGYA_{setting.upper()}={value} is not in "
                        "AAROGYA_PATIENT_DATA_PROVIDERS. A provider may receive patient data only "
                        "after its data-processing agreement is signed; list it there once it is."
                    )
        if self.single_instance_guard is None:
            # With Redis, live state is shared and several instances may serve recordings.
            self.single_instance_guard = self.internet_facing and not self.redis_url
        return self

    @property
    def internet_facing(self) -> bool:
        """Production and staging: strong secrets, TLS, no API docs, HSTS, a /metrics token."""
        return self.environment in ("staging", "production")

    def external_providers(self) -> dict[str, str]:
        """Every setting that names a service patient data would be sent to, with its value."""
        chosen = {
            "speech_provider": self.speech_provider,
            "speech_fallback_provider": self.speech_fallback_provider,
            "llm_provider": self.llm_provider,
            "embedding_provider": self.embedding_provider,
            "translation_provider": self.translation_provider,
            "tts_provider": self.tts_provider,
            "document_extractor": self.document_extractor,
            "medasr": "medasr" if self.medasr_url else "",
        }
        return {k: v.strip().lower() for k, v in chosen.items() if v.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
