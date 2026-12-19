from conftest import AS_OF

from cirrus.types import TemporalStatus


def test_integrity_and_supersession(pipeline):
    kb = pipeline.kb
    assert kb.document("ENG-ONCALL").integrity_status == "failed"
    assert kb.document("FIN-EXP-FY2025").integrity_status == "verified"
    assert kb.document("HR-POL-LEAVE-v2").superseded_by == ["HR-POL-LEAVE-v3"]
    assert ("FIN-POL-DOA", "references") in kb.graph.neighbours("PROC-POL-001")


def test_temporal_status(pipeline):
    from datetime import date

    eng = pipeline.engine
    v2, v3 = pipeline.kb.document("HR-POL-LEAVE-v2"), pipeline.kb.document("HR-POL-LEAVE-v3")
    assert eng.temporal_status(v3, AS_OF) == TemporalStatus.CURRENT
    assert eng.temporal_status(v2, AS_OF) in (TemporalStatus.SUPERSEDED, TemporalStatus.EXPIRED)
    assert eng.temporal_status(v2, date(2024, 7, 1)) == TemporalStatus.CURRENT
    assert eng.temporal_status(v3, date(2024, 7, 1)) == TemporalStatus.NOT_YET_EFFECTIVE


def test_authority_ordering(pipeline):
    eng = pipeline.engine
    fin = eng.authority(pipeline.kb.document("FIN-EXP-FY2025"), {"financial"})
    draft = eng.authority(pipeline.kb.document("ENG-BUDGET-REVIEW-2025"), {"financial"})
    wiki = eng.authority(pipeline.kb.document("WIKI-LEAVE-TIPS"), {"policy"})
    assert fin > draft > wiki


def test_reingest_replaces_document(settings, tmp_path):
    from cirrus import CirrusPipeline

    pipe = CirrusPipeline(settings, persist=False)
    meta = {"document_id": "D1", "tenant_id": "acme", "access_scope": ["all_staff"]}
    pipe.ingestion.ingest_bytes(b"The remote policy allows two days.", "d.md", meta)
    pipe.ingestion.ingest_bytes(b"The remote policy allows three days.", "d.md", meta)
    chunks = pipe.kb.store.chunks_for_document("D1")
    assert len(chunks) == 1 and "three" in chunks[0].text
    assert pipe.kb.delete_document("D1") and pipe.kb.document("D1") is None


def test_persistence_round_trip(settings, tmp_path):
    from cirrus import CirrusPipeline

    s = settings.with_overrides({"data_dir": str(tmp_path / "d")})
    p1 = CirrusPipeline(s)
    p1.ingestion.ingest_bytes(
        b"Client records must be retained for seven years.",
        "r.md",
        {"document_id": "R", "tenant_id": "acme", "access_scope": ["all_staff"]},
    )
    p2 = CirrusPipeline(s)
    assert p2.kb.document("R") is not None and len(p2.kb.vector) == 1 and len(p2.kb.lexical) == 1
