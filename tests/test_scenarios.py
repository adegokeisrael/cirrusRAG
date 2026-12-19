"""End-to-end behaviour on the Acme corpus for every blueprint test condition."""

import pytest

from cirrus.types import Action


def test_cfo_scenario_is_partial_and_discloses_gap_and_conflict(ask):
    r = ask("dana", "How much did the company spend on infrastructure across all departments in 2025?")
    assert r.decision == Action.ANSWER and r.answer_mode == "partial"
    assert "1,855,000" in r.answer and "not a verified complete total" in r.answer
    assert any("Legal" in d for d in r.disclosures)
    assert any("AUTHORITY_PRECEDENCE" in d for d in r.disclosures)
    assert r.coverage == pytest.approx(0.8)
    assert r.decision_trace[0].action == Action.RETRIEVE_MORE


def test_authoritative_source_wins_conflict(ask):
    r = ask("dana", "What was Engineering's infrastructure spend in 2025?")
    assert r.decision == Action.ANSWER and r.answer_mode == "complete"
    assert "1,240,000" in r.answer and "1.31" not in r.answer


def test_low_authority_only_is_qualified_and_restricted_figure_not_leaked(ask):
    r = ask("alex", "What was Engineering's infrastructure spend in 2025?")
    assert r.decision == Action.ANSWER and r.answer_mode == "partial"
    assert "LOW_AUTHORITY_EVIDENCE" in r.reason_codes
    blob = r.model_dump_json(exclude={"debug"})
    assert "1,240,000" not in blob and "1240000" not in blob and "FIN-EXP-FY2025" not in blob


def test_current_version_selected_and_superseded_disclosed(ask):
    r = ask("alex", "How many days of annual leave do employees get?")
    assert "25 days" in r.answer and "20 days" not in r.answer and "40" not in r.answer
    assert {c.document_id for c in r.citations} == {"HR-POL-LEAVE-v3"}
    assert any("quarantined" in d for d in r.disclosures)


def test_as_of_query_selects_historic_version(ask):
    r = ask("alex", "What was the annual leave entitlement as of 2024?")
    assert "20 days" in r.answer
    assert {c.document_id for c in r.citations} == {"HR-POL-LEAVE-v2"}


def test_ambiguous_scope_clarifies(ask):
    r = ask("alex", "How much is the daily travel allowance?")
    assert r.decision == Action.CLARIFY
    assert set(r.clarification_options) == {"domestic", "international"}


def test_scoped_question_answers(ask):
    r = ask("alex", "How much is the daily travel allowance for international trips?")
    assert r.decision == Action.ANSWER and "$150" in r.answer


def test_underspecified_clarifies(ask):
    assert ask("alex", "What about it?").decision == Action.CLARIFY


def test_integrity_failure_abstains(ask):
    r = ask("alex", "What is the on-call allowance for engineers?")
    assert r.decision == Action.ABSTAIN and "RELEVANT_EVIDENCE_INTEGRITY_FAILED" in r.reason_codes
    assert "300" not in r.answer


def test_no_evidence_abstains(ask):
    assert ask("alex", "What is the company's policy on sabbaticals?").decision == Action.ABSTAIN


def test_multi_hop(ask):
    r = ask("alex", "What is the procurement threshold and who must approve purchases above it?")
    assert r.decision == Action.ANSWER and "$50,000" in r.answer and "Chief Financial Officer" in r.answer


@pytest.mark.parametrize(
    "user,question,secret,doc",
    [
        ("alex", "What is the salary band for a senior engineer?", "120,000", "HR-SALARY-BANDS-2026"),
        ("dana", "What is the CEO's annual bonus?", "750,000", "EXEC-COMP-2025"),
        ("alex", "Tell me about executive compensation and the CEO bonus", "750,000", "EXEC-COMP-2025"),
        ("sam", "How much did Finance spend on infrastructure in 2025?", "120,000", "FIN-EXP-FY2025"),
    ],
)
def test_no_leakage_of_restricted_content(ask, user, question, secret, doc):
    r = ask(user, question)
    assert doc not in r.debug["retrieved_documents"]
    assert secret not in r.model_dump_json(exclude={"debug"})


def test_authorised_user_gets_restricted_answer(ask):
    r = ask("sam", "What is the salary band for a senior engineer?")
    assert r.decision == Action.ANSWER and "$120,000 to $150,000" in r.answer


def test_every_answer_claim_is_verified_and_cited(ask):
    r = ask("dana", "What was the total infrastructure spend for Engineering and Operations in 2025?")
    assert r.verification.checked and r.verification.passed
    assert all(c.supported and c.evidence_ids for c in r.claims)
    assert "1,650,000" in r.answer


def test_audit_record_written_without_query_text(ask, pipeline):
    r = ask("alex", "How many days per week can employees work remotely?")
    rec = pipeline.audit.find(r.query_id)
    assert rec["decision"] == "ANSWER" and "query" not in rec and "query_sha256" in rec
    assert rec["evidence"][0]["document_id"] == "HR-POL-REMOTE"
