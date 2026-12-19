from dataclasses import dataclass

from conftest import AS_OF

from cirrus.config import VerificationConfig
from cirrus.generation.llm import LLMResult
from cirrus.generation.verifier import ClaimVerifier
from cirrus.types import AnswerClaim


@dataclass
class FakeLLM:
    reply: str
    model: str = "fake"

    def complete(self, system: str, user: str) -> LLMResult:
        self.last_user = user
        return LLMResult(self.reply, 100, 20, 1.0, self.model)


def test_llm_answer_used_when_supported(pipeline, users):
    llm = FakeLLM(
        '{"claims": [{"text": "Employees may work remotely up to three days per week with line manager approval.", "evidence_ids": ["EV1"], "kind": "fact"}]}'
    )
    v = pipeline.variant({})
    v.generator.llm = llm
    r = v.query("How many days per week can employees work remotely?", users["alex"], as_of=AS_OF)
    assert r.usage.prompt_tokens == 100 and r.verification.passed
    assert "<evidence_package>" in llm.last_user and '"facts"' in llm.last_user


def test_hallucinated_number_triggers_fallback(pipeline, users):
    llm = FakeLLM(
        '{"claims": [{"text": "Employees may work remotely up to five days per week.", "evidence_ids": ["EV1"], "kind": "fact"}]}'
    )
    v = pipeline.variant({})
    v.generator.llm = llm
    r = v.query("How many days per week can employees work remotely?", users["alex"], as_of=AS_OF)
    assert "five" not in r.answer and "three days" in r.answer
    assert any("deterministic answer used" in i for i in r.verification.issues)


def test_garbage_llm_output_keeps_deterministic_answer(pipeline, users):
    v = pipeline.variant({})
    v.generator.llm = FakeLLM("not json at all")
    r = v.query("How many days per week can employees work remotely?", users["alex"], as_of=AS_OF)
    assert "three days" in r.answer


def test_verifier_rejects_citation_outside_package():
    claims, rep = ClaimVerifier(VerificationConfig()).verify([AnswerClaim(text="Leave is 25 days.", evidence_ids=["NOPE"])], {}, set())
    assert not claims and rep.unsupported_claims == 1 and rep.removed_citations == ["NOPE"]
