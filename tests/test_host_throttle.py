"""Espacamento entre acessos ao mesmo servidor (ADR-019). Sem rede."""

from __future__ import annotations

import asyncio
import time

import pytest

from a11y_piaui.crawler.host_throttle import HostThrottle

pytestmark = pytest.mark.asyncio

SERVERS = {
    "https://a.pi.gov.br": "10.0.0.1",
    "https://b.pi.gov.br": "10.0.0.1",
    "https://c.pi.gov.br": "10.0.0.2",
}


def _throttle(interval: float, monkeypatch) -> HostThrottle:  # noqa: ANN001
    throttle = HostThrottle(interval)

    async def fake_key(url: str) -> str:
        return SERVERS[url]

    monkeypatch.setattr(throttle, "server_key", fake_key)
    return throttle


async def _visit(throttle: HostThrottle, url: str, log: list, hold: float = 0.05) -> None:
    async with throttle.slot(url):
        log.append((url, "start", time.monotonic()))
        await asyncio.sleep(hold)
        log.append((url, "end", time.monotonic()))


def _time(log: list, url: str, event: str) -> float:
    return next(t for u, e, t in log if u == url and e == event)


async def test_mesmo_servidor_espera_o_intervalo_apos_o_fim_do_anterior(monkeypatch) -> None:
    throttle = _throttle(0.3, monkeypatch)
    log: list = []
    await asyncio.gather(
        _visit(throttle, "https://a.pi.gov.br", log),
        _visit(throttle, "https://b.pi.gov.br", log),
    )
    first, second = sorted(SERVERS)[:2]
    gap = _time(log, second, "start") - _time(log, first, "end")
    assert gap >= 0.29


async def test_servidores_diferentes_nao_esperam(monkeypatch) -> None:
    throttle = _throttle(5.0, monkeypatch)
    log: list = []
    t0 = time.monotonic()
    await asyncio.gather(
        _visit(throttle, "https://a.pi.gov.br", log),
        _visit(throttle, "https://c.pi.gov.br", log),
    )
    assert time.monotonic() - t0 < 1.0


async def test_intervalo_conta_a_partir_do_fim_mesmo_com_erro(monkeypatch) -> None:
    throttle = _throttle(0.3, monkeypatch)

    async def failing() -> None:
        async with throttle.slot("https://a.pi.gov.br"):
            raise RuntimeError("falha de navegacao")

    with pytest.raises(RuntimeError):
        await failing()
    t0 = time.monotonic()
    async with throttle.slot("https://b.pi.gov.br"):
        pass
    assert time.monotonic() - t0 >= 0.29


async def test_desligado_ou_sem_url_nao_resolve_nem_espera(monkeypatch) -> None:
    throttle = HostThrottle(0)

    async def must_not_resolve(url: str) -> str:
        raise AssertionError("nao deveria resolver DNS com o throttle desligado")

    monkeypatch.setattr(throttle, "server_key", must_not_resolve)
    async with throttle.slot("https://a.pi.gov.br"):
        pass
    async with HostThrottle(10).slot(None):
        pass


async def test_falha_de_dns_agrupa_pelo_hostname() -> None:
    key = await HostThrottle(1).server_key("https://nao-existe.invalid/")
    assert key == "nao-existe.invalid"
