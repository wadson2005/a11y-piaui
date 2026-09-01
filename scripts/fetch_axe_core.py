"""Baixa e fixa (vendoriza) uma versao especifica do axe-core.

Uso:
    python scripts/fetch_axe_core.py 4.10.2

Grava ``vendor/axe-core/axe.min.js`` e ``vendor/axe-core/VERSION``. Depois
ajuste ``AXE_CORE_VERSION`` e ``AXE_CDN_URL`` no ``.env`` se necessario.
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx

VENDOR_DIR = Path(__file__).resolve().parents[1] / "vendor" / "axe-core"
CDN = "https://cdn.jsdelivr.net/npm/axe-core@{version}/axe.min.js"


def main(version: str) -> int:
    url = CDN.format(version=version)
    print(f"baixando {url}")
    resp = httpx.get(url, timeout=60.0, follow_redirects=True)
    resp.raise_for_status()
    if f'axe.version="{version}"' not in resp.text:
        print("aviso: string de versao esperada nao encontrada no arquivo baixado", file=sys.stderr)

    VENDOR_DIR.mkdir(parents=True, exist_ok=True)
    (VENDOR_DIR / "axe.min.js").write_text(resp.text, encoding="utf-8")
    (VENDOR_DIR / "VERSION").write_text(version + "\n", encoding="utf-8")
    print(f"gravado {VENDOR_DIR / 'axe.min.js'} ({len(resp.text)} bytes)")
    print(f"ajuste no .env:  AXE_CORE_VERSION={version}")
    print(f"                 AXE_CDN_URL={url}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1]))
