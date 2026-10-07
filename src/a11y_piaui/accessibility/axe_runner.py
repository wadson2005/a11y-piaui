"""Injecao e execucao do axe-core no contexto do navegador.

Usa o axe-core REAL (arquivo vendorizado e versionado), nao uma reimplementacao.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from a11y_piaui.config import Settings, get_settings
from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)

# resultTypes controla quais grupos recebem detalhe de nós. 'violations' e
# 'incomplete' sempre; 'passes'/'inapplicable' so quando store_passes=True
# (reduz o tamanho do payload em paginas grandes quando nao interessam).
_AXE_RUN_JS = """
async ([context, options]) => {
  return await axe.run(context || document, options || {});
}
"""


class AxeSource:
    """Carrega e cacheia o codigo-fonte do axe-core."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._source: str | None = None

    def load(self) -> str:
        if self._source is not None:
            return self._source

        path: Path = self._settings.axe_js_path
        if path.is_file():
            self._source = path.read_text(encoding="utf-8")
            logger.debug("axe-core carregado de %s (%d bytes)", path, len(self._source))
            return self._source

        logger.warning(
            "axe-core nao encontrado em %s; baixando de %s", path, self._settings.axe_cdn_url
        )
        resp = httpx.get(self._settings.axe_cdn_url, timeout=30.0, follow_redirects=True)
        resp.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(resp.text, encoding="utf-8")
        self._source = resp.text
        return self._source


class AxeRunner:
    """Executa o axe-core em uma pagina Playwright ja carregada."""

    def __init__(self, source: AxeSource | None = None, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._source = source or AxeSource(self._settings)

    def _run_options(self) -> dict:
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

        payload = await page.evaluate(_AXE_RUN_JS, [None, self._run_options()])
        if not isinstance(payload, dict):
            raise RuntimeError(f"axe.run retornou tipo inesperado: {type(payload)!r}")
        payload.setdefault("testEngine", {}).setdefault("version", version)
        return payload
