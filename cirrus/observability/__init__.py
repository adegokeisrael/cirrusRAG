"""Tracing, audit logging and cost accounting.

* ``Tracer`` records timed spans for each pipeline stage. If OpenTelemetry is
  installed and enabled, spans are also exported through it.
* ``AuditLogger`` writes one JSON line per query with the decision path,
  evidence references, model/index/policy versions, latency and cost. By
  default it stores evidence *identifiers*, not content, and a hash of the
  query instead of its text, to avoid retaining sensitive data.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cirrus.config import Settings

log = logging.getLogger("cirrus")


@dataclass
class Span:
    name: str
    start: float
    end: float = 0.0
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def ms(self) -> float:
        return (self.end - self.start) * 1000


class Tracer:
    def __init__(self, settings: Settings):
        self._otel = None
        if settings.observability.otel:
            try:
                from opentelemetry import trace

                self._otel = trace.get_tracer(settings.observability.service_name)
            except ImportError:
                log.warning("OpenTelemetry requested but not installed; pip install 'cirrus-rag[otel]'")

    @contextmanager
    def span(self, spans: list[Span], name: str, **attrs: Any):
        s = Span(name, time.perf_counter(), attributes=dict(attrs))
        if self._otel is not None:
            with self._otel.start_as_current_span(name) as otel_span:
                for k, v in attrs.items():
                    otel_span.set_attribute(k, v if isinstance(v, (str, int, float, bool)) else str(v))
                try:
                    yield s
                finally:
                    s.end = time.perf_counter()
        else:
            try:
                yield s
            finally:
                s.end = time.perf_counter()


class AuditLogger:
    def __init__(self, settings: Settings):
        self.enabled = settings.audit.enabled
        self.store_text = settings.audit.store_query_text
        self.path: Path = settings.path(settings.audit.path)
        self._lock = threading.Lock()

    def record(self, entry: dict[str, Any]) -> None:
        if not self.enabled:
            return
        if not self.store_text and "query" in entry:
            q = entry.pop("query")
            entry["query_sha256"] = hashlib.sha256(q.encode()).hexdigest()
        line = json.dumps(entry, default=str, ensure_ascii=False)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    def find(self, query_id: str) -> dict[str, Any] | None:
        if not self.path.exists():
            return None
        with self.path.open(encoding="utf-8") as fh:
            for line in fh:
                if f'"{query_id}"' in line:
                    rec = json.loads(line)
                    if rec.get("query_id") == query_id:
                        return rec
        return None


def estimate_cost(settings: Settings, prompt_tokens: int, completion_tokens: int) -> float:
    llm = settings.llm
    return round(prompt_tokens / 1000 * llm.cost_per_1k_prompt + completion_tokens / 1000 * llm.cost_per_1k_completion, 6)


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
