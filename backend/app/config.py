"""Application settings, read from environment variables (and an optional .env file)."""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_INSECURE_SECRETS = {"", "change-me", "changeme", "secret"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"  # development | production | test
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/supertech"
    secret_key: str = ""  # signs the short-lived OAuth state cookie; REQUIRED outside tests

    # Google OpenID Connect
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/auth/google/callback"
    google_discovery_url: str = "https://accounts.google.com/.well-known/openid-configuration"
    frontend_url: str = "http://localhost:5173"

    # Hosting: folder holding the built website (frontend/dist). Empty = API only (local development).
    static_dir: str = ""

    # Server-side allowlist (comma separated e-mails). Checked on the server only.
    allowed_emails: Annotated[list[str], NoDecode] = ["shibunsaffer@gmail.com"]

    # Sessions / cookies
    session_cookie_name: str = "supertech_session"
    session_absolute_minutes: int = 8 * 60
    session_idle_minutes: int = 120
    cookie_secure: bool = True  # set COOKIE_SECURE=false only for plain-http local development
    cookie_samesite: str = "lax"

    # Imports
    upload_dir: str = "./uploads"
    max_upload_mb: int = 25

    # Business configuration (no accounting decisions are hard-coded; these are switches)
    cost_coverage_min: float = 0.90  # share of net sales with a recorded cost needed to show profit
    intercompany_patterns: Annotated[list[str], NoDecode] = ["SUPERTECH"]
    allow_consolidated_totals: bool = False  # keep False until intercompany treatment is approved
    salesperson_aliases: Annotated[dict[str, str], NoDecode] = {"RASHIDTC": "RASHID TC"}

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalise_db_url(cls, v: object) -> object:
        """Hosts such as Neon and Render give postgres:// or postgresql:// URLs; use the psycopg 3 driver."""
        if isinstance(v, str):
            v = v.strip()
            for prefix in ("postgres://", "postgresql://"):
                if v.startswith(prefix):
                    return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @field_validator("allowed_emails", "intercompany_patterns", mode="before")
    @classmethod
    def _split_csv(cls, v: object) -> object:
        """Accept comma-separated environment values as well as native lists."""
        if isinstance(v, str):
            return [p.strip() for p in v.split(",") if p.strip()]
        return v

    @field_validator("salesperson_aliases", mode="before")
    @classmethod
    def _parse_alias(cls, v: object) -> object:
        """Allow the alias mapping to be supplied as JSON in the environment."""
        if isinstance(v, str):
            return json.loads(v) if v.strip() else {}
        return v

    @property
    def allowed_email_set(self) -> set[str]:
        """Normalize addresses for case-insensitive sign-in and session checks."""
        return {e.strip().lower() for e in self.allowed_emails}

    def assert_safe_for_runtime(self) -> None:
        """Reject unsafe cookie or signing settings before accepting requests."""
        if self.app_env in {"development", "production"} and self.secret_key.lower() in _INSECURE_SECRETS:
            raise RuntimeError("SECRET_KEY must be set to a long random value (see .env.example).")
        if self.app_env == "production" and not self.cookie_secure:
            raise RuntimeError("COOKIE_SECURE must be true in production.")


@lru_cache
def get_settings() -> Settings:
    """Share one validated configuration until the settings cache is cleared."""
    return Settings()
