import logging

from app.database import engine, Base, missing_tables
import app.models


logger = logging.getLogger(__name__)


def run():
    try:
        Base.metadata.create_all(bind=engine)
        missing = missing_tables(engine)
        if missing:
            raise RuntimeError(f"Database schema is incomplete: {', '.join(missing)}")
    except Exception:
        logger.exception("Database schema initialization failed.")
        raise
    print(f"Database schema ready: {len(Base.metadata.tables)} tables verified.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
