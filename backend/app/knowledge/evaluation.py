from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievalMetrics:
    recall_at_k: float
    mean_reciprocal_rank: float


def score_retrieval(
    rankings: Sequence[Sequence[str]], relevant: Sequence[set[str]], *, k: int
) -> RetrievalMetrics:
    if len(rankings) != len(relevant) or not rankings or k < 1:
        raise ValueError("evaluation rankings, labels, and k must be valid and aligned")
    recalls: list[float] = []
    reciprocal_ranks: list[float] = []
    for ranking, expected in zip(rankings, relevant, strict=True):
        if not expected:
            raise ValueError("each evaluation query must have at least one relevant document")
        top = list(ranking[:k])
        recalls.append(len(set(top) & expected) / len(expected))
        reciprocal_ranks.append(
            next(
                (1.0 / rank for rank, item in enumerate(ranking, start=1) if item in expected), 0.0
            )
        )
    return RetrievalMetrics(
        recall_at_k=sum(recalls) / len(recalls),
        mean_reciprocal_rank=sum(reciprocal_ranks) / len(reciprocal_ranks),
    )
