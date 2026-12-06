"""Configuração de logging do pipeline.

Console legível (Rich) + arquivo rotativo em ``LOG_DIR``. Opcionalmente JSON
lines para ingestão posterior.
"""

from __future__ import annotations

import json
import logging
import logging.handlers
from datetime import UTC, datetime
from pathlib import Path

from rich.logging import RichHandler

from a11y_piaui.config import Settings, get_settings

_CONFIGURED = False


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        for key, value in getattr(record, "extra_fields", {}).items():
            payload[key] = value
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(settings: Settings | None = None, *, force: bool = False) -> None:
    """Configura o root logger uma única vez por processo."""
    global _CONFIGURED
    if _CONFIGURED and not force:
        return

    settings = settings or get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    root = logging.getLogger()
    root.setLevel(level)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    console_handler: logging.Handler = RichHandler(
        rich_tracebacks=True, show_path=False, log_time_format="%H:%M:%S"
    )
    console_handler.setLevel(level)
    if settings.log_json:
        console_handler.setFormatter(_JsonFormatter())
    else:
        console_handler.setFormatter(logging.Formatter("%(message)s"))
    root.addHandler(console_handler)

    log_dir: Path = settings.log_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "a11y_piaui.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(
        _JsonFormatter()
        if settings.log_json
        else logging.Formatter("[%(levelname)s] %(asctime)s %(name)s: %(message)s")
    )
    root.addHandler(file_handler)

    # Bibliotecas verbosas
    for noisy in ("httpx", "httpcore", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    configure_logging()
    return logging.getLogger(name)
