import pytest
from app.investigation import deterministic_investigation


@pytest.mark.asyncio
async def test_deterministic_investigation_has_attributed_evidence() -> None:
    _, finding = await deterministic_investigation({"service": "payments"}, max_tool_calls=1)
    evidence_ids = {item["id"] for item in finding["evidence"]}  # type: ignore[index]
    fact = finding["observed_facts"][0]  # type: ignore[index]
    assert set(fact["evidence_ids"]).issubset(evidence_ids)
    assert finding["hypotheses"][0]["state"] == "supported"  # type: ignore[index]


@pytest.mark.asyncio
async def test_deterministic_investigation_enforces_tool_budget() -> None:
    with pytest.raises(ValueError, match="max_tool_calls"):
        await deterministic_investigation({}, max_tool_calls=0)
