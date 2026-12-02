from __future__ import annotations

import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """服务配置。所有字段均可通过 ``PARSER_`` 前缀的环境变量覆盖。"""

    model_config = SettingsConfigDict(
        env_prefix="PARSER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "ai-knowledge-parser"
    host: str = "0.0.0.0"
    port: int = Field(default=8090, ge=1, le=65535)
    max_file_size_mb: int = Field(default=50, ge=1, le=2048)
    allowed_extensions: str = "pdf,docx,xlsx,xlsm,csv,tsv,md,markdown,txt"
    enable_docling: bool = False
    temp_dir: Optional[str] = None
    parse_timeout_seconds: float = Field(default=120.0, gt=0)
    log_level: str = "INFO"

    @field_validator("allowed_extensions")
    @classmethod
    def _normalize_extensions(cls, value: str) -> str:
        return value.lower()

    @field_validator("temp_dir", mode="before")
    @classmethod
    def _empty_temp_dir_as_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    @property
    def allowed_extension_set(self) -> set[str]:
        return {
            item.strip().lstrip(".")
            for item in self.allowed_extensions.split(",")
            if item.strip()
        }

    @property
    def temp_dir_path(self) -> Path:
        path = Path(self.temp_dir) if self.temp_dir else Path(tempfile.gettempdir())
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
