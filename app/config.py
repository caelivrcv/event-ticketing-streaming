import os
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = Path(os.environ.get("APP_ENV_FILE", PROJECT_ROOT / ".env")).expanduser()
if not ENV_FILE.is_absolute():
    ENV_FILE = PROJECT_ROOT / ENV_FILE


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")
    database_url: str = "postgresql+psycopg://stagepass:stagepass@localhost:5432/stagepass"
    app_env: str = "development"
    cookie_secure: bool = False
    reservation_seconds: int = Field(default=600, gt=0)
    session_seconds: int = Field(default=28800, gt=0)
    media_root: Path = PROJECT_ROOT / "fixtures/media"
    runtime_dir: Path = PROJECT_ROOT / "var"
    worker_log_file: Path | None = None  # stderr by default; no mandatory writable log file
    worker_interval_seconds: float = Field(default=15, ge=0.1)
    db_pool_size: int = Field(default=5, ge=1, le=30)
    db_max_overflow: int = Field(default=5, ge=0, le=30)
    db_connect_timeout_seconds: int = Field(default=5, ge=1)
    db_lock_timeout_ms: int = Field(default=10000, ge=1)
    db_statement_timeout_ms: int = Field(default=30000, ge=1)

    @model_validator(mode="after")
    def portable_paths(self):
        for name in ("media_root", "runtime_dir", "worker_log_file"):
            value = getattr(self, name)
            if value is not None:
                value = value.expanduser()
                setattr(self, name, (value if value.is_absolute() else PROJECT_ROOT / value).resolve())
        return self


settings = Settings()
