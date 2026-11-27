# Project architecture

## Layers and data flow
```
Streamlit UI (frontend/)  --HTTP/JSON-->  FastAPI (backend/routers)
                                              |
                                  module services (modules/<name>/service.py)   [Stage 2+]
                                      |                         |
                              ai_engine (LLMProvider)     database.Repository (SQLite)
                                      |
                           OpenRouter API (Ollama later)      GitHub REST API (Stage 3)
```
Rules:
1. The UI talks only to the backend through `frontend/api_client.py`.
2. Routers stay thin: validate input, call a module service, return a Pydantic schema.
3. Modules never call each other. Cross-module data (e.g. skill verification reading resume + GitHub results) goes through `Repository`, so every module is testable alone.
4. Modules depend on the `LLMProvider` interface only, never on a specific provider directly.
5. All SQL lives in `database/repository.py`. Results from every module are stored in the generic `analyses` table (JSON payload + optional score); skills, interviews and roadmap tasks have their own tables.
6. AI errors map to HTTP 503 (not configured) or 502 (provider failed) with a message explaining the fix.

## Folder structure
```
AI_Career_Intelligence/
  backend/        main.py, config.py, deps.py, schemas.py, module_registry.py, routers/
  frontend/       app.py, api_client.py, components.py, views/
  ai_engine/      base.py (interface), openrouter_provider.py, factory.py, json_utils.py, errors.py
  modules/        common/ (skills vocabulary, roles, requirements & gap ranking, context loader, text/PDF helpers)
                  resume_intelligence, internship_intelligence, skill_verification, gap_analysis   (Stage 2)
                  job_scam_detector, github_analyzer, linkedin_analyzer                            (Stage 3)
                  interview_engine, readiness_simulator, career_roadmap, analytics                 (Stage 4)
  database/       db.py (schema, connections), repository.py
  uploads/        user documents (git-ignored)   logs/   sample_data/   tests/
  run.py  requirements.txt  .env.example  README.md
```

## API endpoints
| Method | Path | Purpose |
|---|---|---|
| GET | /api/health | Backend + database check |
| GET | /api/ai/status | Provider/key configured flags (never the key) |
| POST | /api/ai/ping | Real test call to the model |
| GET | /api/dashboard/summary | Module counts, latest scores, latest readiness score (null until simulated) |
| GET | /api/analyses | List saved analyses (`module`, `limit`) |
| GET/DELETE | /api/analyses/{id} | Fetch or delete one |
| POST | /api/scam/analyze | Job scam risk report (JSON body: job_description, company_name, recruiter_contact, application_url) |
| POST | /api/github/analyze | GitHub profile report (username or URL, optional repo_url). 404 not found, 422 invalid input, 429 rate limited, 502 GitHub unavailable |
| POST | /api/linkedin/analyze | LinkedIn quality report from text sections or whole-profile text |
| POST | /api/linkedin/analyze-pdf | Same, from an uploaded LinkedIn PDF export (multipart; extracted in memory, not stored) |
| POST | /api/resume/analyze, /api/resume/analyze-pdf | Resume report (100-point rubric); raw text/contact not stored |
| POST | /api/internship/analyze | Required/preferred skills + match against saved skill evidence |
| POST | /api/skills/verify | Demonstrated/partial/claimed/missing per skill (409 if no evidence yet) |
| POST | /api/gap/analyze | Ranked gaps for a target role (409 if no skill data) |
| GET | /api/interview/options | Roles, levels, topics, rubric, whether AI is configured |
| POST | /api/interview/sessions | Start a practice interview (first question; no orphan session if generation fails) |
| GET/DELETE | /api/interview/sessions[/{id}] | List / detail with turns and summary / delete |
| POST | /api/interview/sessions/{id}/hint, /answer, /next, /finish | Hint; evaluate + next question; retry next; end session |
| POST | /api/interview/assessments, /assessments/{id}/submit | Technical assessment (readiness Stage B) |
| POST | /api/readiness/simulate | Four-stage simulation, saved to `analyses` |
| POST | /api/roadmap/generate; GET /api/roadmap; PATCH /api/roadmap/tasks/{id}; POST /api/roadmap/{id}/adapt; DELETE /api/roadmap/{id} | Roadmap lifecycle |
| GET | /api/analytics/overview | Every dashboard metric, computed from stored records |

## External APIs and credentials
| Service | Used for | Credential | Required |
|---|---|---|---|
| OpenRouter API | All AI analysis | `OPENROUTER_API_KEY` (openrouter.ai/keys) | For AI features |
| GitHub REST API | Repo/profile analysis (Stage 3) | `GITHUB_TOKEN` (optional; 60 -> 5000 req/h) | No |
| LinkedIn | None. User-pasted text or PDF export only; no scraping | none | n/a |

## Adding Ollama later
Write `OllamaProvider(LLMProvider)`, call `register_provider("ollama", ...)`, add a branch in `backend/deps.provider_options`, set `AI_PROVIDER=ollama`.

## Stage 3 design notes
**Explainable first, AI second.** Each module computes its result with deterministic code. The LLM is optional and limited to wording
(scam summary, GitHub narrative, LinkedIn About rewrite). It never changes a score, and if it is unconfigured or fails the report is
still complete with a status message saying so.

**Job scam detector.** `rules.py` holds weighted regex rules and checkers (fees, sensitive data, pay, urgency, process, tasks, salary
vs. entry level, vague role, email domain, link shape, company consistency). Score = sum of triggered weights + small corroboration
bonus when 3+ independent categories fire, capped at 100 (Low <30, Medium 30-59, High >=60). A single weak signal is capped inside Low.
Every signal carries an explanation and evidence snippets. `verified_facts` is always empty because no verification is performed;
observed details and unverified notes are listed separately. Links are analysed as strings only and never fetched.

**GitHub analyzer.** `client.py` is the only code that talks to api.github.com; it maps failures to typed errors
(NotFound/RateLimited/Unavailable/Input) which the router turns into 404/429/502/422. The token (optional) is sent only in the
Authorization header. `analysis.py` is pure and tested without network. Forks are excluded from scoring. Stars carry <=5 points in repo strength
and counts are never used as ability measures. A `data_access` ledger lists what was retrieved and what was not, including partial
reports when the rate limit hits mid-analysis.

**LinkedIn analyzer.** `parser.py` splits pasted/PDF text into sections; explicit fields override parsed ones. `scoring.py` is a 100-point
rubric (Headline 15, About 20, Skills 15, Experience 15, Projects 15, Education 10, Certifications 5, Internship keywords 5) returning
the checks met and missed per section. LinkedIn is never contacted; a supplied URL is validated as linkedin.com and kept as a reference.

**Storage.** Reports are saved in `analyses` (`module` = scam | github | linkedin) with payload `{input, report}` and a score
(scam risk, GitHub mean of indicators, LinkedIn quality score).


## Stage 2 design notes
**Shared vocabulary and requirements.** `common/skills.py` maps aliases to ~50 canonical skills (whole-word matching). `common/roles.py` holds role profiles
(importance 1-3 per skill). `common/requirements.py` builds the requirement set (role profile + saved internship postings), computes importance-weighted coverage
(credit: demonstrated 1.0, partial 0.6, claimed 0.3, missing 0) and ranks gaps with one formula used by Gap Analysis and the Roadmap.
**Skill verification** classifies by evidence type: *listed* (claim), *applied* (project, experience, GitHub repo), *assessed* (interview average). Rules are in the module docstring.
**Privacy.** Resume text is parsed in memory; stored reports omit raw sections and contact details.

## Stage 4 design notes
**Interviewer.** The LLM judges four rubric criteria 0-10 with a one-sentence reason each (technical correctness 40%, reasoning 25%, clarity 20%, depth 15%); the overall 0-100
score is computed in code, so the model never chooses the final number. Answers are wrapped in `<answer>` tags and the model is told to ignore instructions inside them. Output is validated and clamped;
invalid JSON is retried once. Difficulty: score >= 75 up one level, <= 40 down. Next question: follow-up on the same topic after a score < 70 (never twice in a row), otherwise the least-practised topic.
Session state is stored per turn (`interview_turns`) so topic statistics and trends are real queries. Practice sessions feed readiness Stage D; assessment sessions feed Stage B.
**Readiness.** Stages A resume screening (30), B technical assessment (30), C project evaluation (20), D interview evaluation (20). Each stage is the weighted mean of its *available* components;
every stage and the overall result return the exact arithmetic as text. Unavailable components are excluded, never scored as zero (except unanswered assessment questions, which are zero by definition and disclosed).
**Roadmap.** Deterministic planning: ranked gaps -> one priority skill per week, each with a coding task and a mini-project; difficulty (foundation/applied/advanced) from average evaluated score;
time scaled to the weekly budget. Optional AI rewrites wording only. *Adapt* keeps weeks with started/finished work, re-plans untouched weeks from current data and never regenerates a completed skill.
**Analytics.** `modules/analytics/service.py` reads only stored records; each section reports `available: false` when its module has no data.

## Cross-module data rule (unchanged)
Modules never import each other. They exchange data through saved results via `modules/common/context.py` (reads through `Repository`).

## Stage 5 operational safeguards

**Boundary controls.** `backend/config.py` owns environment-driven settings. CORS accepts the local Streamlit origins and optional explicit production origins; wildcard origins are rejected. `backend/security.py` adds browser hardening headers and a bounded, per-process sliding-window rate limiter to expensive analysis and AI routes. For multi-instance hosting, replace that limiter with a shared service.

**Input and file boundary.** Pydantic request models bound text, role, URL and answer sizes. `backend/uploads.py` accepts only a PDF content type plus PDF signature, reads it in memory to a configured byte ceiling and never stores it. `modules/common/pdf_text.py` rejects protected/corrupt files and bounds page and text extraction.

**AI boundary.** The provider is lazy, has configured timeout/retry controls and never returns raw provider diagnostics to the client. AI-produced interview questions, evaluations, hints, follow-ups, resume suggestions and roadmap wording are validated with Pydantic before use. Deterministic scoring remains outside the model.

**Privacy control.** Individual stored analyses, sessions and roadmaps retain delete endpoints. `DELETE /api/privacy/data` requires `{ "confirm": true }` and clears all local records. It does not reset the database schema or delete source code; uploaded PDFs have never been written to disk.

## AI Career Twin (module 12, stage 5)
Code: `modules/career_twin/` (`service.py`, `schemas.py`, `seeds.py`), `backend/routers/twin.py`, `frontend/views/twin.py`; table `twin_missions`.
It reads other modules only through `common.context.load_context`, like every module.

* **What-if** applies actions to the user's skill statuses and recomputes role coverage and each saved internship's match with the platform's own helpers. Rules mirror Skill Verification: learn = `missing -> claimed`; project / experience / assessment >= 60 = `missing|claimed -> partial`, `partial -> demonstrated`. Output is a scenario, never a prediction.
* **Priorities** rank gaps by coverage points one applied project would add (importance-weighted), then gap priority score.
* **Match explanation** lists per-skill evidence from Skill Verification; it recomputes from current evidence and discloses any difference from the match saved earlier. Optional AI only rewords (validated, scores unchanged).
* **Project ideas** come from a curated seed library matched to the top gaps (greedy for diversity). Optional AI ideas are validated and restricted to gap skills.
* **Missions** are planned from top gaps within an hours budget, stored in `twin_missions`, and never deleted when finished.
* **Forecast** uses timestamps of completed missions and roadmap tasks and saved readiness scores. Pace needs >= 2 weeks of history; ETA = open items / pace. A labelled scenario shows coverage if completed learn/build missions were verified.
