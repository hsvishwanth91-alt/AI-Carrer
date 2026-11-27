# Development status

## Summary
| Stage | Scope | Status |
|---|---|---|
| 1 | Architecture, config, DB, FastAPI, AI layer, Streamlit shell | Complete (from the supplied ZIP) |
| 2 | Resume, internship, skill verification, gap analysis | **Built in this delivery**; it was missing from the Stage 3 ZIP |
| 3 | Job scam detector, GitHub analyzer, LinkedIn analyzer | Complete (from the supplied ZIP); unchanged except one dedupe |
| 4 | Adaptive interviewer, readiness simulator, roadmap, analytics, UX | Complete in this delivery |

### Important note about Stage 2
The Stage 3 ZIP's own status file said Stage 2 was never built (its module folders were empty). Stage 4 needs resume, skill and gap data,
so a lean but real Stage 2 was implemented here: rule-based, same architecture, optional AI wording. It is smaller in scope than a full-featured
Stage 2 would be (see limitations).

## What was changed relative to the Stage 3 ZIP
- New modules: `resume_intelligence`, `internship_intelligence`, `skill_verification`, `gap_analysis`, `interview_engine`, `readiness_simulator`,
  `career_roadmap`, `analytics`, and `modules/common` (skills vocabulary, role profiles, requirement/gap ranking, cross-module context, text/PDF helpers).
- New routers: resume, internship, skills, gap, interview, readiness, roadmap, analytics. Dashboard summary now reports readiness, interview and roadmap from real data.
- Database: tables `interview_turns` and `roadmaps`; in-place `ALTER TABLE` migrations for `interview_sessions` and `roadmap_tasks`
  (tested on a Stage 1-style database; existing rows kept). The legacy `interview_sessions.transcript_json` column is no longer used.
  Readiness, resume, internship, skills and gap results use the existing `analyses` table; `skill_evidence` (existing) is now populated.
- Frontend: grouped navigation (`st.navigation`), 9 new pages, shared components; `planned.py` removed.
- Stage 3 touched in two places only: `linkedin_analyzer/parser.py` now imports the shared PDF extractor (identical logic), and one Stage 3 test assertion
  that said Stage 2/4 modules were "not implemented" was updated to "implemented, no data, no fake scores".
- `requirements.txt`: removed the unused langchain packages.

## Verified (automated)
Run with `python -m pytest -q -r s -p no:cacheprovider --basetemp=.pytest_tmp`.
The latest local run passed 179 tests with no skips after the portable `pypdf` fallback was added.
| Area | Tests | Notes |
|---|---|---|
| Stage 1 + Stage 3 | 103 | All still pass |
| Stage 2 (`test_stage2.py`) | 15 | Resume rubric adds to 100 and explains itself, PDF upload, privacy (no raw text/contact stored), internship required/preferred split, status rules, gap ranking, 409 handling |
| Interviewer (`test_interview.py`) | 22 | Rubric weights, overall computed in code, difficulty rules, question generation (AI and bank fallback), answer treated as untrusted input, score clamping/validation, follow-up policy, hints, full API flow, orphan-session and AI-failure handling, assessment flow |
| Readiness (`test_readiness.py`) | 11 | Empty-state invents nothing, minimum-weight rule, scores reproducible from components, unanswered = 0, data availability |
| Roadmap (`test_roadmap.py`) | 13 | Generation, hour budget, difficulty from performance, completion/progress, adaptation never repeats finished skills, AI soft-failure |
| Analytics + DB (`test_analytics_db.py`) | 10 | Every dashboard figure checked against stored records; migration of an old database; FK/cascade, validation, injection text |
All AI calls in tests use a scripted fake provider (`tests/ai_fakes.py`).

Also run (manual, not part of pytest): a live backend plus the Streamlit pages driven with Streamlit's AppTest (empty states, resume, internship, skills, gap,
interview answers, readiness, roadmap generate/mark done/adapt, analytics, dashboard, Stage 3 pages): no exceptions. In that run the AI was the scripted fake.
The real `uvicorn backend.main:app` was also started with **no API key**: sample loading, readiness with unavailable stages, and the 503 on evaluation behaved as designed.
That live run found and fixed one real issue (mixed text/number table columns).

## NOT verified
- **No real OpenRouter call was made** (no key and no network route to OpenRouter in the sandbox; the wire protocol was tested against a local stand-in server). Prompts, JSON parsing and validation are tested only with the scripted fake; real model replies may
  differ (the code validates and retries once on invalid JSON, but real-world behaviour is unobserved). Evaluation quality is therefore **untested**.
- A successful live GitHub analysis (sandbox rate limits); only mocked success paths and the real rate-limit response were seen (inherited from Stage 3).
- Real LinkedIn "Save to PDF" exports, and real-world resumes in varied layouts (parsing was tested on text I wrote and a generated PDF).
- Docker files (`Dockerfile`, `docker-compose.yml`) were written but **not built or run** (no Docker in the sandbox).
- Streamlit was tested with AppTest, not in a real browser: layout, responsiveness on small screens and visual polish were not inspected.
- Concurrency, large data volumes and load.

## Known limitations
- **Single user, no authentication**, local SQLite. Do not expose publicly without adding auth. Per-process rate limiting is included, but multi-instance deployments need a shared store.
- Skill detection uses a fixed vocabulary (~50 skills); anything else is invisible. Mentioning a skill in a project counts as "applied" use; code is never read.
- Resume parsing relies on English section headings; project splitting (blank lines / bullet groups) can mis-split unusual layouts.
- Scoring weights, thresholds and role profiles are heuristics chosen for explainability, not calibrated on hiring data.
- Readiness: overall score requires stages with at least 50 of 100 weight points (e.g. A+C). A+C alone gives a lower-confidence estimate (flagged). Stage D needs at least 3 answered practice questions.
- Interviewer: AI grading can be wrong or inconsistent; evaluation, hints and follow-ups require a key; OpenRouter is the only registered provider; no timer for assessments.
- Roadmap: ~35 curated skill templates (others use a generic template); AI only rewrites wording at first generation, not during adaptation.
- Two vocabularies exist (LinkedIn's Stage 3 `TECH_VOCAB` and the shared `common/skills.py`); unifying them would be a sensible refactor.
- Interview/roadmap/analytics endpoints return plain dictionaries rather than strict response models.

## Future improvements
Authentication and multi-user support; Ollama provider; calibrated weights; resume/job description embeddings for semantic matching; spaced-repetition for weak interview topics;
timed assessments; export of reports to PDF; PostgreSQL option; browser-level UI tests.
