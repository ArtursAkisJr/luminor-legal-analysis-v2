"""Configuration loading for the legal analysis pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _bool_value(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int_value(value: str, name: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str
    analyze_model: str
    verify_model: str
    relevance_model: str
    embedding_provider: str
    embedding_model: str
    embedding_api_key: str
    embedding_dimensions: int
    concurrency: int
    max_retries: int
    prompt_cache: bool
    data_dir: Path
    index_dir: Path
    store_dir: Path
    supabase_url: str
    supabase_key: str

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def markdown_dir(self) -> Path:
        return self.data_dir / "markdown"

    @property
    def cells_dir(self) -> Path:
        return self.data_dir / "cells"

    @property
    def matrix_dir(self) -> Path:
        return self.data_dir / "matrix"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"


def load_settings(env_file: str | Path | None = None) -> Settings:
    """Load settings from defaults, an env file, and process environment."""

    file_values = _parse_env_file(PROJECT_ROOT / ".env.example")
    if env_file is None:
        env_file = PROJECT_ROOT / ".env"
    file_values.update(_parse_env_file(Path(env_file)))

    def get(name: str, default: str = "") -> str:
        return os.environ.get(name, file_values.get(name, default))

    def path_value(name: str, default: str) -> Path:
        raw_path = Path(get(name, default))
        if raw_path.is_absolute():
            return raw_path
        return PROJECT_ROOT / raw_path

    concurrency = _int_value(get("CONCURRENCY", "1"), "CONCURRENCY")
    max_retries = _int_value(get("MAX_RETRIES", "3"), "MAX_RETRIES")
    embedding_dimensions = _int_value(
        get("EMBEDDING_DIMENSIONS", "1536"),
        "EMBEDDING_DIMENSIONS",
    )

    if concurrency < 1:
        raise ValueError("CONCURRENCY must be at least 1")
    if max_retries < 1:
        raise ValueError("MAX_RETRIES must be at least 1")

    return Settings(
        anthropic_api_key=get("ANTHROPIC_API_KEY"),
        analyze_model=get("ANALYZE_MODEL"),
        verify_model=get("VERIFY_MODEL"),
        relevance_model=get("RELEVANCE_MODEL"),
        embedding_provider=get("EMBEDDING_PROVIDER"),
        embedding_model=get("EMBEDDING_MODEL"),
        embedding_api_key=get("EMBEDDING_API_KEY"),
        embedding_dimensions=embedding_dimensions,
        concurrency=concurrency,
        max_retries=max_retries,
        prompt_cache=_bool_value(get("PROMPT_CACHE", "true")),
        data_dir=path_value("DATA_DIR", "data"),
        index_dir=path_value("INDEX_DIR", "index"),
        store_dir=path_value("STORE_DIR", "store"),
        supabase_url=get("SUPABASE_URL"),
        supabase_key=get("SUPABASE_KEY"),
    )


settings = load_settings()

