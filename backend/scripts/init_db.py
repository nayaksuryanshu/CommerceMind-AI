import logging
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.database import missing_tables


logger = logging.getLogger(__name__)


def run():
    try:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        command.upgrade(config, "head")
        missing = missing_tables()
        if missing:
            raise RuntimeError(f"Database schema is incomplete: {', '.join(missing)}")
    except Exception:
        logger.exception("Database schema initialization failed.")
        raise
    print("Database schema is up to date.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
