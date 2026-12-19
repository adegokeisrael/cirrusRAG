import numpy as np
import pytest

from cirrus.indexing.store import SQLStore
from cirrus.security.acl import PermissionPolicy
from cirrus.types import Chunk, DocumentMetadata, Principal


def _chunk(doc, scope, text="hello world"):
    meta = DocumentMetadata(document_id=doc, tenant_id="acme", access_scope=scope)
    return meta, Chunk(chunk_id=f"{doc}::c0000", document_id=doc, text=text, metadata=meta)


def test_sql_store_sqlite(tmp_path):
    st = SQLStore(f"sqlite:///{tmp_path / 'x.db'}")
    meta, ch = _chunk("D1", ["a"])
    st.put_document(meta)
    st.put_chunks([ch])
    assert st.get_document("D1").access_scope == ["a"]
    assert st.get_chunks(["D1::c0000"])[0].text == "hello world"
    st.delete_document("D1")
    assert st.get_document("D1") is None and st.all_chunks() == []


def test_qdrant_adapter_enforces_access_filter():
    pytest.importorskip("qdrant_client")
    from cirrus.config import QdrantConfig
    from cirrus.indexing.qdrant_index import QdrantVectorIndex

    idx = QdrantVectorIndex(QdrantConfig(location=":memory:", collection="t"), dim=4)
    _, a = _chunk("A", ["finance"])
    _, b = _chunk("B", ["hr"])
    idx.add([a, b], np.array([[1, 0, 0, 0], [1, 0, 0, 0]], dtype=np.float32))
    flt = PermissionPolicy().access_filter(Principal(user_id="u", tenant_id="acme", groups=["finance"]))
    hits = idx.search(np.array([1, 0, 0, 0], dtype=np.float32), flt, 5)
    assert [h[0] for h in hits] == ["A::c0000"]
    idx.delete_documents({"A"})
    assert idx.search(np.array([1, 0, 0, 0], dtype=np.float32), flt, 5) == []
