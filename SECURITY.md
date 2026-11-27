# Security and privacy

## Scope

This project is a local, single-user portfolio application. It has no user accounts or authentication. Do not expose it directly to the public internet with someone else's data. A public deployment needs an authenticating reverse proxy or application-level authentication, HTTPS, and a managed database before it should hold real user information.

## Built-in safeguards

- Secrets are loaded only from environment variables or the ignored `.env` file. Neither the API status endpoint nor GitHub reports return tokens or keys.
- CORS permits the local frontend by default and optional exact origins through `CORS_ALLOWED_ORIGINS`; wildcard origins are rejected.
- Expensive analysis and AI endpoints have a dependency-free, per-process sliding-window limit controlled by `RATE_LIMIT_*`. Use a shared limiter (for example, Redis) for multi-instance production deployments.
- Uploaded files are not written to disk. Only PDF MIME types and PDF signatures are accepted, uploads are byte-limited, password-protected files are rejected, and extraction has page/text bounds.
- Pydantic validates request models and structured AI outputs. Deterministic code owns final scoring; optional AI cannot silently turn a failed analysis into a success.
- The AI client has configurable timeout/retry behaviour and returns a generic unavailable message for provider failures rather than provider diagnostics.
- GitHub uses HTTPS, bounded request timeouts, official API endpoints, typed error handling, and an optional server-only token.
- Security response headers prevent MIME sniffing and framing and limit browser permissions.
- Raw resume PDFs are never retained. Resume reports omit raw text sections and direct contact values. All saved local data can be erased in **System status** or through `DELETE /api/privacy/data` with `{"confirm": true}`.

## Data handling

The SQLite database stores analysis reports, interview questions and answers, skill evidence, and roadmap progress. It is ignored by Git. Resume and LinkedIn PDFs are read in memory only. If optional AI features are enabled, the minimum prompt data needed for that feature is sent to OpenRouter and the model you selected; the user should not submit confidential third-party data.

## Deployment checklist

1. Set `APP_ENV=production`, use strong host-level access controls, and terminate HTTPS at a reverse proxy or PaaS.
2. Set exact `CORS_ALLOWED_ORIGINS` values for the deployed frontend; do not use `*`.
3. Store `OPENROUTER_API_KEY` and `GITHUB_TOKEN` in the host's secret manager, never in source control or a Docker image.
4. Use persistent storage and scheduled backups only when appropriate for the user data involved; protect backup access and document retention.
5. Put the app behind authentication before serving more than one person. Replace the in-memory rate limiter with a shared one if running multiple workers.
6. Keep dependencies patched and run `python -m pytest -q` before release.

## Reporting a vulnerability

Do not include secrets or personal resumes in a public issue. For a portfolio fork, contact the maintainer privately with the affected version, a minimal reproduction and the impact. Rotate any exposed credentials immediately.

The OpenRouter key is sent only in the `Authorization` header of requests to `OPENROUTER_BASE_URL`, which must be `https` (plain `http` is accepted only for localhost). It is never logged, returned by any endpoint, or written to the database. A rejected key, unknown model or exhausted credit produces an actionable message that does not echo provider diagnostics.
