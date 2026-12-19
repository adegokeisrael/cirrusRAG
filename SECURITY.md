# Security policy

Please report vulnerabilities privately to the maintainers (use GitHub's private vulnerability reporting on this repository) rather than in a public issue. Include steps to reproduce, the affected version and configuration, and the impact.

Issues we treat as security vulnerabilities include any path by which a principal can retrieve, see cited or infer the content of a document outside their access scope, tenant or clearance; bypasses of the audit log; and prompt-injection paths that cause unauthorised actions or disclosures.

The demo API keys in `configs/principals.yaml` are public by design and must never be used outside local development.

See [docs/security.md](docs/security.md) for the security model and known gaps.
