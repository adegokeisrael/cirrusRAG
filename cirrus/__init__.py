"""CIRRUS-RAG: Conflict-aware, Integrity- and Recency-sensitive Retrieval
with Uncertainty-aware Synthesis.

Quick start::

    from cirrus import CirrusPipeline, Principal, load_settings

    pipe = CirrusPipeline(load_settings())
    pipe.ingestion.ingest_manifest("evaluation/datasets/acme/manifest.yaml")
    res = pipe.query("How many days of annual leave do employees get?",
                     Principal(user_id="alex", tenant_id="acme", groups=["all_staff"]))
    print(res.decision, res.answer)
"""

from cirrus.config import Settings, load_settings
from cirrus.pipeline import CirrusPipeline
from cirrus.types import Action, CirrusResponse, DocumentMetadata, Principal

__version__ = "0.1.0"

__all__ = ["Action", "CirrusPipeline", "CirrusResponse", "DocumentMetadata", "Principal", "Settings", "__version__", "load_settings"]
