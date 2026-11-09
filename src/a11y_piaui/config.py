"""Configuracao centralizada do pipeline.

Todos os parametros operacionais vivem aqui e sao carregados de variaveis de
ambiente / arquivo ``.env`` (ver ``.env.example``). Nenhum parametro deve ser
hardcoded no restante do codigo.
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator, model_validator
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
    # Caminho relativo de SQLite e resolvido a partir da raiz do projeto, nao do
    # diretorio atual (ver _anchor_sqlite_path).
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
    # Intervalo minimo (s) entre o fim de um acesso e o inicio do proximo a portais
    # hospedados no mesmo servidor (mesmo IP). 0 desliga. Ver ADR-019.
    host_min_interval_s: float = 180.0
    page_load_timeout_ms: int = 30_000
    # Espera adicional pelo evento 'load' apos 'domcontentloaded' (nao falha se estourar).
    load_state_timeout_ms: int = 10_000
    # Deve cobrir todas as tentativas: (nav_retries+1) * (page_load + load_state + settle)
    # + backoff + execucao do axe. Validado em _check_timeout_budget.
    evaluation_timeout_ms: int = 180_000
    settle_ms: int = 1_500
    nav_retries: int = 2
    retry_backoff_ms: int = 2_000
    viewport_width: int = 1366
    viewport_height: int = 768
    user_agent: str = (
        "Mozilla/5.0 (compatible; a11y-piaui-tcc/0.1; "
        "+pesquisa academica de acessibilidade WCAG)"
    )
    # 0 = nunca reinicia. O reinicio espera as paginas abertas terminarem (ver browser.py).
    browser_restart_every: int = 50
    # Certificado SSL invalido: registra o problema (ssl_invalid=True) e reavalia a
    # pagina ignorando o erro de certificado, para nao perder os dados de acessibilidade.
    ssl_fallback: bool = True

    # --- axe-core -----------------------------------------------------
    axe_core_version: str = "4.10.2"
    axe_js_path: Path = PROJECT_ROOT / "vendor" / "axe-core" / "axe.min.js"
    # Escopo das regras executadas (axe.run -> runOnly por tag). Restringe a avaliacao
    # aos criterios de niveis A e AA do WCAG 2.0/2.1, excluindo regras "best-practice"
    # (que nao sao criterios WCAG) e regras exclusivas do WCAG 2.2.
    # No .env, informe como JSON: AXE_RUN_TAGS=["wcag2a","wcag2aa","wcag21a","wcag21aa"]
    axe_run_tags: tuple[str, ...] = ("wcag2a", "wcag2aa", "wcag21a", "wcag21aa")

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

    @field_validator("database_url")
    @classmethod
    def _anchor_sqlite_path(cls, value: str) -> str:
        prefix = "sqlite:///"
        if not value.startswith(prefix):
            return value
        path_part, sep, query = value[len(prefix):].partition("?")
        if not path_part or path_part.startswith(("file:", ":memory:")):
            return value
        path = Path(path_part).expanduser()
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return f"{prefix}{path.as_posix()}{sep}{query}"

    @field_validator("crawler_concurrency")
    @classmethod
    def _sane_concurrency(cls, value: int) -> int:
        if not 1 <= value <= 16:
            raise ValueError("crawler_concurrency deve estar entre 1 e 16 (carga responsavel)")
        return value

    @field_validator("host_min_interval_s")
    @classmethod
    def _non_negative_interval(cls, value: float) -> float:
        if value < 0:
            raise ValueError("host_min_interval_s nao pode ser negativo")
        return value

    @field_validator("axe_run_tags")
    @classmethod
    def _non_empty_tags(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        tags = tuple(t.strip() for t in value if t and t.strip())
        if not tags:
            raise ValueError("axe_run_tags nao pode ser vazio (define o escopo WCAG da avaliacao)")
        return tags

    @model_validator(mode="after")
    def _check_timeout_budget(self) -> Settings:
        attempts = self.nav_retries + 1
        per_attempt = self.page_load_timeout_ms + self.load_state_timeout_ms + self.settle_ms
        backoff = sum(self.retry_backoff_ms * i for i in range(1, attempts))
        needed = attempts * per_attempt + backoff
        if self.ssl_fallback:
            # 1a tentativa falha rapido no handshake; reserva uma navegacao extra
            needed += per_attempt
        if self.evaluation_timeout_ms < needed:
            raise ValueError(
                f"evaluation_timeout_ms={self.evaluation_timeout_ms} e menor que o necessario "
                f"para {attempts} tentativas de navegacao ({needed} ms, sem contar o axe). "
                "Aumente EVALUATION_TIMEOUT_MS ou reduza NAV_RETRIES/PAGE_LOAD_TIMEOUT_MS."
            )
        return self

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
