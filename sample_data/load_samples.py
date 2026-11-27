"""Load the sample resume, internships, scam posting and LinkedIn profile into a RUNNING backend through its API.
Usage: python sample_data/load_samples.py [--base-url http://127.0.0.1:8000]
Nothing here is fake analytics: each file is submitted to the real analysers and the results are stored like any other analysis."""
import argparse
from pathlib import Path

import requests

HERE = Path(__file__).parent


def post(base, path, body):
    r = requests.post(base + path, json=body, timeout=60)
    print(f"{path:28} -> {r.status_code}", "" if r.ok else r.text[:200])
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    base = ap.parse_args().base_url.rstrip("/")
    read = lambda n: (HERE / n).read_text(encoding="utf-8")  # noqa: E731
    post(base, "/api/resume/analyze", {"resume_text": read("resume.txt"), "use_ai": False})
    post(base, "/api/internship/analyze", {"title": "GenAI Intern", "company": "Sample Co", "description": read("internship_genai.txt")})
    post(base, "/api/internship/analyze", {"title": "Python Developer Intern", "company": "Sample Co", "description": read("internship_python.txt")})
    post(base, "/api/scam/analyze", {"job_description": read("suspicious_job.txt"), "use_ai_summary": False})
    post(base, "/api/linkedin/analyze", {"profile_text": read("linkedin_profile.txt"), "target_role": "AI Engineer", "use_ai": False})
    post(base, "/api/skills/verify", {"target_role": "GenAI Engineer"})
    post(base, "/api/gap/analyze", {"target_role": "GenAI Engineer"})
    post(base, "/api/readiness/simulate", {"target_role": "GenAI Engineer"})
    post(base, "/api/roadmap/generate", {"target_role": "GenAI Engineer", "weeks": 6, "hours_per_week": 10, "use_ai": False})
    print("Done. Interview and assessment data need an AI key and your own answers (Adaptive Interviewer page); GitHub needs a real username.")


if __name__ == "__main__":
    main()
