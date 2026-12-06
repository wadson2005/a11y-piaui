"""Engine, session factory e helpers de transação.

Uso sincrono do SQLAlchemy 2.0: o gargalo de concorrência do pipeline esta no
navegador (I/O de rede), não no banco. As escritas são curtas e feitas de forma
incremental (uma transação por município avaliado), o que da persistência
incremental e permite retomar execuções interrompidas.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from enum import Enum
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, String, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from a11y_piaui.config import Settings, get_settings


class Base(DeclarativeBase):
    """Base declarativa de todos os modelos."""


class EnumStr(TypeDecorator):
    """Armazena um Enum como VARCHAR(value) e o reidrata como o membro do Enum.

    Evita depender do comportamento de coerção implicito e mantem o schema
    portável (sem tipos ENUM nativos do banco).
    """

    impl = String
    cache_ok = True

    def __init__(self, enum_cls: type[Enum], *, length: int = 32, **kw: Any) -> None:
        self._enum_cls = enum_cls
        super().__init__(length=length, **kw)

    def process_bind_param(self, value: Any, dialect: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, self._enum_cls):
            return value.value
        return self._enum_cls(value).value

    def process_result_value(self, value: Any, dialect: Any) -> Enum | None:
        if value is None:
            return None
        return self._enum_cls(value)


@lru_cache
def get_engine(database_url: str | None = None) -> Engine:
    settings: Settings = get_settings()
    url = database_url or settings.database_url
    connect_args: dict = {}
    if url.startswith("sqlite"):
        connect_args["timeout"] = 30  # espera lock em vez de falhar imediatamente

    engine = create_engine(
        url,
        echo=settings.db_echo,
        future=True,
        connect_args=connect_args,
        pool_pre_ping=True,
    )

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _record):  # noqa: ANN001
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()

    return engine


@lru_cache
def _session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    return sessionmaker(
        bind=get_engine(database_url),
        autoflush=False,
        expire_on_commit=False,
        future=True,
    )


def new_session(database_url: str | None = None) -> Session:
    return _session_factory(database_url)()


@contextmanager
def session_scope(database_url: str | None = None) -> Iterator[Session]:
    """Transação com commit/rollback automático.

    Uma falha ao persistir um município não deve corromper o banco: o rollback
    isola a transação daquele município, e o próximo segue em transação nova.
    """
    session = new_session(database_url)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
