"""Resolve the requesting principal for API calls.

Three modes, selected by ``security.auth_mode``:

``api_key``
    Each principal in ``principals.yaml`` has an API key (store the SHA-256
    hash in ``api_key_sha256`` for production; plain ``api_key`` is accepted
    for local demos). Clients send ``X-API-Key``.

``trusted_headers``
    For deployments behind an identity-aware gateway (OIDC/SAML proxy, API
    gateway). The gateway authenticates the user and forwards ``X-User-Id``,
    ``X-User-Groups`` (comma-separated), ``X-Tenant-Id`` and
    ``X-User-Clearance`` together with a shared secret in
    ``X-Cirrus-Gateway-Secret``. Never expose this mode directly to clients.

``dev``
    Local development only: ``X-User-Id`` selects a principal from the file
    without a key.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Mapping
from pathlib import Path

from cirrus.config import Settings, load_yaml
from cirrus.types import Principal


class AuthError(Exception):
    pass


class PrincipalResolver:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.mode = settings.security.auth_mode
        self._principals: dict[str, dict] = {}
        self._load(settings.path(settings.security.principals_file))

    def _load(self, path: Path) -> None:
        raw = load_yaml(path)
        self._principals = raw.get("principals", {}) or {}

    def _make(self, user_id: str, spec: dict) -> Principal:
        return Principal(
            user_id=user_id,
            tenant_id=spec.get("tenant_id", "default"),
            groups=list(spec.get("groups", [])),
            clearance=spec.get("clearance", "internal"),
            display_name=spec.get("display_name"),
        )

    def get(self, user_id: str) -> Principal | None:
        spec = self._principals.get(user_id)
        return self._make(user_id, spec) if spec is not None else None

    def all(self) -> list[Principal]:
        return [self._make(uid, spec) for uid, spec in self._principals.items()]

    def resolve(self, headers: Mapping[str, str]) -> Principal:
        h = {k.lower(): v for k, v in headers.items()}
        if self.mode == "api_key":
            key = h.get("x-api-key")
            if not key:
                raise AuthError("Missing X-API-Key header")
            digest = hashlib.sha256(key.encode()).hexdigest()
            for uid, spec in self._principals.items():
                stored_hash = spec.get("api_key_sha256")
                stored_plain = spec.get("api_key")
                if stored_hash and hmac.compare_digest(stored_hash, digest):
                    return self._make(uid, spec)
                if stored_plain and hmac.compare_digest(str(stored_plain), key):
                    return self._make(uid, spec)
            raise AuthError("Invalid API key")
        if self.mode == "trusted_headers":
            secret = self.settings.security.trusted_header_secret
            if not secret or not hmac.compare_digest(secret, h.get("x-cirrus-gateway-secret", "")):
                raise AuthError("Untrusted gateway")
            uid = h.get("x-user-id")
            if not uid:
                raise AuthError("Missing X-User-Id")
            groups = [g.strip() for g in h.get("x-user-groups", "").split(",") if g.strip()]
            return Principal(
                user_id=uid,
                tenant_id=h.get("x-tenant-id", "default"),
                groups=groups,
                clearance=h.get("x-user-clearance", "internal"),
            )
        # dev
        uid = h.get("x-user-id")
        principal = self.get(uid) if uid else None
        if principal is None:
            raise AuthError("Unknown dev principal; send X-User-Id")
        return principal
