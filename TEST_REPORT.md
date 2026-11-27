# Automated test report

**Report date:** 2026-11-28

## Final result

- Executed: 233
- Passed: 233
- Failed: 0
- Skipped: 0
- Warning: 1 third-party Starlette `BlockingPortal` deprecation warning

Command:

```bash
python -m pytest -q -r s -p no:cacheprovider --basetemp=.pytest_tmp
```

The project-local basetemp avoids Windows application-control/temp-directory restrictions.

## Coverage

The suite covers configuration, database migrations, repositories, API endpoints, Pydantic and AI response handling,
resume and PDF processing, internship matching, skill evidence, career-gap ranking, scam detection, GitHub API mocks,
LinkedIn parsing, adaptive interviews, readiness calculations, career roadmaps, analytics, privacy deletion,
rate limiting, CORS and security headers.

External providers are mocked or replaced by a local stand-in server. No live OpenRouter key or live GitHub private credentials are required.
PDF tests use synthetic text PDFs and therefore require neither a real resume nor a real LinkedIn export.

## Not verified

- A live OpenRouter request was NOT verified (no key / no network route in the test environment). Wire format, `.env` loading, error mapping and key secrecy were verified against a local stand-in.
- AI Career Twin AI wording and AI project ideas were tested with scripted model replies, not a live model.
- Live GitHub rate-limit behavior depends on GitHub/network availability and was covered with mocked responses.
- Docker image/build runtime and a public browser deployment were not claimed or executed.
- Real third-party resume, LinkedIn export and hiring-outcome data were not used.
