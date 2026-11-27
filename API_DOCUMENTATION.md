# API documentation

The FastAPI OpenAPI specification is generated from the request and response models.
After starting the backend, browse interactive documentation at `http://127.0.0.1:8000/docs` or download the schema from
`http://127.0.0.1:8000/openapi.json`.

## Conventions

- Base URL: `http://127.0.0.1:8000` locally.
- Request and response bodies are JSON unless an endpoint is marked as a PDF upload.
- Invalid input returns `422`; missing saved records return `404`; conflicting workflow state returns `409`.
- A temporarily unavailable AI provider returns `502`; a missing provider key returns `503`; a limited costly endpoint returns `429` with `Retry-After`.
- Scores are explainable indicators, not job-selection predictions.

## Endpoint groups

| Group | Main endpoints | Purpose |
|---|---|---|
| System | `GET /api/health`, `GET /api/ai/status`, `POST /api/ai/ping`, `GET /api/ai/model-check` | Health and safe configuration status. |
| Saved analyses | `GET /api/analyses`, `GET/DELETE /api/analyses/{id}` | Retrieve or delete stored reports. |
| Resume | `POST /api/resume/analyze`, `POST /api/resume/analyze-pdf` | Analyse pasted resume text or a PDF uploaded in memory. |
| Internship / skills / gaps | `POST /api/internship/analyze`, `POST /api/skills/verify`, `POST /api/gap/analyze` | Build evidence and identify skill gaps. |
| Trust and presence | `POST /api/scam/analyze`, `POST /api/github/analyze`, `POST /api/linkedin/analyze`, `POST /api/linkedin/analyze-pdf` | Assess job-posting risk and public-profile indicators. |
| Interview | `GET /api/interview/options`, `POST /api/interview/sessions`, `POST /api/interview/assessments` | Practise and technical-assessment flows; see `/docs` for turn, hint, answer and submit endpoints. |
| Readiness / roadmap | `POST /api/readiness/simulate`, `GET/POST/DELETE /api/roadmap...` | Calculate readiness and manage the active roadmap. |
| Dashboard / analytics | `GET /api/dashboard/summary`, `GET /api/analytics/overview` | Read saved results for the UI. |
| AI Career Twin | `GET /api/twin/context`, `POST /api/twin/what-if`, `POST /api/twin/priorities`, `POST /api/twin/match-explanation`, `POST /api/twin/project-ideas`, `GET/POST /api/twin/missions...`, `PATCH /api/twin/missions/{id}`, `GET /api/twin/forecast` | Scenarios, priorities, evidence-based match explanation, project ideas, weekly missions and activity-based forecast. `409` until a resume has been analysed. |
| Privacy | `DELETE /api/privacy/data` | Delete all local app data; JSON body must be `{"confirm": true}`. |

## Examples

Analyse a resume without optional AI wording:

```bash
curl -X POST http://127.0.0.1:8000/api/resume/analyze \
  -H "Content-Type: application/json" \
  -d '{"resume_text":"...full resume text...", "target_role":"AI Engineer", "use_ai":false}'
```

Check service status:

```bash
curl http://127.0.0.1:8000/api/health
```

The OpenAPI pages are the authoritative field-level documentation, because they stay synchronized with Pydantic models.
