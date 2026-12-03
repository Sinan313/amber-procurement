"""Shared data formats. Agents hand these to each other and to Amber."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Citation(BaseModel):
    document: str
    page: int
    line: int
    quote: str


class RunStats(BaseModel):
    model: str = ""
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    estimated_cost_usd: float = 0.0


class ScopeItem(BaseModel):
    id: str
    description: str
    required: bool = True


# ---------- What the model is asked to return (untrusted until verified) ----------

class RawScopeLine(BaseModel):
    scope_id: str
    status: Literal["included", "excluded", "unclear", "not_found"]
    quote: str | None = None
    adder_price: float | None = None
    adder_quote: str | None = None
    confidence: float = Field(ge=0, le=1)


class RawCondition(BaseModel):
    summary: str
    quote: str


class RawBid(BaseModel):
    bidder: str
    bidder_quote: str
    currency: str | None = None
    base_price: float | None = None
    base_price_quote: str | None = None
    scope: list[RawScopeLine]
    conditions: list[RawCondition]


class RawRequirement(BaseModel):
    id: str
    text: str
    quote: str
    operator: Literal[">=", "<=", "=="] | None = None
    value: float | None = None
    unit: str | None = None


class RawRequirements(BaseModel):
    requirements: list[RawRequirement]


class RawFinding(BaseModel):
    requirement_id: str
    status: Literal["complies", "deviates", "missing", "unclear"]
    quote: str | None = None
    value: float | None = None
    unit: str | None = None
    explanation: str
    confidence: float = Field(ge=0, le=1)


class RawFindings(BaseModel):
    findings: list[RawFinding]


# ---------- Verified agent outputs ----------

class ScopeResult(BaseModel):
    scope_id: str
    description: str
    required: bool
    status: Literal["included", "excluded", "unclear", "not_found"]
    evidence: Citation | None = None
    adder_price: float | None = None
    adder_evidence: Citation | None = None
    adder_source: Literal["bid", "user"] | None = None
    confidence: float
    review_reasons: list[str] = []


class Condition(BaseModel):
    summary: str
    evidence: Citation


class LeveledBid(BaseModel):
    file: str
    bidder: str
    bidder_evidence: Citation | None
    currency: str | None
    base_price: float | None
    base_price_evidence: Citation | None
    leveled_total: float | None = Field(description="Base price plus known adders")
    total_is_complete: bool
    scope: list[ScopeResult]
    conditions: list[Condition]
    review_reasons: list[str]
    confidence: float


class BidLevelingResult(BaseModel):
    agent: str = "bid_leveling"
    status: Literal["ready_for_approval", "needs_human_review"]
    recommended_bidder: str | None
    recommendation_reason: str
    bids: list[LeveledBid]
    questions_for_vendors: list[str]
    confidence: float
    run: RunStats


class Finding(BaseModel):
    requirement_id: str
    requirement: str
    status: Literal["complies", "deviates", "missing", "unclear"]
    spec_evidence: Citation | None
    submittal_evidence: Citation | None
    explanation: str
    confidence: float
    needs_human: bool
    review_reasons: list[str] = []


class ComplianceResult(BaseModel):
    agent: str = "spec_compliance"
    spec: str
    submittal: str
    status: Literal["compliant", "non_compliant", "needs_human_review"]
    findings: list[Finding]
    uncovered_spec_lines: list[Citation] = Field(
        description="Mandatory-sounding spec lines that no requirement quotes"
    )
    confidence: float
    run: RunStats
