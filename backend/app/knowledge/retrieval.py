from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.knowledge.embeddings import EmbeddingProvider
from app.models import KnowledgeChunk, KnowledgeSource

RRF_K = 60
MAX_QUERY_CHARS = 1000
MAX_TOP_K = 20


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: UUID
    source_id: UUID
    title: str
    source_uri: str | None
    author: str | None
    license: str | None
    heading: str | None
    content: str
    embedding_model: str
    embedding_version: str
    score: float


async def hybrid_search(
    session: AsyncSession,
    workspace_id: UUID,
    query: str,
    *,
    top_k: int,
    embedding_provider: EmbeddingProvider,
) -> list[RetrievedChunk]:
    query = query.strip()
    if not query or len(query) > MAX_QUERY_CHARS:
        raise ValueError("query must contain 1 to 1000 characters")
    if not 1 <= top_k <= MAX_TOP_K:
        raise ValueError("top_k must be between 1 and 20")
    vectors = await embedding_provider.embed([query])
    vector = vectors[0]
    if len(vector) != embedding_provider.dimensions:
        raise ValueError("embedding provider returned an inconsistent vector")

    vector_rows = list(
        (
            await session.scalars(
                select(KnowledgeChunk)
                .where(
                    KnowledgeChunk.workspace_id == workspace_id,
                    KnowledgeChunk.embedding_model == embedding_provider.model,
                    KnowledgeChunk.embedding_version == embedding_provider.version,
                )
                .order_by(KnowledgeChunk.embedding.cosine_distance(vector), KnowledgeChunk.id)
                .limit(top_k * 4)
            )
        ).all()
    )
    fulltext_rows = list(
        (
            await session.scalars(
                select(KnowledgeChunk)
                .where(
                    KnowledgeChunk.workspace_id == workspace_id,
                    KnowledgeChunk.search_vector.op("@@")(func.plainto_tsquery("english", query)),
                )
                .order_by(
                    func.ts_rank_cd(
                        KnowledgeChunk.search_vector, func.plainto_tsquery("english", query)
                    ).desc(),
                    KnowledgeChunk.id,
                )
                .limit(top_k * 4)
            )
        ).all()
    )
    fused: dict[UUID, float] = {}
    chunks: dict[UUID, KnowledgeChunk] = {}
    for ranked in (vector_rows, fulltext_rows):
        for rank, chunk in enumerate(ranked, start=1):
            chunks[chunk.id] = chunk
            fused[chunk.id] = fused.get(chunk.id, 0.0) + 1.0 / (RRF_K + rank)
    ordered = sorted(fused, key=lambda chunk_id: (-fused[chunk_id], str(chunk_id)))[:top_k]
    source_ids = {chunks[item].source_id for item in ordered}
    sources = {
        source.id: source
        for source in (
            await session.scalars(
                select(KnowledgeSource).where(
                    KnowledgeSource.workspace_id == workspace_id,
                    KnowledgeSource.id.in_(source_ids),
                )
            )
        ).all()
    }
    results: list[RetrievedChunk] = []
    for chunk_id in ordered:
        chunk = chunks[chunk_id]
        source = sources.get(chunk.source_id)
        if source is None:
            continue
        results.append(
            RetrievedChunk(
                chunk_id=chunk.id,
                source_id=source.id,
                title=source.title,
                source_uri=source.source_uri,
                author=source.author,
                license=source.license,
                heading=chunk.heading,
                content=chunk.content,
                embedding_model=chunk.embedding_model,
                embedding_version=chunk.embedding_version,
                score=fused[chunk_id],
            )
        )
    return results
