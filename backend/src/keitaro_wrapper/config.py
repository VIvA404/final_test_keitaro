from pathlib import Path

from pydantic import Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_ENV_FILE, ".env"), env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    database_url: str = Field(default="postgresql+psycopg://keitaro:keitaro@127.0.0.1:5433/keitaro", repr=False)

    @field_validator("database_url")
    @classmethod
    def use_psycopg(cls, value: str) -> str:
        try:
            url = make_url(value)
        except ArgumentError as exc:
            raise ValueError("DATABASE_URL must be a PostgreSQL URL for Psycopg") from exc
        if url.drivername not in {"postgres", "postgresql", "postgresql+psycopg"}:
            raise ValueError("DATABASE_URL must be a PostgreSQL URL for Psycopg")
        return url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)


class Settings(DatabaseSettings):
    keitaro_base_url: str = "https://keitaro-for-tests.etolegko.com/admin_api/v1"
    keitaro_api_key: SecretStr = SecretStr("")
    keitaro_timeout: float = Field(default=15.0, gt=0)
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"])

    @field_validator("keitaro_base_url")
    @classmethod
    def validate_keitaro_base_url(cls, value: str) -> str:
        url = HttpUrl(value)
        if url.query or url.fragment or url.username or url.password:
            raise ValueError("KEITARO_BASE_URL must omit credentials, query, and fragment")
        return str(url).rstrip("/")
