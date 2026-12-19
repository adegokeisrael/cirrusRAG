from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from cirrus import CirrusPipeline, load_settings
from cirrus.security.auth import PrincipalResolver

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "evaluation" / "datasets" / "acme" / "manifest.yaml"
AS_OF = date(2026, 6, 30)


@pytest.fixture(scope="session")
def settings(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("cirrus")
    return load_settings(
        ROOT / "configs" / "default.yaml",
        overrides={
            "root": str(ROOT),
            "data_dir": str(tmp / "data"),
            "audit": {"path": str(tmp / "audit.jsonl")},
            "llm": {"provider": "extractive"},
            "security": {"auth_mode": "api_key", "principals_file": "configs/principals.yaml"},
        },
    )


@pytest.fixture(scope="session")
def pipeline(settings):
    pipe = CirrusPipeline(settings, persist=False)
    pipe.ingestion.ingest_manifest(MANIFEST)
    return pipe


@pytest.fixture(scope="session")
def users(settings):
    r = PrincipalResolver(settings)
    return {u: r.get(u) for u in ("alex", "dana", "sam", "admin")}


@pytest.fixture
def ask(pipeline, users):
    def _ask(user: str, question: str, as_of=AS_OF, **kw):
        return pipeline.query(question, users[user], as_of=as_of, debug=True, **kw)

    return _ask
