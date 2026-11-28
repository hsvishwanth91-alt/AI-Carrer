# AI Career Intelligence & Trust Platform

An evidence-based internship readiness platform: resume, internship, skill and gap analysis; job-scam, GitHub and LinkedIn checks;
an adaptive AI interviewer; a transparent readiness simulator; a weekly roadmap that adapts to your progress; an **AI Career Twin** (what-if simulator, skill priorities, match explanations, project ideas, weekly missions, progress forecast); and an analytics dashboard
built only from your saved results. Built with FastAPI, SQLite, Streamlit and OpenRouter (any model you choose). Stage 5 adds privacy controls,
safe file handling, rate limits, structured AI validation, deployment templates and expanded tests.

**Design principle: explainable first, AI second.** Scores come from deterministic, documented rules. The LLM is used where judgement is
genuinely needed (grading interview answers against a rubric, writing hints and follow-ups) or for optional wording. Missing data is shown
as *unavailable*; nothing is invented. Results are indicators, never a guarantee of selection or employment.

See `DEVELOPMENT_STATUS.md` for exactly what was tested and what was not, `PROJECT_ARCHITECTURE.md` for design details,
`API_DOCUMENTATION.md` for API use, and `SECURITY.md` for the deployment/privacy checklist.

## 1. Install
Requires Python 3.10+ (developed on 3.12).
```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                 # Windows: copy .env.example .env
```

## 2. Configure keys (all optional)
Edit `.env` (never commit it). If you already have a `.env`, keep it and just make sure it has the OpenRouter lines below:
| Variable | Purpose | Where to get it |
|---|---|---|
| `AI_PROVIDER` | Must be `openrouter` (the default) | - |
| `OPENROUTER_API_KEY` | Interview answer evaluation, hints, follow-ups, AI question generation, Career Twin wording and ideas | https://openrouter.ai/keys |
| `OPENROUTER_MODEL` | Any model id from https://openrouter.ai/models (default `openai/gpt-4o-mini`) | https://openrouter.ai/models |
| `OPENROUTER_BASE_URL` | Default `https://openrouter.ai/api/v1` (must be https) | - |
| `GITHUB_TOKEN` | Raises GitHub API limit from 60 to 5000 requests/hour (no scopes needed) | GitHub > Settings > Developer settings > Tokens |

Without `OPENROUTER_API_KEY` everything rule-based works (including all Career Twin numbers). Interview questions fall back to a built-in bank, but **answers cannot be evaluated**
(the API returns HTTP 503 explaining how to fix it). Restart the backend after editing `.env`.

## 3. Run locally
Everything at once:
```bash
python run.py                        # API docs http://127.0.0.1:8000/docs   UI http://localhost:8501
```
Or in two terminals:
```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000     # backend
python -m streamlit run frontend/app.py --server.port 8501           # frontend
```
Optional demo data (runs the real analysers on files in `sample_data/`; backend must be running):
```bash
python sample_data/load_samples.py
```

### Verify your AI setup (System status page, or from a terminal)
```bash
curl http://127.0.0.1:8000/api/ai/status          # provider, model, key set? (the key itself is never shown)
curl http://127.0.0.1:8000/api/ai/model-check     # does OPENROUTER_MODEL exist on OpenRouter? (free, no tokens)
curl -X POST http://127.0.0.1:8000/api/ai/ping    # one real request to the model
```

## 3b. AI Career Twin
Open **Career Twin** in the sidebar (needs a resume analysed first). Tabs: **What-if** (before/after readiness for learning a skill, finishing a project,
gaining experience or passing an assessment), **Skill priorities**, **Match explained** (evidence per skill for a saved internship), **Project ideas**
(from your real gaps), **Weekly missions** (tracked, persisted) and **Progress forecast** (completed activity only; no invented scores).
What-if results are scenarios under stated rules, not predictions. See `PROJECT_ARCHITECTURE.md` for the rules.

## 4. Run the tests
```bash
python -m pytest -q -r s
```

The suite uses scripted AI and GitHub responses; it never requires a live API key or network call. See `DEVELOPMENT_STATUS.md` for
the latest executed count and any environment-specific skips.

## 5. How to test each feature by hand
Suggested order (each step feeds the next). Start with the dashboard: it is empty on purpose.
| Feature | Page | What to do | What you should see |
|---|---|---|---|
| Resume | Resume Intelligence | Paste `sample_data/resume.txt` or upload a PDF | Score/100, per-section points, missing sections, skills, projects |
| Internship | Internship Intelligence | Paste `sample_data/internship_genai.txt` | Required vs preferred skills, match % from your resume |
| Skill verification | Skill Verification | Pick a role, Verify | Demonstrated / partial / claimed / missing with evidence |
| Gap analysis | Career Gap Analysis | Pick a role, Analyse | Ranked gaps (Critical/High/Medium) with actions |
| Scam detector | Job Scam Detector | Paste `sample_data/suspicious_job.txt` | High-risk signals with evidence |
| GitHub | GitHub Analyzer | Enter a real username | Profile indicators (needs internet; may hit rate limit without a token) |
| LinkedIn | LinkedIn Analyzer | Paste `sample_data/linkedin_profile.txt` | Quality score and missing sections |
| Interviewer (needs key) | Adaptive Interviewer | Start, answer, request a hint | Rubric scores, strengths/weaknesses, model answer, next question, difficulty changes |
| Assessment (needs key) | Adaptive Interviewer > Technical assessment | Answer 3-8 questions | Feeds readiness Stage B |
| Readiness | Readiness Simulator | Run | Overall + 4 stage scores, each with its arithmetic; unavailable stages excluded |
| Roadmap | Career Roadmap | Generate, mark tasks done, **Adapt** | Weekly plan, progress; completed skills are never repeated |
| Analytics | Career Analytics / Dashboard | Open after the steps above | Charts and tables from stored records only |

## 6. Deployment

No deployment has been performed by this repository.

- **Railway (separate API and UI services):** Create two services from this same GitHub repository in one Railway project/environment. For the API service, set `RAILWAY_DOCKERFILE_PATH=Dockerfile.railway-backend`; for the UI service, set `RAILWAY_DOCKERFILE_PATH=Dockerfile.railway-frontend`. These Dockerfiles start only their respective app and bind to Railway's injected `PORT` (with local defaults for non-Railway use). Generate a public domain for each service. Set the API service's health check path to `/api/health`; the UI health check path can be `/_stcore/health`.

  On the API service, set `APP_ENV=production` and `DATABASE_PATH=/data/career_platform.db`. Attach a Railway volume to this service and set its mount path to `/data` so SQLite data survives redeploys. The database initialization creates the parent directory if it is missing. Optionally add `OPENROUTER_API_KEY` and `GITHUB_TOKEN` as Railway service variables (secrets); `OPENROUTER_MODEL` defaults to `openai/gpt-4o-mini`, and AI features that require a key remain unavailable if no key is configured. Do not copy `.env` or its secrets into the repository.

  On the UI service, set `API_BASE_URL` to the Railway reference variable `https://${{backend.RAILWAY_PUBLIC_DOMAIN}}` after naming the API service `backend` and generating its public domain. If you choose another API service name, replace `backend` with that exact name. The Streamlit server calls FastAPI server-to-server, so browser CORS is not needed for this connection; if configuring `CORS_ALLOWED_ORIGINS`, use only the exact UI origin (for example `https://your-ui-domain.up.railway.app`), never `*`. Verify `https://<api-domain>/api/health` and then open the UI domain.

  Railway's application code has no authentication and is designed for one user's data. Do not put personal or confidential data in a publicly reachable deployment without adding authentication. A Railway volume is persistent storage, but SQLite is intended for a single API instance; keep the API at one replica. Review Railway's current plan, volume, and resource pricing before deploying. This repository has not been deployed to Railway.
- **Docker (local or a VM):** `docker compose up --build` serves the API on 8000 and UI on 8501. Keys come from `.env`; data persists in the `career_data` volume.
- **Render (free demo):** [`render.yaml`](render.yaml) defines a FastAPI service and a Streamlit service, both on Render's free plan. To deploy, create a **Blueprint Instance** in Render from this GitHub repository and select `main`. The Blueprint wires the UI and API service URLs automatically; add `OPENROUTER_API_KEY` and `GITHUB_TOKEN` only as Render environment secrets if needed. Verify `/api/health` on the API URL before opening the UI URL. Free services spin down while idle, and the API's SQLite file is on ephemeral storage: saved records can be lost on restart or redeploy. This setup is for a disposable demo only, not personal or confidential data. For persistence, use a paid disk or migrate to a managed database. See Render's [free-tier limits](https://render.com/docs/free).
- **Any VM/PaaS:** production backend command: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`. Production frontend command: `streamlit run frontend/app.py --server.address 0.0.0.0 --server.port $PORT --server.headless true`.
- **Important:** the app has **no authentication** and stores one user's data. Put it behind an authenticating proxy (or add application authentication), HTTPS, exact CORS origins and persistent protected storage before exposing it publicly. Streamlit Community Cloud alone is not suitable because the backend must also run.

## 7. Privacy
Resume/LinkedIn PDFs are read in memory and not stored. Resume contact details are reduced to yes/no flags; raw resume text is not saved
(only the parsed report). Interview answers and reports are stored in local SQLite (`database/career_platform.db`, git-ignored). Delete a report
with `DELETE /api/analyses/{id}`, a session with `DELETE /api/interview/sessions/{id}`, a roadmap with `DELETE /api/roadmap/{id}`.
Text sent to OpenRouter and the model you select (interview questions/answers, optional wording prompts) leaves your machine; nothing is sent when no key is set.
To erase all locally stored reports, answers, skill evidence and roadmaps, use **System status → Delete all local data**. This is permanent.

## 8. Project documentation

- `PROJECT_ARCHITECTURE.md` — components, data flows and design rules.
- `API_DOCUMENTATION.md` — endpoints, errors and OpenAPI instructions.
- `SECURITY.md` — safeguards, data handling and production checklist.
- `CONTRIBUTING.md` — local workflow and change checklist.
- `DEVELOPMENT_STATUS.md` — test results and known limitations.

## 9. Known limitations and future work
See `DEVELOPMENT_STATUS.md`. Highlights: single user and no auth; fixed skill vocabulary; AI grading can be wrong; heuristic (uncalibrated) weights; OpenRouter is the only registered provider.
