import asyncio
import hashlib
from uuid import UUID

import pytest
from app.knowledge.embeddings import EmbeddingProvider
from app.knowledge.ingestion import ingest_document
from app.knowledge.retrieval import hybrid_search
from app.models import KnowledgeChunk, KnowledgeSource, Workspace
from sqlalchemy import select


class DeterministicEvaluationEmbeddings:
    """Repeatable test/evaluation fixture; never selected by production configuration."""

    model = "evaluation-token-hash"
    version = "fixture-v1"
    dimensions = 768

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vector = [0.0] * self.dimensions
            for token in set(text.lower().split()):
                index = int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big") % len(
                    vector
                )
                vector[index] += 1.0
            vectors.append(vector)
        return vectors


class ConstantEmbeddings:
    def __init__(self, model: str, version: str) -> None:
        self.model = model
        self.version = version
        self.dimensions = 768

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] * self.dimensions for _ in texts]


@pytest.mark.integration
async def test_ingestion_hybrid_retrieval_and_workspace_isolation(session_factory) -> None:
    embedder: EmbeddingProvider = DeterministicEvaluationEmbeddings()
    async with session_factory() as session:
        first_workspace = Workspace(slug="knowledge-a")
        second_workspace = Workspace(slug="knowledge-b")
        session.add_all([first_workspace, second_workspace])
        await session.flush()
        first_id: UUID = first_workspace.id
        second_id: UUID = second_workspace.id

        source = await ingest_document(
            session,
            first_id,
            title="Database incident guide",
            content="# PostgreSQL latency\n\nConnection pool saturation causes database latency.",
            source_uri="https://docs.example.test/db-latency.md",
            author="SRE",
            license="internal",
            embedding_provider=embedder,
        )
        source_id = source.id
        same_source = await ingest_document(
            session,
            first_id,
            title="Database incident guide revised",
            content="# PostgreSQL latency\n\nConnection pool saturation causes database latency.",
            source_uri="https://docs.example.test/db-latency.md",
            author="SRE",
            license="internal",
            embedding_provider=embedder,
        )
        assert same_source.id == source_id
        assert (
            await session.scalar(
                select(KnowledgeChunk.id).where(KnowledgeChunk.workspace_id == first_id)
            )
        ) is not None
        assert (
            await session.scalar(
                select(KnowledgeSource.title).where(KnowledgeSource.id == source_id)
            )
            == "Database incident guide revised"
        )
        replaced_source = await ingest_document(
            session,
            first_id,
            title="Database incident guide revised again",
            content="# PostgreSQL failover\n\nFailover readiness requires replica monitoring.",
            source_uri="https://docs.example.test/db-latency.md",
            author="SRE",
            license="internal",
            embedding_provider=embedder,
        )
        assert replaced_source.id == source_id
        replaced_chunks = list(
            (
                await session.scalars(
                    select(KnowledgeChunk).where(KnowledgeChunk.source_id == source_id)
                )
            ).all()
        )
        assert len(replaced_chunks) == 1
        assert "Failover readiness" in replaced_chunks[0].content

        await ingest_document(
            session,
            second_id,
            title="Private payment document",
            content="# Secrets\n\nPayment system private remediation details.",
            source_uri=None,
            author=None,
            license=None,
            embedding_provider=embedder,
        )
        results = await hybrid_search(
            session,
            first_id,
            "PostgreSQL connection pool latency",
            top_k=5,
            embedding_provider=embedder,
        )
        assert results
        assert all(result.source_id == source_id for result in results)
        assert results[0].embedding_model == embedder.model
        assert results[0].embedding_version == embedder.version
        assert "Payment system" not in " ".join(item.content for item in results)

        with pytest.raises(ValueError, match="top_k"):
            await hybrid_search(session, first_id, "query", top_k=21, embedding_provider=embedder)


@pytest.mark.integration
async def test_vector_search_excludes_stored_embedding_versions(session_factory) -> None:
    old_provider = ConstantEmbeddings("embed-model", "old")
    active_provider = ConstantEmbeddings("embed-model", "current")
    async with session_factory() as session:
        workspace = Workspace(slug="knowledge-version-filter")
        session.add(workspace)
        await session.flush()
        await ingest_document(
            session,
            workspace.id,
            title="Old embedding document",
            content="This document contains no search terms.",
            source_uri="https://docs.example.test/old-model.md",
            author=None,
            license=None,
            embedding_provider=old_provider,
        )
        results = await hybrid_search(
            session,
            workspace.id,
            "unmatchedterm",
            top_k=5,
            embedding_provider=active_provider,
        )
        assert results == []


@pytest.mark.integration
async def test_concurrent_replacements_serialize_by_workspace_source_key(session_factory) -> None:
    embedder: EmbeddingProvider = DeterministicEvaluationEmbeddings()
    async with session_factory() as session:
        workspace = Workspace(slug="knowledge-concurrent-replace")
        session.add(workspace)
        await session.flush()
        workspace_id = workspace.id
        await session.commit()

    async def replace(title: str, content: str) -> None:
        async with session_factory() as session:
            await ingest_document(
                session,
                workspace_id,
                title=title,
                content=content,
                source_uri="https://docs.example.test/concurrent.md",
                author=None,
                license=None,
                embedding_provider=embedder,
            )

    contents = [
        "# First version\n\nalpha unique payload",
        "# Second version\n\nbeta unique payload",
    ]
    await asyncio.gather(
        replace("first", contents[0]),
        replace("second", contents[1]),
    )
    async with session_factory() as session:
        sources = list(
            (
                await session.scalars(
                    select(KnowledgeSource).where(
                        KnowledgeSource.workspace_id == workspace_id,
                        KnowledgeSource.source_uri == "https://docs.example.test/concurrent.md",
                    )
                )
            ).all()
        )
        assert len(sources) == 1
        chunks = list(
            (
                await session.scalars(
                    select(KnowledgeChunk).where(KnowledgeChunk.source_id == sources[0].id)
                )
            ).all()
        )
        assert len(chunks) == 1
        assert chunks[0].content in {"alpha unique payload", "beta unique payload"}
