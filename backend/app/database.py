from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.config import settings


def normalize_database_url(database_url: str) -> URL:
    url = make_url(database_url)
    if url.drivername in {"postgres", "postgresql"}:
        return url.set(drivername="postgresql+psycopg")
    return url


database_url = normalize_database_url(settings.database_url)
engine_options = {"pool_pre_ping": True, "hide_parameters": True}
if database_url.get_backend_name() == "postgresql":
    engine_options.update(
        pool_size=2,
        max_overflow=2,
        pool_timeout=10,
        pool_recycle=300,
        connect_args={"connect_timeout": 5},
    )
engine = create_engine(database_url, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def missing_tables(bind=None) -> list[str]:
    inspector = inspect(engine if bind is None else bind)
    existing = set(inspector.get_table_names())
    return sorted(set(Base.metadata.tables) - existing)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
