import asyncio
import subprocess
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


def _database_url(url: str, database: str) -> str:
    return f"{url.rsplit('/', 1)[0]}/{database}"


async def _alembic(config: Path, *arguments: str) -> None:
    result = await asyncio.to_thread(
        subprocess.run,
        ["uv", "run", "alembic", "-c", str(config), *arguments],
        cwd="backend",
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


async def _assert_head_schema(database_url: str) -> None:
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            assert await connection.scalar(text("SELECT version_num FROM alembic_version")) == (
                "0002_alert_lifecycle"
            )
            assert await connection.scalar(text("SELECT vector_dims('[1,2,3]'::vector)")) == 3
            tables = set(
                (
                    await connection.scalars(
                        text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                    )
                ).all()
            )
            assert {
                "workspaces",
                "incidents",
                "investigations",
                "investigation_events",
                "incident_events",
                "alert_receipts",
            } <= tables
            index_definition = await connection.scalar(
                text(
                    "SELECT indexdef FROM pg_indexes WHERE schemaname = 'public' "
                    "AND indexname = 'uq_open_incident_alert_key'"
                )
            )
            assert index_definition is not None
            assert "status)::text <> 'resolved'::text" in index_definition
            constraints = set(
                (
                    await connection.scalars(
                        text(
                            "SELECT conname FROM pg_constraint "
                            "WHERE conrelid = 'alert_receipts'::regclass"
                        )
                    )
                ).all()
            )
            assert "uq_alert_receipt_source" in constraints
    finally:
        await engine.dispose()


@pytest.mark.integration
@pytest.mark.migration_lifecycle
async def test_alembic_upgrade_downgrade_and_reupgrade_real_pgvector(
    test_database_url: str, tmp_path: Path
) -> None:
    database = f"migration_{uuid.uuid4().hex}"
    admin_url = _database_url(test_database_url, "postgres")
    disposable_url = _database_url(test_database_url, database)
    alembic_url = disposable_url.replace("+asyncpg", "+psycopg")
    config = tmp_path / "alembic.ini"
    config.write_text(
        "[alembic]\nscript_location = alembic\nprepend_sys_path = .\n"
        f"sqlalchemy.url = {alembic_url}\n",
        encoding="utf-8",
    )
    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        async with admin_engine.connect() as connection:
            await connection.execute(text(f'CREATE DATABASE "{database}"'))
        await _alembic(config, "upgrade", "head")
        await _assert_head_schema(disposable_url)
        await _alembic(config, "downgrade", "base")
        engine = create_async_engine(disposable_url)
        try:
            async with engine.connect() as connection:
                assert (
                    await connection.scalar(text("SELECT to_regclass('public.workspaces')")) is None
                )
                assert await connection.scalar(text("SELECT COUNT(*) FROM alembic_version")) == 0
        finally:
            await engine.dispose()
        await _alembic(config, "upgrade", "head")
        await _assert_head_schema(disposable_url)
    finally:
        async with admin_engine.connect() as connection:
            await connection.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    f"WHERE datname = '{database}' AND pid <> pg_backend_pid()"
                )
            )
            await connection.execute(text(f'DROP DATABASE IF EXISTS "{database}"'))
        await admin_engine.dispose()
