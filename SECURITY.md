# Security Policy

## Supported Versions

Security fixes are applied to the latest state of the `main` branch and the most recent minor release.

| Version | Supported |
| --- | --- |
| `0.1.x` / `main` | Yes |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately using one of the following channels:

1. **GitHub Security Advisories** (preferred): open a private advisory at
   `https://github.com/alissonpef/road_inspection_gis/security/advisories/new`.
2. **Email:** send details to `alissonpef@gmail.com` with the subject `[SECURITY] road_inspection_gis`.

Please include:
- A clear description of the vulnerability and its potential impact.
- Steps to reproduce or a minimal proof of concept.
- Affected files, endpoints, or configuration flags (e.g., `API_KEY`, `CORS_ORIGINS`, `ALLOW_AGPL`, upload limits).

You can expect an initial acknowledgment within 7 days. Once confirmed, a fix and advisory will be coordinated prior to public disclosure.

## Security & Supply-Chain Hardening

- **Uploads & XML parsing:** FastAPI endpoints enforce configurable upload size limits (`MAX_IMAGE_UPLOAD_MB`, `MAX_VIDEO_UPLOAD_MB`), path traversal checks on persisted frames, and `defusedxml` for GPX/VOC XML parsing.
- **License isolation:** AGPL-3.0 model artifacts (including the tracked comparative baseline `models/detectors/yolo26s/model.onnx`) are rejected at inference time unless `ALLOW_AGPL=true` is explicitly configured.
- **Automated scanning:** CI runs `pip-audit`, `ruff` security rules (`S`), `mypy --strict`, `pre-commit` secret/private-key detection, and Dependabot updates.
