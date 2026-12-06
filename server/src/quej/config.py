"""Runtime configuration, read from environment variables (prefix QUEJ_) or a .env file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QUEJ_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://quej:quej-dev-only@localhost:5432/quej"
    data_dir: Path = Path("./data")

    # The origin users load the app from, e.g. https://quej.example.com. It drives the Origin
    # check on state-changing requests and whether cookies are marked Secure.
    public_origin: str = "http://localhost:8000"
    # Extra origins allowed to send state-changing requests (e.g. the Vite dev server).
    extra_origins: list[str] = Field(default_factory=list)

    session_ttl_days: int = 30
    session_idle_days: int = 14
    timezone: str = "Asia/Seoul"

    # Directory holding the built web app (web/dist). When unset, only the API is served.
    static_dir: Path | None = None

    anthropic_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("QUEJ_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY")
    )
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: str = "medium"
    kakao_rest_api_key: SecretStr | None = None

    max_upload_mb: int = 12
    max_images_per_capture: int = 10
    url_prefetch: bool = True

    # Only enable when running behind a reverse proxy you control that sets X-Forwarded-For.
    trust_proxy_headers: bool = False
    worker_enabled: bool = True
    # Optional fixed first-run setup code. When unset and no owner exists, one is generated
    # at startup and written to the server log.
    setup_code: SecretStr | None = None

    @field_validator("public_origin")
    @classmethod
    def _strip_origin(cls, v: str) -> str:
        parts = urlsplit(v)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("public_origin must look like https://host[:port]")
        return f"{parts.scheme}://{parts.netloc}"

    @field_validator("setup_code")
    @classmethod
    def _strong_setup_code(cls, v: SecretStr | None) -> SecretStr | None:
        if v is None or not v.get_secret_value():
            return None
        if sum(ch.isalnum() for ch in v.get_secret_value()) < 10:
            raise ValueError("QUEJ_SETUP_CODE needs at least 10 letters or digits, or leave it unset")
        return v

    @property
    def secure_cookies(self) -> bool:
        return self.public_origin.startswith("https://")

    @property
    def allowed_origins(self) -> set[str]:
        return {self.public_origin, *(o.rstrip("/") for o in self.extra_origins)}

    @property
    def assets_dir(self) -> Path:
        return self.data_dir / "assets"

    @property
    def llm_enabled(self) -> bool:
        return self.anthropic_api_key is not None and bool(self.anthropic_api_key.get_secret_value())

    @property
    def kakao_enabled(self) -> bool:
        return self.kakao_rest_api_key is not None and bool(self.kakao_rest_api_key.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    return Settings()
