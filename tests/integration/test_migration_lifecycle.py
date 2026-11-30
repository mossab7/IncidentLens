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
                "0004_investigation_evidence"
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
                "knowledge_sources",
                "knowledge_chunks",
                "investigation_evidence",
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
            knowledge_constraints = set(
                (
                    await connection.scalars(
                        text(
                            "SELECT conname FROM pg_constraint "
                            "WHERE conrelid = 'knowledge_chunks'::regclass"
                        )
                    )
                ).all()
            )
            assert "fk_knowledge_chunk_source_workspace" in knowledge_constraints
            assert "uq_knowledge_chunk_ordinal" in knowledge_constraints
            assert "ck_knowledge_embedding_dimensions" in knowledge_constraints
            evidence_constraints = set(
                (
                    await connection.scalars(
                        text(
                            "SELECT conname FROM pg_constraint "
                            "WHERE conrelid = 'investigation_evidence'::regclass"
                        )
                    )
                ).all()
            )
            assert "fk_evidence_investigation_workspace" in evidence_constraints
            assert (
                await connection.scalar(
                    text(
                        "SELECT indexdef FROM pg_indexes WHERE schemaname = 'public' "
                        "AND indexname = 'ix_knowledge_chunks_search'"
                    )
                )
                is not None
            )
            foreign_keys = set(
                (
                    await connection.execute(
                        text(
                            "SELECT conrelid::regclass::text, confrelid::regclass::text, "
                            "pg_get_constraintdef(oid) "
                            "FROM pg_constraint WHERE contype = 'f'"
                        )
                    )
                ).all()
            )
            assert {
                (
                    "incidents",
                    "workspaces",
                    "FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE",
                ),
                (
                    "investigations",
                    "workspaces",
                    "FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE",
                ),
                (
                    "investigations",
                    "incidents",
                    "FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE",
                ),
                (
                    "alert_receipts",
                    "workspaces",
                    "FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE",
                ),
                (
                    "alert_receipts",
                    "incidents",
                    "FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE",
                ),
                (
                    "incident_events",
                    "workspaces",
                    "FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE",
                ),
                (
                    "incident_events",
                    "incidents",
                    "FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE",
                ),
                (
                    "investigation_events",
                    "investigations",
                    "FOREIGN KEY (investigation_id) "
                    "REFERENCES investigations(id) ON DELETE CASCADE",
                ),
            } <= foreign_keys
    finally:
        await engine.dispose()


async def _insert_valid_lifecycle_fixture(database_url: str, source_key: str) -> None:
    workspace_id = uuid.uuid4()
    incident_id = uuid.uuid4()
    receipt_id = uuid.uuid4()
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("INSERT INTO workspaces (id, slug) VALUES (:id, :slug)"),
                {"id": workspace_id, "slug": f"migration-{workspace_id.hex}"},
            )
            await connection.execute(
                text(
                    "INSERT INTO incidents "
                    "(id, workspace_id, title, status, severity, fingerprint, labels) "
                    "VALUES (:id, :workspace_id, 'migration fixture', 'open', 'warning', "
                    ":fingerprint, '{}'::jsonb)"
                ),
                {
                    "id": incident_id,
                    "workspace_id": workspace_id,
                    "fingerprint": source_key,
                },
            )
            await connection.execute(
                text(
                    "INSERT INTO alert_receipts "
                    "(id, workspace_id, incident_id, payload_hash, source_key) "
                    "VALUES (:id, :workspace_id, :incident_id, :payload_hash, :source_key)"
                ),
                {
                    "id": receipt_id,
                    "workspace_id": workspace_id,
                    "incident_id": incident_id,
                    "payload_hash": source_key,
                    "source_key": source_key,
                },
            )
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
        # This direct transition is intentionally first: it proves a truly empty
        # PostgreSQL database can reach the current revision in one Alembic command.
        await _alembic(config, "upgrade", "head")
        await _assert_head_schema(disposable_url)
        await _insert_valid_lifecycle_fixture(disposable_url, "empty-head-fixture")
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

        # A separate base-to-0001-to-head path exercises the 0002 source_key data migration.
        await _alembic(config, "upgrade", "0001_initial")
        legacy_workspace_id = uuid.uuid4()
        legacy_incident_id = uuid.uuid4()
        legacy_receipt_id = uuid.uuid4()
        legacy_hash = "legacy-payload-hash"
        legacy_engine = create_async_engine(disposable_url, pool_pre_ping=True)
        try:
            async with legacy_engine.begin() as connection:
                await connection.execute(
                    text("INSERT INTO workspaces (id, slug) VALUES (:id, 'legacy')"),
                    {"id": legacy_workspace_id},
                )
                await connection.execute(
                    text(
                        "INSERT INTO incidents "
                        "(id, workspace_id, title, status, severity, labels) "
                        "VALUES (:id, :workspace_id, 'legacy', 'open', 'warning', '{}'::jsonb)"
                    ),
                    {"id": legacy_incident_id, "workspace_id": legacy_workspace_id},
                )
                await connection.execute(
                    text(
                        "INSERT INTO alert_receipts "
                        "(id, workspace_id, incident_id, payload_hash) "
                        "VALUES (:id, :workspace_id, :incident_id, :payload_hash)"
                    ),
                    {
                        "id": legacy_receipt_id,
                        "workspace_id": legacy_workspace_id,
                        "incident_id": legacy_incident_id,
                        "payload_hash": legacy_hash,
                    },
                )
        finally:
            await legacy_engine.dispose()
        await _alembic(config, "upgrade", "head")
        await _assert_head_schema(disposable_url)
        engine = create_async_engine(disposable_url, pool_pre_ping=True)
        try:
            async with engine.connect() as connection:
                assert (
                    await connection.scalar(
                        text("SELECT source_key FROM alert_receipts WHERE id = :id"),
                        {"id": legacy_receipt_id},
                    )
                    == legacy_hash
                )
        finally:
            await engine.dispose()
        await _insert_valid_lifecycle_fixture(disposable_url, "head-fixture")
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
        await _insert_valid_lifecycle_fixture(disposable_url, "reupgrade-fixture")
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
