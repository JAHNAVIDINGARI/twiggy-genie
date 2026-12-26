import asyncio

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.models import Base
from tests.conftest import check_test_server, run_alembic

pytestmark = pytest.mark.integration

TABLES = set(Base.metadata.tables)


def read_tables(url: str) -> set[str]:
    async def query() -> set[str]:
        engine = create_async_engine(url)
        try:
            async with engine.connect() as connection:
                result = await connection.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                )
                return set(result.scalars())
        finally:
            await engine.dispose()

    return asyncio.run(query())


def test_upgrade_downgrade_and_upgrade_again(new_database):
    url = new_database()
    run_alembic(url, command.upgrade, "head")
    assert read_tables(url) == TABLES | {"alembic_version"}
    run_alembic(url, command.downgrade, "base")
    assert read_tables(url) == {"alembic_version"}
    run_alembic(url, command.upgrade, "head")
    assert read_tables(url) == TABLES | {"alembic_version"}


def test_models_and_migrations_match(database_url):
    run_alembic(database_url, command.check)


def test_sql_for_review_contains_no_log_lines(capsys):
    run_alembic("postgresql+asyncpg://user@database.invalid/none", _print_sql)
    output = capsys.readouterr().out
    assert "CREATE TABLE cities" in output
    assert "INFO" not in output


def _print_sql(config):
    command.upgrade(config, "head", sql=True)


def test_remote_servers_are_refused():
    with pytest.raises(pytest.fail.Exception, match="on this machine"):
        check_test_server("postgresql+asyncpg://user@db.example.com/twiggy")
