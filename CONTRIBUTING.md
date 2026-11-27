# Contributing

## Local setup

1. Use Python 3.10+ and create a virtual environment.
2. Install `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env`; all keys are optional for tests.
4. Run `python -m pytest -q` before opening a change.

## Working conventions

- Keep module scoring deterministic, explainable and covered by tests. AI may help with wording or rubric evaluation only where the interface says it does.
- Validate new request and AI-response shapes with Pydantic models.
- Do not commit `.env`, SQLite databases, uploads, generated reports, logs, tokens or real resumes.
- Modules exchange information through saved reports and `modules/common/context.py`; do not create direct imports between feature modules.
- Add focused tests for each behaviour, especially error handling and the no-API-key path.
- Preserve accessible, calm UI states: loading, empty, error and success should all be clear without decorative animation.

## Pull-request checklist

- [ ] Tests pass locally.
- [ ] Documentation and `.env.example` describe new configuration.
- [ ] No secrets or personal data are included.
- [ ] API changes have request/response models and are visible in `/docs`.
- [ ] Privacy and failure behaviour were considered.
