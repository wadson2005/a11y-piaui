"""Versoes de ferramentas registradas em cada execução (rastreabilidade)."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from a11y_piaui.evaluation import service


def test_playwright_version_comes_from_package_metadata() -> None:
    versions = service._tool_versions()
    assert versions["playwright"] == version("playwright")
    assert versions["playwright"] not in {"unknown", "unavailable"}


def test_playwright_version_unavailable_when_package_missing(monkeypatch) -> None:  # noqa: ANN001
    def missing(name: str) -> str:
        raise PackageNotFoundError(name)

    monkeypatch.setattr(service, "version", missing)
    assert service._tool_versions()["playwright"] == "unavailable"


def test_browser_version_registered_when_known() -> None:
    assert service._tool_versions("151.0.7922.34")["browser"] == "151.0.7922.34"
    assert "browser" not in service._tool_versions()
