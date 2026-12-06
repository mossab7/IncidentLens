import hashlib
import json
from pathlib import Path
from uuid import uuid4

import pytest
from app.knowledge.embeddings import EmbeddingProvider
from app.knowledge.evaluation import score_retrieval
from app.knowledge.ingestion import ingest_document
from app.knowledge.retrieval import hybrid_search
from app.models import Workspace


class EvaluationEmbeddingFixture:
    model = "evaluation-token-hash"
    version = "fixture-v1"
    dimensions = 768

    async def embed(self, texts: list[str]) -> list[list[float]]:
        result = []
        for text in texts:
            vector = [0.0] * self.dimensions
            for token in set(text.lower().split()):
                index = int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], "big") % 768
                vector[index] += 1.0
            result.append(vector)
        return result


@pytest.mark.integration
async def test_checked_in_retrieval_corpus_recall_and_mrr(session_factory) -> None:
    corpus_path = Path(__file__).parents[1] / "evaluation" / "retrieval_corpus.json"
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    provider: EmbeddingProvider = EvaluationEmbeddingFixture()
    async with session_factory() as session:
        workspace = Workspace(slug=f"eval-{uuid4().hex[:12]}")
        session.add(workspace)
        await session.flush()
        source_keys: dict[str, object] = {}
        for document in corpus["documents"]:
            source = await ingest_document(
                session,
                workspace.id,
                title=document["title"],
                content=document["content"],
                source_uri=f"evaluation://{document['key']}",
                author="IncidentLens evaluation",
                license="CC0-test-fixture",
                embedding_provider=provider,
            )
            source_keys[document["key"]] = source.id

        rankings: list[list[str]] = []
        labels: list[set[str]] = []
        for item in corpus["queries"]:
            results = await hybrid_search(
                session,
                workspace.id,
                item["query"],
                top_k=3,
                embedding_provider=provider,
            )
            rankings.append(
                [
                    key
                    for result in results
                    for key, source_id in source_keys.items()
                    if source_id == result.source_id
                ]
            )
            labels.append(set(item["relevant"]))

    metrics = score_retrieval(rankings, labels, k=3)
    assert metrics.recall_at_k >= 1.0
    assert metrics.mean_reciprocal_rank >= 0.66
    assert metrics.ndcg_at_k >= 0.66
