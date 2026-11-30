from math import log2

import pytest
from app.knowledge.evaluation import score_retrieval


def test_score_retrieval_reports_recall_mrr_and_ndcg() -> None:
    metrics = score_retrieval(
        [["relevant", "other"], ["other", "relevant-b", "relevant-a"]],
        [{"relevant"}, {"relevant-a", "relevant-b"}],
        k=2,
    )

    assert metrics.recall_at_k == pytest.approx(0.75)
    assert metrics.mean_reciprocal_rank == pytest.approx(0.75)
    expected_second_ndcg = (1.0 / log2(3)) / (1.0 + 1.0 / log2(3))
    assert metrics.ndcg_at_k == pytest.approx((1.0 + expected_second_ndcg) / 2)


@pytest.mark.parametrize(
    ("rankings", "relevant", "k"),
    [
        ([], [], 1),
        ([["a"]], [], 1),
        ([["a"]], [{"a"}], 0),
        ([["a"]], [set()], 1),
    ],
)
def test_score_retrieval_rejects_invalid_evaluation_inputs(rankings, relevant, k) -> None:
    with pytest.raises(ValueError):
        score_retrieval(rankings, relevant, k=k)
