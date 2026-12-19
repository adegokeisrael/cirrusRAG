"""Configuration loading.

Configuration lives in YAML. String values may reference environment variables
with ``${VAR}`` or ``${VAR:-default}`` so that secrets never need to be written
into files. ``CIRRUS_CONFIG`` selects the file; ``CIRRUS_ROOT`` (optional)
anchors relative paths.
"""

from __future__ import annotations

import copy
import os
import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def _interpolate(value: Any) -> Any:
    if isinstance(value, str):

        def repl(m: re.Match[str]) -> str:
            return os.environ.get(m.group(1), m.group(2) if m.group(2) is not None else "")

        return _ENV_PATTERN.sub(repl, value)
    if isinstance(value, dict):
        return {k: _interpolate(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_interpolate(v) for v in value]
    return value


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


class StorageConfig(BaseModel):
    backend: Literal["local", "sql"] = "local"
    sql_url: str = "sqlite:///data/cirrus.db"


class QdrantConfig(BaseModel):
    url: str | None = "http://localhost:6333"
    api_key: str | None = None
    collection: str = "cirrus_chunks"
    location: str | None = None  # ":memory:" for tests


class OpenSearchConfig(BaseModel):
    hosts: list[str] = Field(default_factory=lambda: ["http://localhost:9200"])
    index: str = "cirrus_chunks"
    username: str | None = None
    password: str | None = None
    verify_certs: bool = True


class IndexConfig(BaseModel):
    vector: Literal["memory", "qdrant"] = "memory"
    lexical: Literal["memory", "opensearch"] = "memory"
    qdrant: QdrantConfig = Field(default_factory=QdrantConfig)
    opensearch: OpenSearchConfig = Field(default_factory=OpenSearchConfig)


class EmbeddingConfig(BaseModel):
    provider: Literal["hashing", "sentence_transformers", "openai"] = "hashing"
    model: str = "BAAI/bge-m3"
    dim: int = 768
    base_url: str | None = None
    api_key: str | None = None
    batch_size: int = 32


class RerankerConfig(BaseModel):
    provider: Literal["none", "lexical", "cross_encoder"] = "lexical"
    model: str = "BAAI/bge-reranker-v2-m3"


class LLMConfig(BaseModel):
    provider: Literal["extractive", "openai", "anthropic", "ollama"] = "extractive"
    model: str = "gpt-4o-mini"
    base_url: str | None = None
    api_key: str | None = None
    temperature: float = 0.0
    max_tokens: int = 800
    timeout_s: float = 60.0
    cost_per_1k_prompt: float = 0.0
    cost_per_1k_completion: float = 0.0
    use_for_query_analysis: bool = False


class ChunkingConfig(BaseModel):
    max_words: int = 180
    overlap_sentences: int = 1


class RetrievalConfig(BaseModel):
    top_k: int = 8
    rrf_k: int = 60
    strategies: list[str] = Field(default_factory=lambda: ["vector", "lexical"])
    rerank: bool = True
    graph_expansion: bool = True
    graph_hops: int = 1
    max_rounds: int = 3
    candidate_multiplier: int = 3


class ModulesConfig(BaseModel):
    """Feature switches. Used for ablation studies and baselines."""

    adaptive: bool = True
    temporal: bool = True
    authority: bool = True
    integrity: bool = True
    conflict: bool = True
    sufficiency: bool = True
    verification: bool = True
    injection_guard: bool = True
    dedupe: bool = True


class SufficiencyConfig(BaseModel):
    mode: Literal["cirrus", "always_answer", "naive_iterative"] = "cirrus"
    complete_threshold: float = 1.0
    partial_threshold: float = 0.5
    min_authority: float = 0.5
    min_relevance: float = 0.45
    on_unresolved_conflict: Literal["disclose", "abstain"] = "disclose"


class ScoringConfig(BaseModel):
    weights: dict[str, float] = Field(
        default_factory=lambda: {
            "authority": 0.25,
            "temporal": 0.2,
            "integrity": 0.15,
            "relevance": 0.3,
            "consistency": 0.1,
        }
    )
    min_suitability: float = 0.3


class ConflictConfig(BaseModel):
    numeric_tolerance: float = 0.005
    authority_margin: float = 0.15


class GenerationConfig(BaseModel):
    mode: Literal["cirrus", "naive"] = "cirrus"
    max_evidence: int = 8
    max_snippet_chars: int = 400


class VerificationConfig(BaseModel):
    min_support_overlap: float = 0.5
    action_on_failure: Literal["fallback", "flag"] = "fallback"


class SecurityConfig(BaseModel):
    auth_mode: Literal["api_key", "trusted_headers", "dev"] = "api_key"
    principals_file: str = "configs/principals.yaml"
    trusted_header_secret: str | None = None
    allow_debug: bool = False


class AuditConfig(BaseModel):
    enabled: bool = True
    path: str = "data/audit/audit.jsonl"
    store_query_text: bool = False


class ObservabilityConfig(BaseModel):
    otel: bool = False
    service_name: str = "cirrus-rag"
    log_level: str = "INFO"


class Settings(BaseModel):
    system_name: str = "cirrus"
    root: str = "."
    data_dir: str = "data"
    domain_file: str = "configs/domain.yaml"
    governance_file: str = "configs/governance.yaml"
    storage: StorageConfig = Field(default_factory=StorageConfig)
    indexes: IndexConfig = Field(default_factory=IndexConfig)
    embeddings: EmbeddingConfig = Field(default_factory=EmbeddingConfig)
    reranker: RerankerConfig = Field(default_factory=RerankerConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)
    modules: ModulesConfig = Field(default_factory=ModulesConfig)
    sufficiency: SufficiencyConfig = Field(default_factory=SufficiencyConfig)
    scoring: ScoringConfig = Field(default_factory=ScoringConfig)
    conflicts: ConflictConfig = Field(default_factory=ConflictConfig)
    generation: GenerationConfig = Field(default_factory=GenerationConfig)
    verification: VerificationConfig = Field(default_factory=VerificationConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    audit: AuditConfig = Field(default_factory=AuditConfig)
    observability: ObservabilityConfig = Field(default_factory=ObservabilityConfig)

    def path(self, p: str) -> Path:
        """Resolve a configured path relative to the project root."""
        pp = Path(p)
        return pp if pp.is_absolute() else Path(self.root) / pp

    def with_overrides(self, overrides: dict[str, Any]) -> Settings:
        return Settings.model_validate(deep_merge(self.model_dump(), overrides))


def _find_root(start: Path) -> Path:
    for parent in [start, *start.parents]:
        if (parent / "configs").is_dir() and (parent / "cirrus").is_dir():
            return parent
    return start


def _load_raw(cfg_path: Path, depth: int = 0) -> dict[str, Any]:
    """Load a YAML file, following an optional ``extends:`` chain."""
    if depth > 8:
        raise ValueError("Configuration 'extends' chain is too deep")
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    base = raw.pop("extends", None)
    if base:
        raw = deep_merge(_load_raw((cfg_path.parent / base).resolve(), depth + 1), raw)
    return raw


def load_settings(path: str | os.PathLike[str] | None = None, overrides: dict[str, Any] | None = None) -> Settings:
    """Load settings from YAML (``CIRRUS_CONFIG`` or ``configs/default.yaml``)."""
    root = Path(os.environ.get("CIRRUS_ROOT") or _find_root(Path.cwd()))
    cfg_path = Path(path or os.environ.get("CIRRUS_CONFIG") or root / "configs" / "default.yaml")
    if not cfg_path.is_absolute() and not cfg_path.exists():
        cfg_path = root / cfg_path
    raw = _load_raw(cfg_path) if cfg_path.exists() else {}
    raw = _interpolate(raw)
    raw.setdefault("root", str(root))
    if overrides:
        raw = deep_merge(raw, overrides)
    return Settings.model_validate(raw)


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return _interpolate(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
