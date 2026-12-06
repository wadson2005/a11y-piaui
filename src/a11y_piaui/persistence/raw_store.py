"""Armazenamento do payload bruto do axe-core.

Dois modos (config ``raw_storage``):

* ``db``   -> JSON gzip gravado em ``raw_axe_results.payload_gzip``
* ``file`` -> JSON gzip em ``RAW_DIR/run_<id>/<ibge>.json.gz`` (ponteiro no banco)

Em ambos os casos o conteúdo e integral e a análise pode ser reconstruida.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from a11y_piaui.config import RawStorage, Settings, get_settings


@dataclass(slots=True)
class StoredRaw:
    payload_gzip: bytes | None
    file_path: str | None
    payload_bytes: int
    sha256: str


def _json_default(obj: object) -> str:
    """Sanitiza valores não serializáveis no payload bruto do axe-core.

    Algumas regras do axe-core anexam um objeto ``Error`` do JavaScript a nos
    de resultados 'incomplete' quando a checagem lança uma exceção interna. O
    Playwright repassa esse objeto como um valor Python que ``json.dumps`` não
    sabe serializar. Converte para string em vez de perder a avaliação inteira.
    """
    return repr(obj)


def _serialize(payload: dict) -> tuple[bytes, bytes, int, str]:
    data = json.dumps(
        payload, ensure_ascii=False, separators=(",", ":"), default=_json_default
    ).encode("utf-8")
    compressed = gzip.compress(data, compresslevel=6)
    digest = hashlib.sha256(data).hexdigest()
    return data, compressed, len(data), digest


class RawResultStore:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def store(self, payload: dict, *, run_id: int, ibge_code: int) -> StoredRaw:
        _raw, compressed, size, digest = _serialize(payload)

        if self._settings.raw_storage == RawStorage.FILE:
            target_dir: Path = self._settings.raw_dir / f"run_{run_id}"
            target_dir.mkdir(parents=True, exist_ok=True)
            file_path = target_dir / f"{ibge_code}.json.gz"
            file_path.write_bytes(compressed)
            return StoredRaw(None, str(file_path), size, digest)

        return StoredRaw(compressed, None, size, digest)

    @staticmethod
    def load(payload_gzip: bytes | None, file_path: str | None) -> dict:
        if payload_gzip is not None:
            return json.loads(gzip.decompress(payload_gzip).decode("utf-8"))
        if file_path:
            return json.loads(gzip.decompress(Path(file_path).read_bytes()).decode("utf-8"))
        raise ValueError("registro bruto sem payload_gzip nem file_path")
