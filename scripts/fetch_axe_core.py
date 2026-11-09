"""Baixa e fixa (vendoriza) uma versao especifica do axe-core.

Uso:
    python scripts/fetch_axe_core.py 4.10.2

Grava ``vendor/axe-core/axe.min.js``, ``VERSION`` e ``SHA256``. Depois ajuste
``AXE_CORE_VERSION`` no ``.env``: a ferramenta recusa um arquivo cuja versao ou
SHA-256 nao confira. Trocar a versao muda as regras e, portanto, os resultados.
"""

from __future__ import annotations

import hashlib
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
        print(f"erro: o arquivo baixado nao declara axe.version={version}", file=sys.stderr)
        return 1

    VENDOR_DIR.mkdir(parents=True, exist_ok=True)
    conteudo = resp.content
    (VENDOR_DIR / "axe.min.js").write_bytes(conteudo)
    (VENDOR_DIR / "VERSION").write_text(version + "\n", encoding="utf-8")
    digest = hashlib.sha256(conteudo).hexdigest()
    (VENDOR_DIR / "SHA256").write_text(f"{digest}  axe.min.js\n", encoding="utf-8")
    print(f"gravado {VENDOR_DIR / 'axe.min.js'} ({len(conteudo)} bytes, sha256 {digest})")
    print(f"ajuste no .env:  AXE_CORE_VERSION={version}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1]))
