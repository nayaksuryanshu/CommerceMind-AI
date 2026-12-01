from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.database as database
from app.database import Base
from app.models import User


def test_initial_migration_creates_schema_idempotently_and_preserves_existing_rows(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.tables["users"].create(engine)
    with Session(engine) as db:
        db.add(User(name="Existing", email="existing@example.test", password_hash="hash"))
        db.commit()

    monkeypatch.setattr(database, "engine", engine)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    command.upgrade(config, "head")

    inspector = inspect(engine)
    assert set(Base.metadata.tables).issubset(set(inspector.get_table_names()))
    assert "brand" in {
        column["name"] for column in inspector.get_columns("products")
    }

    for table in Base.metadata.sorted_tables:
        expected_primary_key = tuple(table.primary_key.columns.keys())
        actual_primary_key = tuple(
            inspector.get_pk_constraint(table.name)["constrained_columns"]
        )
        assert actual_primary_key == expected_primary_key

        expected_foreign_keys = {
            tuple(constraint.column_keys)
            for constraint in table.foreign_key_constraints
        }
        actual_foreign_keys = {
            tuple(foreign_key["constrained_columns"])
            for foreign_key in inspector.get_foreign_keys(table.name)
        }
        assert actual_foreign_keys == expected_foreign_keys

        expected_unique_constraints = {
            tuple(constraint.columns.keys())
            for constraint in table.constraints
            if isinstance(constraint, UniqueConstraint)
        }
        actual_unique_constraints = {
            tuple(constraint["column_names"])
            for constraint in inspector.get_unique_constraints(table.name)
        }
        assert actual_unique_constraints == expected_unique_constraints

        expected_indexes = {index.name for index in table.indexes}
        actual_indexes = {
            index["name"] for index in inspector.get_indexes(table.name)
        }
        assert expected_indexes.issubset(actual_indexes)

    with Session(engine) as db:
        existing = db.query(User).filter_by(email="existing@example.test").one()
        assert existing.name == "Existing"
    engine.dispose()
