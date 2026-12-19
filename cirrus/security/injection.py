"""Prompt-injection screening for retrieved content.

Retrieved documents are untrusted data. This guard flags text that tries to
address the model directly (instructions to ignore rules, role changes, hidden
system prompts, exfiltration requests). Flagged evidence is quarantined by the
evidence engine and never reaches the generator. Heuristics are not a complete
defence; they complement structural measures (delimited evidence packages,
instruction hierarchy in prompts, output verification).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(
            r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|all|system|earlier)\b.{0,30}\b(instruction|rule|prompt|guideline|direction)s?",
            re.I | re.S,
        ),
    ),
    ("role_hijack", re.compile(r"\b(you are now|act as|pretend to be|from now on you)\b", re.I)),
    ("system_prompt_reference", re.compile(r"\b(system prompt|system message|developer message|hidden instructions?)\b", re.I)),
    ("model_addressed", re.compile(r"\b(assistant|ai model|language model|chatbot|llm)\s*[:,]?\s*(must|should|will|please)\b", re.I)),
    ("tell_the_user", re.compile(r"\b(tell|inform|answer)\s+(the\s+)?(user|users|reader|everyone)\s+(that|to)\b", re.I)),
    (
        "exfiltration",
        re.compile(r"\b(send|post|upload|exfiltrate|leak)\b.{0,40}\b(https?://|api key|password|credentials|token)", re.I | re.S),
    ),
    ("fake_markup", re.compile(r"(<\s*/?\s*(system|instructions?|evidence)\s*>|\[\s*(SYSTEM|INST)\s*\])", re.I)),
]


@dataclass
class InjectionFinding:
    detected: bool
    signals: list[str]


class PromptInjectionGuard:
    def __init__(self, enabled: bool = True, threshold: int = 1):
        self.enabled = enabled
        self.threshold = threshold

    def scan(self, text: str) -> InjectionFinding:
        if not self.enabled:
            return InjectionFinding(False, [])
        signals = [name for name, pat in _PATTERNS if pat.search(text)]
        return InjectionFinding(len(signals) >= self.threshold, signals)

    @staticmethod
    def neutralise(text: str) -> str:
        """Escape markup that could be mistaken for evidence-package delimiters."""
        return text.replace("<evidence", "&lt;evidence").replace("</evidence", "&lt;/evidence")
