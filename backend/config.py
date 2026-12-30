from functools import lru_cache
from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    APP_NAME: str = "Permission Track"
    APP_VERSION: str = "2.0.0"
    ENVIRONMENT: str = "development"

    MONGODB_URI: str = Field(
        default="mongodb://127.0.0.1:27017",
        validation_alias=AliasChoices("MONGO_URI", "MONGODB_URI"),
    )
    MONGODB_DB_NAME: str = "permission_track"

    JWT_SECRET_KEY: str = Field(
        default="dev-permission-track-jwt-secret-key-change-in-production",
        validation_alias=AliasChoices("JWT_SECRET", "JWT_SECRET_KEY"),
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRY_MINUTES: int = 60
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"

    TOTP_MASTER_KEY: str = "dev-permission-track-totp-master-key-change-in-production"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174,http://localhost:3000,https://permission-track-navy.vercel.app"
    FRONTEND_URL: str = "http://localhost:5173"

    UPLOAD_DIR: str = str(BASE_DIR / "uploads")
    MAX_UPLOAD_BYTES: int = 5 * 1024 * 1024  # 5 MB
    ATTENDANCE_MIN_PCT: float = 75.0
    QR_TOKEN_TTL_SECONDS: int = 120

    EMAIL_VERIFICATION_REQUIRED: bool = True
    EMAIL_VERIFICATION_EXPIRE_MINUTES: int = 1440  # 24 hours
    ALLOWED_COLLEGE_EMAIL_DOMAINS: str = ""
    EMAIL_PROVIDER: str = "auto"  # auto | smtp | resend | brevo
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = ""
    BREVO_API_KEY: str = ""
    BREVO_FROM_EMAIL: str = ""

    AI_PROVIDER: str = "auto"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]
        prod_frontend = "https://permission-track-navy.vercel.app"
        if prod_frontend not in origins:
            origins.append(prod_frontend)
        return origins

    @property
    def allowed_domain_list(self) -> list[str]:
        return [d.strip().lower() for d in self.ALLOWED_COLLEGE_EMAIL_DOMAINS.split(",") if d.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
