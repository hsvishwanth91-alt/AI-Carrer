"""Pure analysis functions over GitHub API data (dicts). No network access, fully unit-testable.

Counts such as stars, repositories and commits are used only as weak context. The sub-scores below describe
*presentation and maintenance signals visible on GitHub*, not a person's ability.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone

from modules.github_analyzer.client import _iso_to_dt

NOW = lambda: datetime.now(timezone.utc)  # noqa: E731  (patchable in tests)


def days_since(iso: str | None, now: datetime | None = None) -> int | None:
    dt = _iso_to_dt(iso)
    if dt is None:
        return None
    return max(0, ((now or NOW()) - dt).days)


# ---------------- README quality ----------------
def readme_quality(text: str | None) -> dict:
    """Transparent 0-100 rubric. Returns the score and which criteria were met."""
    if not text or not text.strip():
        return {"score": 0, "level": "Missing", "criteria": [], "missing": ["README file"], "words": 0}
    low = text.lower()
    words = len(re.findall(r"\w+", text))
    headings = len(re.findall(r"^#{1,4}\s+\S", text, re.M))
    checks = [
        ("Describes what the project does (50+ words)", 15, words >= 50),
        ("Substantial documentation (200+ words)", 10, words >= 200),
        ("Organised with headings (3+)", 10, headings >= 3),
        ("Installation or setup instructions", 15, bool(re.search(r"\b(install|setup|set up|getting started|requirements|prerequisites|pip |npm |docker)\b", low))),
        ("Usage instructions or examples", 15, bool(re.search(r"\b(usage|how to use|example|running|run the|quick ?start|demo)\b", low))),
        ("Code blocks showing commands or code", 10, "```" in text or bool(re.search(r"^( {4}|\t)\S", text, re.M))),
        ("Screenshots, diagrams or images", 10, bool(re.search(r"!\[[^\]]*\]\([^)]+\)|<img\s", text))),
        ("Tech stack, features or license/contribution info", 10, bool(re.search(r"\b(tech stack|built with|technologies|features|license|contribut)\b", low))),
        ("Links to a demo, docs or related resources", 5, bool(re.search(r"https?://", text))),
    ]
    score = sum(w for _, w, ok in checks if ok)
    level = "Strong" if score >= 70 else "Adequate" if score >= 40 else "Weak"
    return {"score": score, "level": level, "words": words,
            "criteria": [n for n, _, ok in checks if ok], "missing": [n for n, _, ok in checks if not ok]}


# ---------------- per-repository scoring ----------------
def repo_maintenance(repo: dict, now: datetime | None = None) -> dict:
    d = days_since(repo.get("pushed_at"), now)
    if repo.get("archived"):
        status = "Archived"
    elif d is None:
        status = "Unknown"
    elif d <= 90:
        status = "Active (updated in last 3 months)"
    elif d <= 365:
        status = "Recently updated (within a year)"
    else:
        status = "Dormant (no push for over a year)"
    return {"days_since_push": d, "status": status}


def repo_strength(repo: dict, readme: dict | None, now: datetime | None = None) -> tuple[int, list[str]]:
    """Why a repo is shown as 'strongest'. Stars/forks deliberately carry little weight."""
    pts, why = 0, []
    if repo.get("description"):
        pts += 10
        why.append("has a description")
    if readme and readme["score"] >= 70:
        pts += 35
        why.append("strong README")
    elif readme and readme["score"] >= 40:
        pts += 20
        why.append("adequate README")
    d = days_since(repo.get("pushed_at"), now)
    if d is not None and d <= 180:
        pts += 15
        why.append("updated within 6 months")
    created = _iso_to_dt(repo.get("created_at"))
    pushed = _iso_to_dt(repo.get("pushed_at"))
    if created and pushed and (pushed - created).days >= 14:
        pts += 10
        why.append("worked on over more than two weeks")
    if repo.get("size", 0) >= 50:
        pts += 5
    if repo.get("topics"):
        pts += 5
        why.append("has topics")
    if (repo.get("license") or {}).get("spdx_id") not in (None, "NOASSERTION"):
        pts += 5
        why.append("has a license")
    if repo.get("homepage"):
        pts += 5
        why.append("links a live demo/homepage")
    stars = repo.get("stargazers_count", 0)
    if stars >= 5:
        pts += 5
        why.append("has some community interest")
    return min(100, pts), why


# ---------------- profile level ----------------
def summarise_profile(user: dict, repos: list[dict], readmes: dict[str, dict], now: datetime | None = None) -> dict:
    originals = [r for r in repos if not r.get("fork")]
    forks = [r for r in repos if r.get("fork")]
    langs = Counter(r["language"] for r in originals if r.get("language"))
    topics = Counter(t for r in originals for t in (r.get("topics") or []))

    with_desc = sum(1 for r in originals if r.get("description"))
    with_topics = sum(1 for r in originals if r.get("topics"))
    with_license = sum(1 for r in originals if (r.get("license") or {}).get("spdx_id") not in (None, "NOASSERTION"))
    active = sum(1 for r in originals if (days_since(r.get("pushed_at"), now) or 10**6) <= 180)
    dormant = sum(1 for r in originals if (days_since(r.get("pushed_at"), now) or 0) > 365)
    n = len(originals)

    def pct(x: int) -> int | None:
        return round(100 * x / n) if n else None

    readme_scores = [v["score"] for v in readmes.values()]
    avg_readme = round(sum(readme_scores) / len(readme_scores)) if readme_scores else None

    # Diversity looks at kinds of languages and topics, never at the raw number of repositories.
    distinct_langs = len(langs)
    diversity_level = ("Not enough data" if n == 0 else "Focused (one language)" if distinct_langs <= 1
                       else "Moderate (2-3 languages)" if distinct_langs <= 3 else "Broad (4+ languages)")

    return {
        "original_repos": n, "forked_repos": len(forks), "languages": dict(langs.most_common()),
        "topics": dict(topics.most_common(10)),
        "pct_with_description": pct(with_desc), "pct_with_topics": pct(with_topics), "pct_with_license": pct(with_license),
        "active_recent": active, "dormant": dormant, "avg_readme_score": avg_readme,
        "readmes_checked": len(readmes), "diversity_level": diversity_level,
        "total_stars": sum(r.get("stargazers_count", 0) for r in originals),
        "has_bio": bool(user.get("bio")), "has_profile_readme_repo": any(r["name"].lower() == user["login"].lower() for r in repos),
    }


def sub_scores(summary: dict) -> dict:
    """Four presentation/maintenance indicators, 0-100, with plain definitions. Not a measure of ability."""
    n = summary["original_repos"]
    if n == 0:
        return {"documentation": None, "organization": None, "maintenance": None, "diversity": None}
    doc = summary["avg_readme_score"]
    org_parts = [summary["pct_with_description"] or 0, summary["pct_with_topics"] or 0, summary["pct_with_license"] or 0]
    org = round(0.6 * org_parts[0] + 0.25 * org_parts[1] + 0.15 * org_parts[2])
    maint = round(100 * summary["active_recent"] / n)
    dl = len(summary["languages"])
    div = 20 if dl <= 1 else 50 if dl == 2 else 70 if dl == 3 else 85 if dl == 4 else 100
    if summary["topics"]:
        div = min(100, div + 5)
    return {"documentation": doc, "organization": org, "maintenance": maint, "diversity": div}


# ---------------- narrative (deterministic) ----------------
def observations(user: dict, summary: dict, scores: dict, strongest: list[dict]) -> dict:
    n = summary["original_repos"]
    strengths: list[str] = []
    weaknesses: list[str] = []
    recs: list[str] = []
    skills: list[str] = []
    intern: list[str] = []

    if n == 0:
        weaknesses.append("No public original repositories were found, so there is nothing to assess yet.")
        recs.append("Publish 2-3 of your best projects (even coursework) with clear README files.")
        intern.append("Recruiters cannot judge code they cannot see. Private work is invisible to this analysis, "
                      "so link a portfolio or push selected projects publicly.")
        return {"strengths": strengths, "weaknesses": weaknesses, "recommendations": recs,
                "skill_observations": skills, "internship_readiness": intern}

    if summary["languages"]:
        top = ", ".join(f"{k} ({v})" for k, v in list(summary["languages"].items())[:4])
        skills.append(f"Primary languages across original repositories: {top} (counted by repo, not by lines of code).")
    for t in list(summary["topics"])[:6]:
        skills.append(f"Topic tag used: {t}")
    if not summary["languages"]:
        skills.append("No primary language was detected in the repositories.")
    skills.append("Languages are inferred from GitHub's language detection and show what is *present*, not how well it is used.")

    doc, org, maint = scores["documentation"], scores["organization"], scores["maintenance"]
    if doc is not None:
        if doc >= 70:
            strengths.append(f"READMEs checked are generally well documented (average rubric score {doc}/100).")
        elif doc >= 40:
            strengths.append(f"READMEs exist and are partly informative (average {doc}/100).")
        else:
            weaknesses.append(f"READMEs checked are thin or missing key sections (average {doc}/100).")
            recs.append("For each pinned project add: what it does, a screenshot, how to install, how to run, and the tech stack.")
    else:
        weaknesses.append("No README could be retrieved for the sampled repositories.")
    if (summary["pct_with_description"] or 0) >= 80:
        strengths.append("Most repositories have a short description.")
    else:
        weaknesses.append(f"Only {summary['pct_with_description']}% of original repositories have a description.")
        recs.append("Add a one-line description to every public repository.")
    if (summary["pct_with_topics"] or 0) < 40:
        recs.append("Add topics (e.g. python, fastapi, machine-learning) so projects are discoverable and their stack is clear.")
    if (summary["pct_with_license"] or 0) < 30:
        recs.append("Add a license (MIT is common) to projects you want others to reuse.")
    if maint >= 40:
        strengths.append("Several repositories were updated in the last six months, which shows ongoing activity.")
    elif summary["active_recent"] == 0:
        weaknesses.append("No original repository was updated in the last six months.")
        recs.append("Spend a few hours improving one existing project (tests, README, bug fixes) so the profile shows current work.")
    if summary["dormant"] and summary["dormant"] >= max(2, n // 2):
        recs.append("Archive or hide abandoned experiments, and pin your best 3-6 repositories.")
    if summary["diversity_level"].startswith("Focused"):
        weaknesses.append("Projects use a single language. That can be a fine focus, but breadth of tools is not shown.")
        recs.append("Consider one project that adds a different layer (e.g. a database, API, or front end) to show range.")
    elif summary["diversity_level"].startswith("Broad"):
        strengths.append("Projects span several languages or technologies.")
    if summary["forked_repos"] > summary["original_repos"]:
        weaknesses.append("Most repositories are forks, which do not show your own work. Forks are excluded from the scoring.")
    if not user.get("bio"):
        recs.append("Add a short bio stating your focus and what you are looking for.")
    if not summary["has_profile_readme_repo"]:
        recs.append(f"Create a profile README (a repo named '{user['login']}') introducing yourself and linking your best projects.")
    if not user.get("blog") and not user.get("email"):
        recs.append("Add a contact link (portfolio, LinkedIn or public email) to your profile.")

    well = [s for s in strongest if s["strength_score"] >= 50]
    if well:
        strengths.append(f"{len(well)} repositor{'y' if len(well) == 1 else 'ies'} combine documentation, recency and structure well.")
    if len(well) >= 2 and (doc or 0) >= 50:
        intern.append("A reviewer opening this profile can find at least two documented projects to discuss, which is helpful for internship screening.")
    elif well:
        intern.append("There is one project a reviewer can evaluate readily. Bringing a second one up to the same standard would strengthen the profile.")
    else:
        intern.append("No repository currently stands out as easy for a reviewer to evaluate. Improve one project's README and tests first.")
    if summary["active_recent"] == 0:
        intern.append("Recent activity is not visible. Consider showing current learning through a small, regularly updated project.")
    intern.append("These are observations about what is visible on GitHub only. Internship decisions also depend on skills, "
                  "interviews, private or team work, and fit, none of which this tool can see.")
    return {"strengths": strengths, "weaknesses": weaknesses, "recommendations": recs[:10],
            "skill_observations": skills, "internship_readiness": intern}


# ---------------- single repository deep dive ----------------
def repo_structure(contents: list[dict] | None) -> dict:
    if contents is None:
        return {"retrieved": False, "found": [], "missing": [], "top_level": []}
    names = {c.get("name", "").lower() for c in contents}
    dirs = {c.get("name", "").lower() for c in contents if c.get("type") == "dir"}
    checks = {
        "README": any(n.startswith("readme") for n in names),
        "License file": any(n.startswith("license") or n.startswith("copying") for n in names),
        ".gitignore": ".gitignore" in names,
        "Dependency file (requirements/package.json/pyproject/etc.)": bool(names & {
            "requirements.txt", "package.json", "pyproject.toml", "pipfile", "pom.xml", "build.gradle", "cargo.toml", "go.mod", "gemfile", "composer.json"}),
        "Tests folder or test files": bool(dirs & {"test", "tests", "__tests__", "spec"}) or any(n.startswith("test_") or n.endswith(".test.js") for n in names),
        "Source folder": bool(dirs & {"src", "app", "lib", "backend", "frontend", "server", "client", "pkg", "cmd"}),
        "CI configuration (.github folder)": ".github" in dirs or ".travis.yml" in names or ".gitlab-ci.yml" in names,
        "Docker support": "dockerfile" in names or "docker-compose.yml" in names,
    }
    return {"retrieved": True, "found": [k for k, v in checks.items() if v], "missing": [k for k, v in checks.items() if not v],
            "top_level": sorted(c.get("name", "") for c in contents)[:40]}


def commit_summary(commits: list[dict] | None, participation: dict | None) -> dict:
    out: dict = {"recent_commits_retrieved": commits is not None, "weekly_activity_retrieved": participation is not None}
    if commits is not None:
        out["recent_commit_count_sampled"] = len(commits)
        msgs = [((c.get("commit") or {}).get("message") or "").split("\n")[0] for c in commits]
        out["sample_messages"] = [m[:100] for m in msgs[:8]]
        vague = [m for m in msgs if m.strip().lower() in {"update", "updates", "fix", "changes", "commit", "initial commit", "."} or len(m.strip()) < 4]
        out["vague_message_ratio"] = round(len(vague) / len(msgs), 2) if msgs else None
        dates = [((c.get("commit") or {}).get("author") or {}).get("date") for c in commits]
        dates = [d for d in dates if d]
        out["latest_commit_date"] = max(dates) if dates else None
        out["distinct_commit_days_in_sample"] = len({d[:10] for d in dates})
    if participation is not None:
        weekly = participation.get("all") or []
        out["commits_last_52_weeks"] = sum(weekly)
        out["active_weeks_last_52"] = sum(1 for w in weekly if w > 0)
        out["weekly_series"] = weekly
    return out
