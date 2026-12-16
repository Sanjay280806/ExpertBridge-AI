"""The test database is created by the real migrations (see conftest.py)."""

from pathlib import Path

from alembic import command
from alembic.config import Config


def test_migrations_create_exactly_what_the_models_describe():
    # Raises an error if a model was changed without a new migration.
    command.check(Config(str(Path(__file__).parent.parent / "alembic.ini")))
