"""Small, dependency-free text utilities shared across modules."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date

STOPWORDS = frozenset(
    """a about above after again against all am an and any are as at be because been before being
    below between both but by can could did do does doing down during each few for from further had
    has have having he her here hers herself him himself his how i if in into is it its itself just
    me more most my myself no nor not now of off on once only or other our ours ourselves out over
    own same she should so some such than that the their theirs them themselves then there these
    they this those through to too under until up very was we were what when where which while who
    whom why will with would you your yours yourself yourselves much many may might must shall per
    get gets got tell say said does also please us company's""".split()
)

_WORD = re.compile(r"[a-z0-9]+")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])|\n{2,}|\n(?=[-*#|] )")


def stem(word: str) -> str:
    """A deliberately light stemmer: enough to match plurals and simple tenses."""
    w = word
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 5 and w.endswith("ing"):
        w = w[:-3]
    elif len(w) > 4 and w.endswith("ed"):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("es") and not w.endswith("ses"):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    if len(w) > 4 and w.endswith("e"):
        w = w[:-1]
    return w


def tokenize(text: str, *, keep_stopwords: bool = False) -> list[str]:
    toks = _WORD.findall(text.lower().replace("'s ", " "))
    if not keep_stopwords:
        toks = [t for t in toks if t not in STOPWORDS]
    return [stem(t) for t in toks]


def content_terms(text: str) -> list[str]:
    seen: list[str] = []
    for t in tokenize(text):
        if t not in seen and not t.isdigit():
            seen.append(t)
    return seen


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in _SENT_SPLIT.split(text) if p and p.strip()]
    return parts


def normalise_whitespace(text: str) -> str:
    return re.sub(r"[ \t]+", " ", re.sub(r"\r\n?", "\n", text)).strip()


def sha256(text: str) -> str:
    return hashlib.sha256(normalise_whitespace(text).encode("utf-8")).hexdigest()


def estimate_tokens(text: str) -> int:
    """Rough token estimate (about four characters per token)."""
    return max(1, len(text) // 4) if text else 0


# --------------------------------------------------------------------------
# Quantities
# --------------------------------------------------------------------------

_WORD_NUMBERS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "ninety": 90,
    "hundred": 100,
}
_CURRENCY = {"$": "USD", "£": "GBP", "€": "EUR", "₦": "NGN", "usd": "USD", "gbp": "GBP", "eur": "EUR", "ngn": "NGN"}
_MULT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}
_UNIT_NORMAL = {
    "day": "days",
    "days": "days",
    "week": "weeks",
    "weeks": "weeks",
    "year": "years",
    "years": "years",
    "month": "months",
    "months": "months",
    "hour": "hours",
    "hours": "hours",
    "character": "characters",
    "characters": "characters",
    "%": "percent",
    "per cent": "percent",
    "percent": "percent",
}
_QTY = re.compile(
    r"(?P<cur>USD|GBP|EUR|NGN|\$|£|€|₦)?\s?"
    r"(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|"
    r"\b(?:" + "|".join(sorted(_WORD_NUMBERS, key=len, reverse=True)) + r")\b)"
    r"(?:\s*(?P<mult>thousand|million|billion|bn|k|m)\b)?"
    r"(?:\s*(?P<cur2>USD|GBP|EUR|NGN)\b)?"
    r"(?:\s*(?P<unit>days?|weeks?|years?|months?|hours?|characters?|%|per cent|percent)\b)?",
    re.IGNORECASE,
)
_YEAR = re.compile(r"\b(?:FY\s?)?((?:19|20)\d{2})\b", re.IGNORECASE)


@dataclass
class Quantity:
    value: float
    unit: str | None
    start: int
    end: int
    raw: str


def parse_number(raw: str) -> float | None:
    raw = raw.strip().lower()
    if raw in _WORD_NUMBERS:
        return float(_WORD_NUMBERS[raw])
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        return None


def extract_quantities(text: str) -> list[Quantity]:
    out: list[Quantity] = []
    for m in _QTY.finditer(text):
        num = parse_number(m.group("num"))
        if num is None:
            continue
        cur = m.group("cur") or m.group("cur2")
        mult = m.group("mult")
        unit = m.group("unit")
        raw_num = m.group("num")
        is_year = not cur and not mult and not unit and re.fullmatch(r"(19|20)\d{2}", raw_num or "") is not None
        preceded_by_fy = text[max(0, m.start() - 3) : m.start()].strip().upper().endswith("FY")
        if is_year or preceded_by_fy:
            continue
        if mult:
            num *= _MULT[mult.lower()]
        unit_norm = None
        if cur:
            unit_norm = _CURRENCY.get(cur.lower(), cur.upper())
        elif unit:
            unit_norm = _UNIT_NORMAL.get(unit.lower(), unit.lower())
        out.append(Quantity(num, unit_norm, m.start(), m.end(), m.group(0).strip()))
    return out


def extract_years(text: str) -> list[str]:
    return [m.group(1) for m in _YEAR.finditer(text)]


def parse_date(value: object) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            from datetime import datetime

            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    if re.fullmatch(r"\d{4}", s):
        return date(int(s), 1, 1)
    return None


def format_value(value: float | str, unit: str | None) -> str:
    if isinstance(value, str):
        return f"{value} {unit}".strip() if unit else value
    num = f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"
    if unit in {"USD", "GBP", "EUR", "NGN"}:
        return f"{unit} {num}"
    return f"{num} {unit}".strip() if unit else num


def numbers_in(text: str) -> set[float]:
    """All numeric values mentioned in a text (normalised), excluding years."""
    return {q.value for q in extract_quantities(text)}
