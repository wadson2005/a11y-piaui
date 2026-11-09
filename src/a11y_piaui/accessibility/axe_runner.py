"""Injecao e execucao do axe-core no contexto do navegador.

Usa o arquivo vendorizado em ``vendor/axe-core/``. A versao e o SHA-256 do
arquivo sao conferidos antes do uso: uma versao diferente mudaria o conjunto de
regras e, portanto, os resultados. Para trocar de versao, use
``scripts/fetch_axe_core.py``.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from a11y_piaui.config import Settings, get_settings
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)

_AXE_RUN_JS = """
async ([context, options]) => {
  return await axe.run(context || document, options || {});
}
"""


class AxeSourceError(RuntimeError):
    """O arquivo do axe-core falta, e de outra versao ou foi alterado."""


def _expected_sha256(path: Path) -> str | None:
    """Hash registrado em ``SHA256`` ao lado do arquivo (formato do sha256sum)."""
    registro = path.parent / "SHA256"
    if not registro.is_file():
        return None
    for linha in registro.read_text(encoding="utf-8").splitlines():
        partes = linha.split()
        if len(partes) == 2 and partes[1].lstrip("*") == path.name:
            return partes[0].lower()
    return None


class AxeSource:
    """Carrega e confere o codigo-fonte do axe-core vendorizado."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._source: str | None = None

    def load(self) -> str:
        if self._source is not None:
            return self._source

        path: Path = self._settings.axe_js_path
        if not path.is_file():
            raise AxeSourceError(
                f"axe-core nao encontrado em {path}. Rode "
                f"'python scripts/fetch_axe_core.py {self._settings.axe_core_version}'."
            )
        raw = path.read_bytes()
        source = raw.decode("utf-8")

        expected_version = self._settings.axe_core_version
        if f'axe.version="{expected_version}"' not in source:
            raise AxeSourceError(f"{path} nao e o axe-core {expected_version} (AXE_CORE_VERSION).")
        expected_hash = _expected_sha256(path)
        actual_hash = hashlib.sha256(raw).hexdigest()
        if expected_hash is None:
            raise AxeSourceError(f"falta o registro do SHA-256 em {path.parent / 'SHA256'}.")
        if actual_hash != expected_hash:
            raise AxeSourceError(
                f"SHA-256 de {path} ({actual_hash}) difere do registrado ({expected_hash})."
            )
        logger.debug("axe-core %s carregado de %s (sha256 %s)", expected_version, path, actual_hash)
        self._source = source
        return source


class AxeRunner:
    """Executa o axe-core em uma pagina Playwright ja carregada."""

    def __init__(self, source: AxeSource | None = None, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._source = source or AxeSource(self._settings)

    def _run_options(self) -> dict:
        # resultTypes: 'violations' e 'incomplete' sempre trazem todos os nos;
        # 'passes'/'inapplicable' so quando store_passes=True (payload menor).
        result_types = ["violations", "incomplete"]
        if self._settings.store_passes:
            result_types += ["passes", "inapplicable"]
        return {
            # Escopo metodologico: apenas regras com as tags WCAG configuradas
            # (padrao: A/AA do WCAG 2.0 e 2.1). Sem isso o axe executa tambem
            # regras "best-practice", que nao correspondem a criterios WCAG.
            "runOnly": {"type": "tag", "values": list(self._settings.axe_run_tags)},
            "resultTypes": result_types,
            "reporter": "v2",
        }

    async def run(self, page) -> dict:  # noqa: ANN001 - Playwright Page
        """Injeta o axe-core e retorna o payload integral de ``axe.run()``.

        Levanta ``RuntimeError`` se o axe nao puder ser injetado/executado.
        """
        try:
            await page.add_script_tag(content=self._source.load())
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"falha ao injetar axe-core: {exc}") from exc

        version = await page.evaluate("() => (window.axe && window.axe.version) || null")
        if not version:
            raise RuntimeError("axe-core nao ficou disponivel na pagina apos injecao")
        if version != self._settings.axe_core_version:
            # A pagina pode ter um axe proprio carregado antes do nosso.
            raise RuntimeError(
                f"axe-core {version} ativo na pagina; esperado {self._settings.axe_core_version}"
            )

        payload = await page.evaluate(_AXE_RUN_JS, [None, self._run_options()])
        if not isinstance(payload, dict):
            raise RuntimeError(f"axe.run retornou tipo inesperado: {type(payload)!r}")
        payload.setdefault("testEngine", {}).setdefault("version", version)
        return payload
