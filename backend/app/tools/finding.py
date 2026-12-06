from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=80)
    tool: str = Field(min_length=1, max_length=80)
    captured_at: str
    provenance: str = Field(max_length=1000)
    content: object


class ObservedFact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    statement: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[str]


class Hypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    statement: str
    confidence: Literal["low", "medium", "high"]
    state: Literal["open", "supported", "contradicted", "insufficient_evidence"]
    supporting_evidence_ids: list[str]
    contradicting_evidence_ids: list[str]


class Recommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(min_length=1, max_length=1000)
    rationale_evidence_ids: list[str]
    advisory: Literal[True]


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["finding.v1"]
    summary: str = Field(min_length=1, max_length=2000)
    status: Literal["in_progress", "inconclusive", "completed", "cancelled", "failed"]
    observed_facts: list[ObservedFact]
    hypotheses: list[Hypothesis]
    unknowns: list[str]
    recommended_actions: list[Recommendation]
    evidence: list[EvidenceItem]

    @model_validator(mode="after")
    def evidence_references_resolve(self) -> "Finding":
        evidence_ids = {item.id for item in self.evidence}
        for fact in self.observed_facts:
            if not fact.evidence_ids or not set(fact.evidence_ids) <= evidence_ids:
                raise ValueError("observed facts must cite existing evidence")
        for hypothesis in self.hypotheses:
            all_refs = set(
                hypothesis.supporting_evidence_ids + hypothesis.contradicting_evidence_ids
            )
            if not all_refs <= evidence_ids:
                raise ValueError("hypotheses must cite existing evidence")
            if hypothesis.state == "supported" and not hypothesis.supporting_evidence_ids:
                raise ValueError("supported hypotheses require supporting evidence")
            if hypothesis.state == "contradicted" and not hypothesis.contradicting_evidence_ids:
                raise ValueError("contradicted hypotheses require contradicting evidence")
            if hypothesis.state == "insufficient_evidence" and all_refs:
                raise ValueError("insufficient evidence hypotheses cannot cite support")
        for recommendation in self.recommended_actions:
            if not set(recommendation.rationale_evidence_ids) <= evidence_ids:
                raise ValueError("recommendations must cite existing evidence")
        return self
