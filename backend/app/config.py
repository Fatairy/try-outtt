from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    data_dir: Path = PROJECT_ROOT / "cache"
    max_upload_bytes: int = 25 * 1024 * 1024

    model_config = SettingsConfigDict(
        env_prefix="BOQ_",
        env_file=PROJECT_ROOT / ".env",
        extra="ignore",
    )

    @property
    def database_path(self) -> Path:
        return self.data_dir / "mechatum.sqlite3"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"


@lru_cache
def get_settings() -> Settings:
    return Settings()
