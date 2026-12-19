"""FastAPI service.

Endpoints
---------
GET    /health                     liveness (no auth)
GET    /v1/me                      the resolved principal
POST   /v1/query                   ask a question
GET    /v1/documents               documents the caller may access
POST   /v1/ingest                  upload a document with metadata (admin)
DELETE /v1/documents/{id}          remove a document (admin)
GET    /v1/audit/{query_id}        audit record (admin)
GET    /v1/stats                   index statistics (admin)
GET    /                           demo UI
"""

from __future__ import annotations

import json
import logging
import os
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from cirrus import __version__
from cirrus.config import Settings, load_settings
from cirrus.observability import configure_logging
from cirrus.pipeline import CirrusPipeline
from cirrus.security.auth import AuthError, PrincipalResolver
from cirrus.types import CirrusResponse, Principal

log = logging.getLogger("cirrus.api")
STATIC = Path(__file__).parent / "static"
MAX_UPLOAD_BYTES = int(os.environ.get("CIRRUS_MAX_UPLOAD_BYTES", str(50 * 1024 * 1024)))


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    as_of: date | None = None
    debug: bool = False


class DocumentSummary(BaseModel):
    document_id: str
    title: str
    version: str | None
    source_system: str
    source_type: str
    approval_status: str
    effective_from: date | None
    effective_until: date | None
    superseded_by: list[str]
    integrity_status: str


def create_app(settings: Settings | None = None, pipeline: CirrusPipeline | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.observability.log_level)
    pipe = pipeline or CirrusPipeline(settings)
    resolver = PrincipalResolver(settings)

    app = FastAPI(
        title="CIRRUS-RAG",
        version=__version__,
        description="Evidence-intelligent enterprise retrieval-augmented generation.",
    )
    origins = [o.strip() for o in os.environ.get("CIRRUS_CORS_ORIGINS", "").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
    app.state.pipeline = pipe
    app.state.resolver = resolver

    def principal(request: Request) -> Principal:
        try:
            return resolver.resolve(dict(request.headers))
        except AuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    def admin(p: Principal = Depends(principal)) -> Principal:
        if not p.is_admin:
            raise HTTPException(status_code=403, detail="Administrator role required")
        return p

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__}

    @app.get("/", include_in_schema=False)
    def ui() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/v1/me")
    def me(p: Principal = Depends(principal)) -> Principal:
        return p

    @app.post("/v1/query", response_model=CirrusResponse, response_model_exclude_none=True)
    def query(req: QueryRequest, p: Principal = Depends(principal)) -> CirrusResponse:
        want_debug = bool(req.debug and settings.security.allow_debug and p.is_admin)
        resp = pipe.query(req.question, p, as_of=req.as_of, debug=want_debug)
        if not want_debug:
            resp.debug = None
        return resp

    @app.get("/v1/documents", response_model=list[DocumentSummary])
    def documents(p: Principal = Depends(principal)) -> list[DocumentSummary]:
        docs = [d for d in pipe.kb.store.list_documents(p.tenant_id) if pipe.policy.allows(p, d)]
        return [DocumentSummary(**d.model_dump(include=set(DocumentSummary.model_fields))) for d in docs]

    @app.post("/v1/ingest")
    async def ingest(
        file: UploadFile = File(...),
        metadata: str = Form("{}"),
        p: Principal = Depends(admin),
    ) -> dict[str, Any]:
        try:
            meta = json.loads(metadata)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"metadata must be JSON: {exc}") from exc
        meta.setdefault("tenant_id", p.tenant_id)
        if meta["tenant_id"] != p.tenant_id:
            raise HTTPException(status_code=403, detail="Cannot ingest into another tenant")
        if not meta.get("access_scope"):
            raise HTTPException(status_code=400, detail="metadata.access_scope is required (deny-by-default)")
        data = await file.read()
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="File too large")
        result = pipe.ingestion.ingest_bytes(data, file.filename or "upload.txt", meta)
        log.info("ingested %s by %s", result.document_id, p.user_id)
        return result.__dict__

    @app.delete("/v1/documents/{document_id}")
    def delete(document_id: str, p: Principal = Depends(admin)) -> dict[str, Any]:
        meta = pipe.kb.document(document_id)
        if meta is None or meta.tenant_id != p.tenant_id:
            raise HTTPException(status_code=404, detail="Not found")
        pipe.kb.delete_document(document_id)
        return {"deleted": document_id}

    @app.get("/v1/audit/{query_id}")
    def audit(query_id: str, p: Principal = Depends(admin)) -> dict[str, Any]:
        rec = pipe.audit.find(query_id)
        if rec is None or rec.get("tenant") != p.tenant_id:
            raise HTTPException(status_code=404, detail="Not found")
        return rec

    @app.get("/v1/stats")
    def stats(p: Principal = Depends(admin)) -> dict[str, Any]:
        return {**pipe.kb.stats(), "embedder": pipe.kb.embedder.name, "llm": pipe.llm.model if pipe.llm else "extractive"}

    return app


def app_factory() -> FastAPI:
    """Entry point for ``uvicorn --factory cirrus.api.app:app_factory``."""
    return create_app()
