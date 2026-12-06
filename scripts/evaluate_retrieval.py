#!/usr/bin/env python3
"""Measure retrieval ranking and latency on a disposable PostgreSQL database."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import platform
import sys
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT = Path(__file__).resolve().parents[1]
CORPUS_PATH = ROOT / "tests/evaluation/retrieval_benchmark_corpus.json"
DEFAULT_OUTPUT = ROOT / "docs/evaluation/results/retrieval-benchmark-v1.json"
TOP_K = 5
METRIC_KS = (1, 3, TOP_K)
WARMUP_RUNS = 1

sys.path.insert(0, str(ROOT / "backend"))

from app.knowledge.embeddings import EmbeddingProvider  # noqa: E402
from app.knowledge.evaluation import RetrievalMetrics, score_retrieval  # noqa: E402
from app.knowledge.ingestion import ingest_document  # noqa: E402
from app.knowledge.retrieval import hybrid_search  # noqa: E402
from app.models import KnowledgeChunk, Workspace  # noqa: E402


class EvaluationEmbeddingFixture:
    """Stable token hashing for regression comparison; not a semantic model."""

    model = "evaluation-token-hash"
    version = "fixture-v2"
    dimensions = 768

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for value in texts:
            vector = [0.0] * self.dimensions
            for token in set(value.lower().split()):
                index = int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big") % 768
                vector[index] += 1.0
            vectors.append(vector)
        return vectors


def _percentile(samples: Sequence[float], percentile: float) -> float:
    if not samples or not 0 <= percentile <= 100:
        raise ValueError("percentile requires samples and a value between 0 and 100")
    ordered = sorted(samples)
    position = (len(ordered) - 1) * percentile / 100
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _metrics_by_k(
    rankings: list[list[str]], labels: list[set[str]], metric_ks: Sequence[int]
) -> dict[str, dict[str, float]]:
    results: dict[str, dict[str, float]] = {}
    for k in metric_ks:
        metrics: RetrievalMetrics = score_retrieval(rankings, labels, k=k)
        results[str(k)] = {
            "recall_at_k": round(metrics.recall_at_k, 6),
            "mean_reciprocal_rank": round(metrics.mean_reciprocal_rank, 6),
            "ndcg_at_k": round(metrics.ndcg_at_k, 6),
        }
    return results


def _validate_corpus(corpus: dict[str, Any]) -> None:
    if not isinstance(corpus.get("documents"), list) or not corpus["documents"]:
        raise ValueError("evaluation corpus must contain documents")
    if not isinstance(corpus.get("queries"), list) or not corpus["queries"]:
        raise ValueError("evaluation corpus must contain queries")
    keys = [item.get("key") for item in corpus["documents"]]
    if any(not isinstance(key, str) or not key for key in keys) or len(set(keys)) != len(keys):
        raise ValueError("evaluation document keys must be unique non-empty strings")
    known = set(keys)
    for item in corpus["queries"]:
        relevant = item.get("relevant")
        if not isinstance(item.get("query"), str) or not item["query"].strip():
            raise ValueError("each evaluation query must be non-empty")
        if (
            not isinstance(relevant, list)
            or not relevant
            or any(not isinstance(key, str) for key in relevant)
            or not set(relevant) <= known
        ):
            raise ValueError("each query must label at least one known relevant document")


async def _rank_by_source(
    session: AsyncSession,
    workspace_id: UUID,
    source_keys: dict[UUID, str],
    query: str,
    *,
    method: str,
    embedding_provider: EmbeddingProvider,
    top_k: int,
) -> list[str]:
    if method == "hybrid":
        chunks = await hybrid_search(
            session,
            workspace_id,
            query,
            top_k=top_k,
            embedding_provider=embedding_provider,
        )
        source_ids = [chunk.source_id for chunk in chunks]
    elif method == "lexical":
        tsquery = func.plainto_tsquery("english", query)
        chunks = list(
            (
                await session.scalars(
                    select(KnowledgeChunk)
                    .where(
                        KnowledgeChunk.workspace_id == workspace_id,
                        KnowledgeChunk.search_vector.op("@@")(tsquery),
                    )
                    .order_by(
                        func.ts_rank_cd(KnowledgeChunk.search_vector, tsquery).desc(),
                        KnowledgeChunk.id,
                    )
                    .limit(top_k * 4)
                )
            ).all()
        )
        source_ids = [chunk.source_id for chunk in chunks]
    elif method == "vector":
        vector = (await embedding_provider.embed([query]))[0]
        chunks = list(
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
        source_ids = [chunk.source_id for chunk in chunks]
    else:
        raise ValueError(f"unsupported retrieval method: {method}")

    ranking: list[str] = []
    for source_id in source_ids:
        key = source_keys.get(source_id)
        if key is not None and key not in ranking:
            ranking.append(key)
        if len(ranking) == top_k:
            break
    return ranking


async def _database_metadata(session: AsyncSession) -> dict[str, str]:
    result = (
        (
            await session.execute(
                text(
                    "SELECT current_setting('server_version') AS postgres_version, "
                    "(SELECT extversion FROM pg_extension "
                    "WHERE extname = 'vector') AS pgvector_version"
                )
            )
        )
        .mappings()
        .one()
    )
    vector_version = result["pgvector_version"]
    if not vector_version:
        raise RuntimeError("pgvector extension is required; apply migrations before evaluation")
    return {
        "postgres_version": str(result["postgres_version"]),
        "pgvector_version": str(vector_version),
    }


async def evaluate(
    database_url: str, corpus: dict[str, Any], corpus_sha256: str, *, repetitions: int
) -> dict[str, Any]:
    _validate_corpus(corpus)
    provider = EvaluationEmbeddingFixture()
    methods = ("lexical", "vector", "hybrid")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    workspace_id = None
    output: dict[str, Any]
    try:
        async with engine.begin() as connection:
            await connection.execute(text("SELECT 1"))
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            database = await _database_metadata(session)
            workspace = Workspace(slug=f"retrieval-eval-{uuid4().hex[:16]}")
            session.add(workspace)
            await session.flush()
            workspace_id = workspace.id
            source_keys: dict[UUID, str] = {}
            for document in corpus["documents"]:
                source = await ingest_document(
                    session,
                    workspace.id,
                    title=document["title"],
                    content=document["content"],
                    source_uri=f"evaluation://{corpus['evaluation_version']}/{document['key']}",
                    author=corpus["author"],
                    license=corpus["license"],
                    embedding_provider=provider,
                )
                source_keys[source.id] = document["key"]

            rankings: dict[str, list[list[str]]] = {method: [] for method in methods}
            latencies: dict[str, list[float]] = {method: [] for method in methods}
            query_details: list[dict[str, Any]] = []
            labels = [set(item["relevant"]) for item in corpus["queries"]]
            for query in corpus["queries"]:
                for method in methods:
                    for _ in range(WARMUP_RUNS):
                        await _rank_by_source(
                            session,
                            workspace.id,
                            source_keys,
                            query["query"],
                            method=method,
                            embedding_provider=provider,
                            top_k=TOP_K,
                        )
                per_query_results: dict[str, list[str]] = {}
                for _ in range(repetitions):
                    for method in methods:
                        start = time.perf_counter()
                        ranking = await _rank_by_source(
                            session,
                            workspace.id,
                            source_keys,
                            query["query"],
                            method=method,
                            embedding_provider=provider,
                            top_k=TOP_K,
                        )
                        latencies[method].append((time.perf_counter() - start) * 1000)
                        per_query_results[method] = ranking
                for method in methods:
                    rankings[method].append(per_query_results[method])
                query_details.append(
                    {
                        "query": query["query"],
                        "relevant_keys": sorted(query["relevant"]),
                        "ranked_keys": per_query_results,
                    }
                )

            quality = {
                method: _metrics_by_k(rankings[method], labels, METRIC_KS) for method in methods
            }
            timing = {
                method: {
                    "samples": len(latencies[method]),
                    "p50_ms": round(_percentile(latencies[method], 50), 3),
                    "p95_ms": round(_percentile(latencies[method], 95), 3),
                }
                for method in methods
            }
            output = {
                "report_version": "incidentlens-retrieval-results-v1",
                "generated_at_utc": datetime.now(UTC).isoformat(),
                "command": (
                    "make evaluate-retrieval TEST_DATABASE_URL=<disposable-postgresql-url> "
                    f"EVAL_REPETITIONS={repetitions}"
                ),
                "corpus": {
                    "version": corpus["evaluation_version"],
                    "sha256": corpus_sha256,
                    "provenance": corpus["provenance"],
                    "author": corpus["author"],
                    "license": corpus["license"],
                    "documents": len(corpus["documents"]),
                    "queries": len(corpus["queries"]),
                    "relevance_judgments": sum(len(item) for item in labels),
                },
                "environment": {
                    **database,
                    "python": platform.python_version(),
                    "platform": platform.platform(),
                    "logical_cpu_count": os.cpu_count(),
                    "sqlalchemy": _package_version("sqlalchemy"),
                    "pgvector_python": _package_version("pgvector"),
                    "embedding_model": provider.model,
                    "embedding_version": provider.version,
                    "embedding_dimensions": provider.dimensions,
                },
                "method": {
                    "ranking_k": TOP_K,
                    "metric_k_values": list(METRIC_KS),
                    "warmup_runs_per_query_method": WARMUP_RUNS,
                    "measured_repetitions_per_query_method": repetitions,
                    "latency_percentile_method": (
                        "linear interpolation over sorted wall-clock samples"
                    ),
                    "latency_includes": (
                        "embedding fixture and retrieval database query; excludes ingestion"
                    ),
                },
                "quality_metrics": quality,
                "latency_ms": timing,
                "query_results": query_details,
                "limitations": [
                    "The corpus and judgments are small, synthetic, hand-authored fixtures.",
                    (
                        "The token-hash embedding fixture is deterministic and is not a semantic "
                        "embedding model."
                    ),
                    (
                        "Scores describe this corpus only and do not establish production "
                        "retrieval quality."
                    ),
                    (
                        "Latency is a local test-environment observation, not a production "
                        "performance claim."
                    ),
                    (
                        "One document maps to one short chunk in this corpus; large multi-chunk "
                        "sources are not represented."
                    ),
                ],
            }
    finally:
        if workspace_id is not None:
            async with async_sessionmaker(engine, expire_on_commit=False)() as cleanup_session:
                await cleanup_session.execute(delete(Workspace).where(Workspace.id == workspace_id))
                await cleanup_session.commit()
        await engine.dispose()

    return output


def _package_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "unknown"


def _markdown_report(result: dict[str, Any]) -> str:
    lines = [
        "# Retrieval benchmark result",
        "",
        f"Generated: `{result['generated_at_utc']}`",
        f"Corpus: `{result['corpus']['version']}` (SHA-256 `{result['corpus']['sha256']}`)",
        (
            f"Environment: PostgreSQL `{result['environment']['postgres_version']}`, "
            f"pgvector `{result['environment']['pgvector_version']}`, "
            f"Python `{result['environment']['python']}`."
        ),
        "",
        "## Ranking quality",
        "",
        "| Method | Recall@1 | Recall@3 | Recall@5 | MRR | nDCG@1 | nDCG@3 | nDCG@5 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for method in ("lexical", "vector", "hybrid"):
        metrics = result["quality_metrics"][method]
        lines.append(
            f"| {method} | {metrics['1']['recall_at_k']:.3f} | "
            f"{metrics['3']['recall_at_k']:.3f} | {metrics['5']['recall_at_k']:.3f} | "
            f"{metrics['5']['mean_reciprocal_rank']:.3f} | {metrics['1']['ndcg_at_k']:.3f} | "
            f"{metrics['3']['ndcg_at_k']:.3f} | {metrics['5']['ndcg_at_k']:.3f} |"
        )
    lines.extend(
        [
            "",
            "## Retrieval latency",
            "",
            "| Method | Samples | p50 (ms) | p95 (ms) |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for method in ("lexical", "vector", "hybrid"):
        timing = result["latency_ms"][method]
        lines.append(
            f"| {method} | {timing['samples']} | {timing['p50_ms']:.3f} | {timing['p95_ms']:.3f} |"
        )
    lines.extend(["", "## Limitations", ""])
    lines.extend(f"- {limitation}" for limitation in result["limitations"])
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.environ.get("TEST_DATABASE_URL"))
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if not args.database_url or not args.database_url.startswith("postgresql+asyncpg://"):
        parser.error("--database-url or TEST_DATABASE_URL must use PostgreSQL via asyncpg")
    if args.repetitions < 1 or args.repetitions > 100:
        parser.error("--repetitions must be between 1 and 100")
    try:
        corpus_bytes = CORPUS_PATH.read_bytes()
        corpus = json.loads(corpus_bytes)
        result = asyncio.run(
            evaluate(
                args.database_url,
                corpus,
                hashlib.sha256(corpus_bytes).hexdigest(),
                repetitions=args.repetitions,
            )
        )
    except Exception as exc:
        print(f"retrieval evaluation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path = args.output.with_suffix(".md")
    markdown_path.write_text(_markdown_report(result), encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
    print(f"JSON report: {args.output}")
    print(f"Markdown report: {args.output.with_suffix('.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
