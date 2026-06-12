"""Central configuration management.

Loads settings from config/default.yaml and .env, with environment variable overrides.
Uses pydantic-settings for type-safe configuration.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


# ── Paths ────────────────────────────────────────────────────────────────────

def _project_root() -> Path:
    """Find project root (parent of src/)."""
    return Path(__file__).resolve().parent.parent


PROJECT_ROOT = _project_root()
CONFIG_DIR = PROJECT_ROOT / "config"
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"


# ── Sub-models ───────────────────────────────────────────────────────────────

class DataSourceConfig(BaseModel):
    enabled: bool = True
    priority: int = 0          # Lower = higher priority in fallback chain
    rate_limit_rps: float = 1.0
    timeout: int = 30


class CacheTTLConfig(BaseModel):
    real_time: int = 60
    daily: int = 3600
    minute: int = 300
    fundamentals: int = 86400
    news: int = 3600
    reference: int = 604800


class CacheConfig(BaseModel):
    enabled: bool = True
    directory: str = "data/cache"
    ttl_seconds: CacheTTLConfig = Field(default_factory=CacheTTLConfig)


class DatabaseConfig(BaseModel):
    url: str = "sqlite+aiosqlite:///data/best_stocker.db"


class ScoringWeights(BaseModel):
    fundamentals: float = 0.30
    technical: float = 0.20
    capital_flow: float = 0.20
    theme: float = 0.15
    catalyst_risk: float = 0.15


class ScreeningConfig(BaseModel):
    scoring_weights: ScoringWeights = Field(default_factory=ScoringWeights)
    default_top_n: int = 50
    min_daily_turnover_yuan: float = 50_000_000
    exclude_st: bool = True
    exclude_new_listed_days: int = 365
    exclude_consecutive_loss_years: int = 2
    exclude_suspended: bool = True


class NewsConfig(BaseModel):
    scan_days_default: int = 1
    scan_days_max: int = 30
    alert_importance_min: int = 4
    max_news_per_stock: int = 50


class TechnicalConfig(BaseModel):
    ma_periods: list[int] = Field(default_factory=lambda: [5, 10, 20, 60, 120, 250])
    macd_params: dict[str, int] = Field(default_factory=lambda: {"fast": 12, "slow": 26, "signal": 9})
    rsi_period: int = 14
    kdj_params: dict[str, int] = Field(default_factory=lambda: {"n": 9, "m1": 3, "m2": 3})
    bollinger_params: dict[str, int | float] = Field(
        default_factory=lambda: {"period": 20, "std_mult": 2.0}
    )
    volume_ma_periods: list[int] = Field(default_factory=lambda: [5, 10, 20])


class OutputConfig(BaseModel):
    terminal_width: int = 120
    color_scheme: str = "default"
    show_progress_bars: bool = True
    decimal_places: int = 2


class AppSettings(BaseModel):
    name: str = "best-stocker"
    locale: str = "zh_CN"
    output_dir: str = "output"


# ── Root config ──────────────────────────────────────────────────────────────

class AppConfig(BaseModel):
    """Root application configuration."""
    app: AppSettings = Field(default_factory=AppSettings)
    sources: dict[str, DataSourceConfig] = Field(default_factory=dict)
    cache: CacheConfig = Field(default_factory=CacheConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    screening: ScreeningConfig = Field(default_factory=ScreeningConfig)
    news: NewsConfig = Field(default_factory=NewsConfig)
    technical: TechnicalConfig = Field(default_factory=TechnicalConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)

    @classmethod
    def from_yaml(cls, path: Path) -> "AppConfig":
        """Load configuration from a YAML file."""
        with open(path, "r", encoding="utf-8") as f:
            raw: dict[str, Any] = yaml.safe_load(f)

        # Map top-level keys to sub-models
        return cls(
            app=AppSettings(**raw.get("app", {})),
            sources={
                k: DataSourceConfig(**v) for k, v in raw.get("sources", {}).items()
            },
            cache=CacheConfig(
                enabled=raw.get("cache", {}).get("enabled", True),
                directory=raw.get("cache", {}).get("directory", "data/cache"),
                ttl_seconds=CacheTTLConfig(**raw.get("cache", {}).get("ttl_seconds", {})),
            ),
            database=DatabaseConfig(**raw.get("database", {})),
            screening=ScreeningConfig(
                scoring_weights=ScoringWeights(
                    **raw.get("screening", {}).get("scoring_weights", {})
                ),
                **{k: v for k, v in raw.get("screening", {}).items() if k != "scoring_weights"},
            ),
            news=NewsConfig(**raw.get("news", {})),
            technical=TechnicalConfig(**raw.get("technical", {})),
            output=OutputConfig(**raw.get("output", {})),
        )


class Secrets(BaseSettings):
    """Secrets loaded from .env file and environment variables."""

    tushare_token: str = ""
    llm_endpoint: str = ""
    llm_model: str = ""

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
    }


# ── Singleton access ─────────────────────────────────────────────────────────

_config: AppConfig | None = None
_secrets: Secrets | None = None


def get_config() -> AppConfig:
    """Return the singleton AppConfig, loading if necessary."""
    global _config
    if _config is None:
        config_path = CONFIG_DIR / "default.yaml"
        if config_path.exists():
            _config = AppConfig.from_yaml(config_path)
        else:
            _config = AppConfig()
    return _config


def get_secrets() -> Secrets:
    """Return the singleton Secrets, loading if necessary."""
    global _secrets
    if _secrets is None:
        _secrets = Secrets()  # type: ignore[call-arg]
    return _secrets


def reload_config() -> None:
    """Force reload of configuration from disk."""
    global _config, _secrets
    _config = None
    _secrets = None
