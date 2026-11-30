from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.knowledge.embeddings import EmbeddingProvider
from app.models import KnowledgeChunk, KnowledgeSource
from app.providers.http import ProviderError

MAX_SOURCE_CHARS = 500_000
MAX_CHUNKS = 256
CHUNK_TARGET = 3_000
CHUNK_OVERLAP = 200
_HTML = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>")


@dataclass(frozen=True)
class Chunk:
    heading: str | None
    content: str


def validate_document(title: str, content: str, source_uri: str | None) -> None:
    if not title.strip() or len(title) > 240:
        raise HTTPException(422, "title must contain 1 to 240 characters")
    if not content.strip() or len(content) > MAX_SOURCE_CHARS:
        raise HTTPException(413, "document must contain 1 to 500000 characters")
    if "\x00" in content or "\ufffd" in content or _HTML.search(content):
        raise HTTPException(422, "document must be valid plain Markdown or text")
    if source_uri is not None and (len(source_uri) > 2048 or "\x00" in source_uri):
        raise HTTPException(422, "source URI is invalid")


def chunk_markdown(content: str) -> list[Chunk]:
    """Deterministic heading/paragraph chunker with bounded overlap."""
    sections: list[tuple[str | None, list[str]]] = []
    heading: str | None = None
    paragraphs: list[str] = []
    for line in content.splitlines():
        match = re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", line)
        if match:
            if paragraphs:
                sections.append((heading, paragraphs))
            heading = match.group(1).strip()[:500]
            paragraphs = []
        elif not line.strip():
            if paragraphs and paragraphs[-1] != "":
                paragraphs.append("")
        else:
            paragraphs.append(line.rstrip())
    if paragraphs:
        sections.append((heading, paragraphs))

    chunks: list[Chunk] = []
    for section_heading, lines in sections:
        text = "\n".join(lines).strip()
        if not text:
            continue
        if len(text) <= CHUNK_TARGET:
            chunks.append(Chunk(section_heading, text))
            continue
        cursor = 0
        while cursor < len(text):
            end = min(cursor + CHUNK_TARGET, len(text))
            if end < len(text):
                boundary = text.rfind("\n", cursor + CHUNK_TARGET // 2, end)
                if boundary > cursor:
                    end = boundary
            piece = text[cursor:end].strip()
            if piece:
                chunks.append(Chunk(section_heading, piece))
            if end == len(text):
                break
            cursor = max(cursor + 1, end - CHUNK_OVERLAP)
    if not chunks:
        raise HTTPException(422, "document contains no indexable text")
    if len(chunks) > MAX_CHUNKS:
        raise HTTPException(413, "document produces too many chunks")
    return chunks


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


async def ingest_document(
    session: AsyncSession,
    workspace_id: UUID,
    *,
    title: str,
    content: str,
    source_uri: str | None,
    author: str | None,
    license: str | None,
    embedding_provider: EmbeddingProvider,
) -> KnowledgeSource:
    validate_document(title, content, source_uri)
    if len(content.encode("utf-8")) > MAX_SOURCE_CHARS:
        raise HTTPException(413, "document exceeds UTF-8 byte limit")
    for label, value, limit in (("author", author, 240), ("license", license, 120)):
        if value is not None and (len(value) > limit or "\x00" in value):
            raise HTTPException(422, f"{label} metadata is invalid")
    parts = chunk_markdown(content)
    try:
        vectors: list[list[float]] = []
        for start in range(0, len(parts), 64):
            batch = parts[start : start + 64]
            vectors.extend(await embedding_provider.embed([part.content for part in batch]))
    except ProviderError as exc:
        raise HTTPException(502, "Embedding provider request failed") from exc
    if len(vectors) != len(parts) or any(
        len(vector) != embedding_provider.dimensions for vector in vectors
    ):
        raise HTTPException(502, "embedding provider returned inconsistent vectors")
    content_hash = _sha(content)
    source_key = _sha(source_uri.strip() if source_uri else f"content:{content_hash}")
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"knowledge:{workspace_id}:{content_hash}"},
    )
    existing = await session.scalar(
        select(KnowledgeSource).where(
            KnowledgeSource.workspace_id == workspace_id,
            KnowledgeSource.source_key == source_key,
        )
    )
    if existing is None:
        source = KnowledgeSource(
            workspace_id=workspace_id,
            title=title.strip(),
            source_uri=source_uri,
            author=author,
            license=license,
            content_hash=content_hash,
            source_key=source_key,
            media_type="text/markdown",
        )
        session.add(source)
        await session.flush()
    else:
        source = existing
        source.title = title.strip()
        source.source_uri = source_uri
        source.author = author
        source.license = license
        source.content_hash = content_hash
        await session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.source_id == source.id))
    for ordinal, (part, vector) in enumerate(zip(parts, vectors, strict=True)):
        if not all(-1e6 < item < 1e6 for item in vector):
            raise HTTPException(502, "embedding provider returned invalid vector values")
        session.add(
            KnowledgeChunk(
                source_id=source.id,
                workspace_id=workspace_id,
                ordinal=ordinal,
                heading=part.heading,
                content=part.content,
                content_hash=_sha(part.content),
                embedding=vector,
                embedding_model=embedding_provider.model,
                embedding_version=embedding_provider.version,
                embedding_dimensions=embedding_provider.dimensions,
            )
        )
    await session.commit()
    await session.refresh(source)
    return source
