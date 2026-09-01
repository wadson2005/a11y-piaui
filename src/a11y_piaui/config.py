"""Configuracao centralizada do pipeline.

Todos os parametros operacionais vivem aqui e sao carregados de variaveis de
ambiente / arquivo ``.env`` (ver ``.env.example``). Nenhum parametro deve ser
hardcoded no restante do codigo.
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class SearchProviderName(str, Enum):
    DUCKDUCKGO = "duckduckgo"
    GOOGLE_CSE = "google_cse"
    NONE = "none"


class RawStorage(str, Enum):
    DB = "db"
    FILE = "file"


class Settings(BaseSettings):
    """Configuracao imutavel derivada do ambiente."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    # --- Banco ------------------------------------------------------------
    database_url: str = "sqlite:///a11y_piaui.db"
    db_echo: bool = False

    # --- Logging --------------------------------------------------------
    log_level: str = "INFO"
    log_dir: Path = PROJECT_ROOT / "logs"
    log_json: bool = False

    # --- IBGE ----------------------------------------------------------
    ibge_municipios_url: str = (
        "https://servicodados.ibge.gov.br/api/v1/localidades/estados/22/municipios"
    )

    # --- Descoberta de URLs -----------------------------------------------
    discovery_search_provider: SearchProviderName = SearchProviderName.DUCKDUCKGO
    discovery_confidence_threshold: float = 0.6
    discovery_http_timeout_s: float = 15.0
    discovery_request_delay_ms: int = 1500
    google_cse_key: str | None = None
    google_cse_cx: str | None = None

    # --- Crawler --------------------------------------------------------
    browser: str = "chromium"
    headless: bool = True
    crawler_concurrency: int = 4
    page_load_timeout_ms: int = 30_000
    evaluation_timeout_ms: int = 90_000
    settle_ms: int = 1_500
    nav_retries: int = 2
    retry_backoff_ms: int = 2_000
    viewport_width: int = 1366
    viewport_height: int = 768
    user_agent: str = (
        "Mozilla/5.0 (compatible; a11y-piaui-tcc/0.1; "
        "+pesquisa academica de acessibilidade WCAG)"
    )
    browser_restart_every: int = 50

    # --- axe-core -----------------------------------------------------
    axe_core_version: str = "4.10.2"
    axe_js_path: Path = PROJECT_ROOT / "vendor" / "axe-core" / "axe.min.js"
    axe_cdn_url: str = "https://cdn.jsdelivr.net/npm/axe-core@4.10.2/axe.min.js"

    # --- Resultados brutos --------------------------------------------
    raw_storage: RawStorage = RawStorage.DB
    raw_dir: Path = PROJECT_ROOT / "results" / "raw"
    store_passes: bool = True
    normalize_pass_nodes: bool = False
    node_html_max_chars: int = 2_000

    @field_validator("log_dir", "raw_dir", "axe_js_path", mode="before")
    @classmethod
    def _expand_path(cls, value: str | Path) -> Path:
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = (PROJECT_ROOT / path).resolve()
        return path

    @field_validator("crawler_concurrency")
    @classmethod
    def _sane_concurrency(cls, value: int) -> int:
        if not 1 <= value <= 16:
            raise ValueError("crawler_concurrency deve estar entre 1 e 16 (carga responsavel)")
        return value

    @field_validator("discovery_confidence_threshold")
    @classmethod
    def _sane_threshold(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("discovery_confidence_threshold deve estar entre 0 e 1")
        return value


@lru_cache
def get_settings() -> Settings:
    """Retorna a configuracao (cacheada) do processo atual."""
    return Settings()
