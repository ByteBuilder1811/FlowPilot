import os
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from backend import config


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class Base(DeclarativeBase):
    pass


_engine = None
_Session = None


def init_engine(url: str | None = None):
    global _engine, _Session
    url = url or config.DB_URL
    if url.startswith("sqlite:///"):
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if url.startswith("sqlite"):
        _engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
    else:
        # Server databases: FastAPI runs sync handlers on a 40-thread pool, so the default pool (5 + 10 overflow) makes requests queue
        # for a connection under load. Size it explicitly; pre_ping + recycle survive RDS failover / idle-connection reaping.
        _engine = create_engine(url, pool_size=int(os.environ.get("FLOWPILOT_DB_POOL_SIZE", "20")), max_overflow=int(os.environ.get("FLOWPILOT_DB_MAX_OVERFLOW", "20")),
                                pool_timeout=int(os.environ.get("FLOWPILOT_DB_POOL_TIMEOUT", "10")), pool_pre_ping=True, pool_recycle=1800)
    if url.startswith("sqlite"):
        @event.listens_for(_engine, "connect")
        def _pragmas(dbapi, _):
            cur = dbapi.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()
    _Session = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def engine():
    if _engine is None:
        init_engine()
    return _engine


@contextmanager
def session():
    if _Session is None:
        init_engine()
    s = _Session()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()
