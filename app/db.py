from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    get_settings().sqlalchemy_url,
    pool_pre_ping=True,
    # Server-side prepared statements break behind transaction-mode poolers.
    connect_args={"prepare_threshold": None},
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    # One session per request, never shared between requests.
    with SessionLocal() as session:
        yield session
