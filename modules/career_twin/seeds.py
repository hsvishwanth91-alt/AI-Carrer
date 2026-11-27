"""Curated project and task templates used when AI is off or unavailable. Fixed text, so results are reproducible.
Each project names the skills it exercises; the service picks the ones that cover the user's actual gaps."""
from __future__ import annotations

EVIDENCE = ["Public GitHub repository with a README (purpose, setup, usage)", "At least one automated test", "A measurable result stated in the README"]

SEEDS: list[dict] = [
    {"title": "Document Q&A bot with source citations", "skills": ["rag", "embeddings", "vector databases", "llms"], "hours": 20, "difficulty": "applied",
     "pitch": "Answer questions about a set of PDFs and show which passage each answer came from, so users can verify it.",
     "deliverables": ["Chunking + embedding pipeline", "Vector index with retrieval", "Answers that cite their source passages", "A small evaluation set with a hit-rate result"], "evidence": EVIDENCE},
    {"title": "Prompt regression test harness", "skills": ["prompt engineering", "model evaluation", "llms", "testing"], "hours": 12, "difficulty": "applied",
     "pitch": "Keep a file of test prompts with expected properties and score every prompt change so quality never silently drops.",
     "deliverables": ["20+ test cases in a data file", "Automatic scoring script", "Before/after report for two prompt versions"], "evidence": EVIDENCE},
    {"title": "Tool-using research agent", "skills": ["ai agents", "llms", "rest apis", "python"], "hours": 22, "difficulty": "advanced",
     "pitch": "An agent that decides when to call a search or calculator tool, logs each step, and stops safely after a step limit.",
     "deliverables": ["Two or more callable tools", "Step log of decisions", "Safety limits and error handling", "Demo transcript"], "evidence": EVIDENCE},
    {"title": "REST API with tests and Docker", "skills": ["fastapi", "rest apis", "testing", "docker", "git"], "hours": 14, "difficulty": "foundation",
     "pitch": "A small CRUD service (for example a study-planner) with validation, automated tests and a one-command container run.",
     "deliverables": ["CRUD endpoints with input validation", "Pytest suite", "Dockerfile and run instructions", "Auto-generated API docs screenshot"], "evidence": EVIDENCE},
    {"title": "SQL analytics dashboard on a public dataset", "skills": ["sql", "data analysis", "data visualization", "pandas"], "hours": 14, "difficulty": "foundation",
     "pitch": "Load an open dataset into SQLite, answer five business questions with SQL, and chart the findings.",
     "deliverables": ["Schema and load script", "Five documented SQL queries", "Charts with a short written insight each"], "evidence": EVIDENCE},
    {"title": "Model comparison with proper evaluation", "skills": ["machine learning", "model evaluation", "pandas", "numpy"], "hours": 14, "difficulty": "applied",
     "pitch": "Compare three models on one dataset using cross-validation and the right metric, and explain which you would ship and why.",
     "deliverables": ["Reproducible notebook or script", "Cross-validated metrics table", "Error analysis of 10 wrong predictions"], "evidence": EVIDENCE},
    {"title": "Image classifier with a served prediction API", "skills": ["deep learning", "pytorch", "fastapi", "mlops"], "hours": 24, "difficulty": "advanced",
     "pitch": "Fine-tune a small pretrained network and expose it through an API that returns a label and confidence.",
     "deliverables": ["Training script with logged metrics", "Saved model and inference endpoint", "Confusion matrix and accuracy report"], "evidence": EVIDENCE},
    {"title": "Text classification with an error report", "skills": ["nlp", "machine learning", "model evaluation", "python"], "hours": 12, "difficulty": "applied",
     "pitch": "Classify support messages by topic with a classical baseline, then analyse which categories confuse the model.",
     "deliverables": ["Baseline model", "Per-class precision and recall", "List of misclassified examples with causes"], "evidence": EVIDENCE},
    {"title": "CI pipeline for an existing project", "skills": ["ci/cd", "testing", "git", "docker"], "hours": 8, "difficulty": "foundation",
     "pitch": "Add automated tests and a container build to one of your current repositories so every push is checked.",
     "deliverables": ["Workflow file that runs tests", "Container build step", "Status badge in the README"], "evidence": EVIDENCE},
    {"title": "Interactive data app", "skills": ["streamlit", "pandas", "data visualization", "python"], "hours": 10, "difficulty": "foundation",
     "pitch": "Turn a dataset you care about into a small web app with filters and charts that a non-technical person can use.",
     "deliverables": ["Deployed or screenshot-documented app", "At least two interactive filters", "README explaining the dataset"], "evidence": EVIDENCE},
    {"title": "Full-stack task tracker", "skills": ["react", "node.js", "rest apis", "sql", "javascript"], "hours": 24, "difficulty": "applied",
     "pitch": "A responsive task app with sign-in-free local data, a real API and a relational database.",
     "deliverables": ["React front end with 3 screens", "API with validation", "Database schema and seed data"], "evidence": EVIDENCE},
    {"title": "Cloud-deployed API", "skills": ["aws", "docker", "fastapi", "linux"], "hours": 12, "difficulty": "applied",
     "pitch": "Deploy a small API to a free-tier cloud service and document the setup so someone else can repeat it.",
     "deliverables": ["Running public URL (or screenshots)", "Deployment notes", "Basic health-check endpoint"], "evidence": EVIDENCE},
    {"title": "Algorithm visualiser", "skills": ["data structures", "algorithms", "python", "testing"], "hours": 12, "difficulty": "foundation",
     "pitch": "Implement five core algorithms with tests and a step-by-step trace that shows how each one works.",
     "deliverables": ["Five tested implementations", "Complexity notes", "Step trace output for each"], "evidence": EVIDENCE},
    {"title": "LLM app with LangChain and a vector store", "skills": ["langchain", "vector databases", "llms", "embeddings"], "hours": 18, "difficulty": "applied",
     "pitch": "A study assistant that chains retrieval, a prompt template and an LLM call, with the chain steps visible to the user.",
     "deliverables": ["Chain with retrieval and prompt template", "Visible intermediate steps", "Three example conversations"], "evidence": EVIDENCE},
]

LEARN = {
    "rag": "Read one introduction to retrieval-augmented generation, then write a half-page note: what is retrieved, what is generated, and where it can go wrong.",
    "docker": "Follow the official 'get started' guide, then containerise any script you already have and run it with one command.",
    "fastapi": "Work through the official FastAPI tutorial up to request bodies and validation, building the example yourself.",
    "sql": "Complete a SQL tutorial covering SELECT, JOIN, GROUP BY and subqueries; save your solved exercises in a repository.",
    "git": "Practise branching, merging and a pull request on a throw-away repository until you can do it without notes.",
    "testing": "Learn pytest basics (assertions, fixtures, parametrize) and write tests for one function you already wrote.",
}
BUILD = {
    "rag": "Build a 100-line script that answers questions from 3 text files using embeddings and shows the retrieved passages.",
    "docker": "Write a Dockerfile for one of your projects and document the exact commands to build and run it in the README.",
    "fastapi": "Add two validated endpoints and an automated test to a small FastAPI app and commit it with a README.",
    "sql": "Design a 3-table schema for a topic you like, load sample data, and answer 3 questions with queries saved in a file.",
    "git": "Contribute a documented change to one of your repositories through a branch and a pull request.",
    "testing": "Add at least five meaningful tests to an existing project and report the pass result in the README.",
}


def learn_text(skill: str) -> str:
    return LEARN.get(skill, f"Study one reputable beginner resource on {skill} and write five bullet notes in your own words: what it is, when to use it, and one common mistake.")


def build_text(skill: str) -> str:
    return BUILD.get(skill, f"Build a small, focused demo that uses {skill}; keep it under 150 lines, add a README that shows how to run it and what it demonstrates.")


def generic_idea(skill: str) -> dict:
    return {"title": f"Focused {skill} showcase project", "pitch": f"A small, finished project whose only goal is to show real, working use of {skill}.",
            "skills": [skill], "also_uses": [], "deliverables": [f"Working demo of {skill}", "README with setup and usage", "One automated test"],
            "evidence_to_show": EVIDENCE, "estimated_hours": 10, "difficulty": "foundation", "builds_on": None, "source": "template"}
