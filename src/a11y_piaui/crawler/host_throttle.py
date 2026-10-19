"""Espacamento minimo entre acessos ao mesmo servidor (carga responsavel).

Varios portais municipais compartilham o mesmo servidor (mesmo IP). A homepage
aberta no Chromium dispara dezenas de requisicoes; acessos seguidos a portais
do mesmo servidor acionaram bloqueio temporario do IP de origem (ver ADR-019).

``HostThrottle`` agrupa os alvos pelo IP resolvido e garante que, para cada
grupo, apenas uma avaliacao ocorre por vez e que entre o fim de uma e o inicio
da proxima passam ao menos ``min_interval_s`` segundos.
"""

from __future__ import annotations

import asyncio
import socket
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from a11y_piaui.logging_conf import get_logger

logger = get_logger(__name__)


class HostThrottle:
    """Serializa e espaca avaliacoes que compartilham o mesmo servidor."""

    def __init__(self, min_interval_s: float) -> None:
        self._min_interval_s = max(0.0, min_interval_s)
        self._locks: dict[str, asyncio.Lock] = {}
        self._last_release: dict[str, float] = {}

    @property
    def enabled(self) -> bool:
        return self._min_interval_s > 0

    async def server_key(self, url: str) -> str:
        """IP do servidor da URL; o hostname quando a resolucao falha."""
        host = urlparse(url).hostname or url
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(
                host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM
            )
        except OSError as exc:
            logger.debug("resolucao de %s falhou (%s); agrupando pelo hostname", host, exc)
            return host
        return infos[0][4][0] if infos else host

    @asynccontextmanager
    async def slot(self, url: str | None) -> AsyncIterator[None]:
        if not self.enabled or not url:
            yield
            return

        key = await self.server_key(url)
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            last = self._last_release.get(key)
            if last is not None:
                wait = self._min_interval_s - (time.monotonic() - last)
                if wait > 0:
                    logger.info("aguardando %.0fs antes do proximo acesso a %s", wait, key)
                    await asyncio.sleep(wait)
            try:
                yield
            finally:
                self._last_release[key] = time.monotonic()
