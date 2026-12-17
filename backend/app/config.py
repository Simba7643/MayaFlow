
from pathlib import Path
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        case_sensitive=False
    )

    environment: str = "development"

    # Database settings
    database_url: str = "sqlite:///./data/mayaflow.db"
    migration_database_url: str = ""
    redis_url: str = ""

    public_url: str = "http://localhost:5173"
    api_url: str = "http://localhost:8000"

    allowed_origins: str = (
        "http://localhost:5173,http://localhost:8000,"
        "http://127.0.0.1:5173,http://127.0.0.1:8000"
    )

    session_secret: str = "development-only-change-before-production"
    session_hours: int = 12
    cookie_secure: bool = False

    require_email_verification: bool = True
    registration_enabled: bool = True

    upload_dir: str = "./data/uploads"
    max_upload_bytes: int = 10 * 1024 * 1024

    # Legacy SMTP settings retained during migration
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "MayaFlow <noreply@example.com>"
    smtp_starttls: bool = True

    # Resend email API settings
    resend_api_key: str = ""
    resend_from: str = "MayaFlow <onboarding@resend.dev>"

    support_email: str = ""
    dev_outbox_dir: str = "./data/dev-outbox"

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_api_version: str = "2025-04-30.basil"

    chapa_secret_key: str = ""
    chapa_webhook_secret: str = ""
    chapa_api_base: str = "https://api.chapa.global/v2"
    chapa_base_url: str = "https://api.chapa.global/v2"

    payment_currency: str = "USD"
    chapa_mode: str = "test"
    stripe_price_ids_json: str = "{}"

    ai_api_key: str = ""
    ai_base_url: str = "https://api.openai.com/v1"
    ai_model: str = "gpt-4.1-mini"
    ai_api_mode: str = "responses"

    vapid_private_key: str = ""
    vapid_public_key: str = ""
    vapid_subject: str = "mailto:ops@example.com"

    ai_input_cost_per_million: str = "0.40"
    ai_output_cost_per_million: str = "1.60"

    news_api_key: str = ""
    news_api_url: str = "https://newsapi.org/v2/everything"

    enable_demo_seed: bool = False
    trusted_hosts: str = "localhost,127.0.0.1,testserver,backend"
    log_level: str = "INFO"

    @property
    def production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def origins(self) -> list[str]:
        return [
            x.strip().rstrip("/")
            for x in self.allowed_origins.split(",")
            if x.strip()
        ]

    @property
    def email_configured(self) -> bool:
        return bool(self.resend_api_key or self.smtp_host)

    @model_validator(mode="after")
    def production_requirements(self):
        if self.production:
            if not self.database_url.startswith("postgresql"):
                raise ValueError("Production requires PostgreSQL")

            if not self.migration_database_url.startswith("postgresql"):
                raise ValueError(
                    "Production requires MIGRATION_DATABASE_URL"
                )

            if (
                len(self.session_secret) < 32
                or self.session_secret.startswith("development")
            ):
                raise ValueError(
                    "Set a random SESSION_SECRET of at least 32 characters"
                )

            if not self.cookie_secure or not self.public_url.startswith("https://"):
                raise ValueError(
                    "Production requires COOKIE_SECURE=true and HTTPS PUBLIC_URL"
                )

            if not self.resend_api_key or not self.redis_url:
                raise ValueError(
                    "Production requires RESEND_API_KEY and REDIS_URL"
                )

            if self.enable_demo_seed:
                raise ValueError("Demo seed is forbidden in production")

            if "*" in self.origins:
                raise ValueError("Wildcard origins are forbidden")

        return self


settings = Settings()
