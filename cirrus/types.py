"""Core data model for CIRRUS-RAG.

Everything that flows through the pipeline is a typed, serialisable object so
that decisions can be audited and replayed. The evidence-state representation
X(e, q, u) = (A, T, I, C, P, R) from the research blueprint maps onto
``EvidenceProfile`` (A, T, I, C, P) plus ``Claim``/``Conflict`` (R).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------
# Identity and access
# --------------------------------------------------------------------------

CLASSIFICATION_RANK = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}


class Principal(BaseModel):
    """The requesting identity. Permissions are evaluated against this."""

    user_id: str
    tenant_id: str = "default"
    groups: list[str] = Field(default_factory=list)
    clearance: str = "internal"
    display_name: str | None = None

    @property
    def is_admin(self) -> bool:
        return "cirrus_admin" in self.groups


class AccessFilter(BaseModel):
    """A backend-neutral pre-retrieval filter derived from a Principal.

    Index adapters translate this into native filters (Qdrant payload filter,
    OpenSearch bool query, SQL WHERE) so that unauthorised content never leaves
    the index.
    """

    tenant_id: str
    groups: list[str]
    allowed_classifications: list[str]


# --------------------------------------------------------------------------
# Documents and chunks
# --------------------------------------------------------------------------


class DocumentMetadata(BaseModel):
    document_id: str
    title: str = ""
    source_system: str = "unknown"
    source_uri: str | None = None
    owner: str | None = None
    department: str | None = None
    subject: str | None = None  # default claim subject (e.g. the department a report covers)
    period: str | None = None  # default reporting period (e.g. "2025")
    source_type: str = "unknown"
    approval_status: str = "unknown"
    version: str | None = None
    created_at: date | None = None
    modified_at: date | None = None
    effective_from: date | None = None
    effective_until: date | None = None
    supersedes: list[str] = Field(default_factory=list)
    superseded_by: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    access_scope: list[str] = Field(default_factory=list)
    tenant_id: str = "default"
    classification: str = "internal"
    content_hash: str | None = None
    expected_hash: str | None = None
    verified_source: bool = False
    parse_status: str = "ok"  # ok | partial | failed
    integrity_status: str = "unchecked"  # verified | unchecked | failed
    record_schema: dict[str, str] | None = None
    tags: list[str] = Field(default_factory=list)
    language: str = "en"
    extra: dict[str, Any] = Field(default_factory=dict)


class Chunk(BaseModel):
    chunk_id: str
    document_id: str
    text: str
    position: int = 0
    page: int | None = None
    section: str | None = None
    record: dict[str, Any] | None = None
    content_hash: str | None = None
    metadata: DocumentMetadata


# --------------------------------------------------------------------------
# Query understanding and planning
# --------------------------------------------------------------------------


class Intent(str, Enum):
    FACTUAL = "factual"
    AGGREGATION = "aggregation"
    POLICY = "policy"
    MULTI_HOP = "multi_hop"
    COMPARISON = "comparison"


class Slot(BaseModel):
    """A required information element G(q) that the answer must cover."""

    slot_id: str
    description: str
    sub_query: str
    subject: str | None = None
    metric: str | None = None
    period: str | None = None
    scopes: dict[str, str] = Field(default_factory=dict)


class QueryAnalysis(BaseModel):
    query: str
    intent: Intent
    subjects: list[str] = Field(default_factory=list)
    metrics: list[str] = Field(default_factory=list)
    period: str | None = None
    as_of: date
    scopes: dict[str, str] = Field(default_factory=dict)
    content_terms: list[str] = Field(default_factory=list)
    slots: list[Slot] = Field(default_factory=list)
    ambiguous: bool = False
    ambiguity_reasons: list[str] = Field(default_factory=list)
    clarification_options: list[str] = Field(default_factory=list)


class RetrievalPlan(BaseModel):
    strategies: list[str]
    top_k: int
    max_rounds: int
    rerank: bool
    graph_expansion: bool
    temporal_focus: bool
    decompose: bool
    reasons: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------
# Evidence intelligence
# --------------------------------------------------------------------------


class Claim(BaseModel):
    claim_id: str
    evidence_id: str
    document_id: str
    subject: str | None
    metric: str
    value: float | str
    unit: str | None = None
    period: str | None = None
    scopes: dict[str, str] = Field(default_factory=dict)
    text: str

    def key(self) -> tuple[str, str, str, str]:
        scope_sig = ";".join(f"{k}={v}" for k, v in sorted(self.scopes.items()))
        return (self.subject or "*", self.metric, self.period or "*", scope_sig)


class TemporalStatus(str, Enum):
    CURRENT = "current"
    SUPERSEDED = "superseded"
    EXPIRED = "expired"
    NOT_YET_EFFECTIVE = "not_yet_effective"
    UNKNOWN = "unknown"


class EvidenceProfile(BaseModel):
    authority: float = 0.0
    temporal: float = 0.0
    temporal_status: TemporalStatus = TemporalStatus.UNKNOWN
    integrity: float = 0.0
    relevance: float = 0.0
    consistency: float = 1.0
    permitted: bool = False
    suitability: float = 0.0
    excluded: bool = False
    exclusion_reasons: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    evidence_id: str
    chunk: Chunk
    scores: dict[str, float] = Field(default_factory=dict)
    retrieved_by: list[str] = Field(default_factory=list)
    round: int = 0
    sub_query: str | None = None
    rank: int = 0
    profile: EvidenceProfile = Field(default_factory=EvidenceProfile)
    claims: list[Claim] = Field(default_factory=list)

    @property
    def document_id(self) -> str:
        return self.chunk.document_id


class Conflict(BaseModel):
    conflict_id: str
    key: tuple[str, str, str, str]
    claim_ids: list[str]
    values: list[float | str]
    status: str  # resolved | unresolved
    winner_claim_id: str | None = None
    resolution_rule: str | None = None
    explanation: str = ""


# --------------------------------------------------------------------------
# Decisions and answers
# --------------------------------------------------------------------------


class Action(str, Enum):
    ANSWER = "ANSWER"
    RETRIEVE_MORE = "RETRIEVE_MORE"
    CLARIFY = "CLARIFY"
    ABSTAIN = "ABSTAIN"


class SlotStatus(BaseModel):
    slot_id: str
    supported: bool
    strength: str = "none"  # strong | weak | none
    claim_id: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    conflict_id: str | None = None
    note: str | None = None


class DecisionRecord(BaseModel):
    round: int
    action: Action
    answer_mode: str = "complete"  # complete | partial
    reason_codes: list[str] = Field(default_factory=list)
    coverage: float = 0.0
    slot_status: list[SlotStatus] = Field(default_factory=list)
    unresolved_conflicts: list[str] = Field(default_factory=list)
    retrieval_budget_remaining: int = 0
    next_queries: list[str] = Field(default_factory=list)
    clarification_options: list[str] = Field(default_factory=list)


class Citation(BaseModel):
    evidence_id: str
    document_id: str
    title: str
    version: str | None = None
    source_system: str
    effective_from: date | None = None
    effective_until: date | None = None
    page: int | None = None
    section: str | None = None
    snippet: str


class AnswerClaim(BaseModel):
    text: str
    evidence_ids: list[str] = Field(default_factory=list)
    kind: str = "fact"  # fact | inference | calculation
    supported: bool | None = None
    verification_note: str | None = None


class VerificationReport(BaseModel):
    checked: bool = False
    supported_claims: int = 0
    unsupported_claims: int = 0
    removed_citations: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    passed: bool = True


class Usage(BaseModel):
    retrieval_rounds: int = 0
    retrieval_calls: int = 0
    retrieved_items: int = 0
    evidence_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost: float = 0.0
    latency_ms: float = 0.0


class CirrusResponse(BaseModel):
    query_id: str
    query: str
    decision: Action
    answer_mode: str = "complete"
    answer: str
    claims: list[AnswerClaim] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    disclosures: list[str] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)
    coverage: float = 0.0
    missing: list[str] = Field(default_factory=list)
    conflicts: list[Conflict] = Field(default_factory=list)
    clarification_options: list[str] = Field(default_factory=list)
    verification: VerificationReport = Field(default_factory=VerificationReport)
    decision_trace: list[DecisionRecord] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)
    system: str = "cirrus"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Populated only for evaluation runs; never returned by the API.
    debug: dict[str, Any] | None = None
