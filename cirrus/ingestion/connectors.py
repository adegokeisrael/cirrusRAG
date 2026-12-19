"""Source connectors.

A connector yields raw documents together with their governance metadata
(owner, access scope, effective dates, approval status). Mapping permissions
from the source system is the single most important part of a real
deployment: if the source ACL is not carried into ``access_scope``, no
downstream control can fix it.

Implement ``SourceConnector`` for your systems (SharePoint, Confluence, Google
Drive, S3, ServiceNow, databases). ``FileSystemConnector`` is a working
reference implementation that reads YAML sidecar files.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import yaml

from cirrus.parsing import supported_extensions


@dataclass
class SourceDocument:
    data: bytes
    filename: str
    metadata: dict[str, Any]


class SourceConnector(Protocol):
    name: str

    def iter_documents(self) -> Iterator[SourceDocument]: ...


class FileSystemConnector:
    """Walks a directory. For ``report.pdf`` it reads ``report.pdf.meta.yaml``
    (if present) as metadata. Files without a sidecar get ``default_metadata``."""

    name = "filesystem"

    def __init__(self, root: str | Path, default_metadata: dict[str, Any] | None = None):
        self.root = Path(root)
        self.default_metadata = default_metadata or {}

    def iter_documents(self) -> Iterator[SourceDocument]:
        exts = set(supported_extensions())
        for path in sorted(self.root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in exts or path.name.endswith(".meta.yaml"):
                continue
            sidecar = path.with_name(path.name + ".meta.yaml")
            meta = dict(self.default_metadata)
            if sidecar.exists():
                meta.update(yaml.safe_load(sidecar.read_text(encoding="utf-8")) or {})
            meta.setdefault("source_system", self.name)
            meta.setdefault("source_uri", str(path.relative_to(self.root)))
            yield SourceDocument(path.read_bytes(), path.name, meta)
