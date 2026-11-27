"""Canonical skill vocabulary shared by resume, internship, verification, readiness and roadmap modules.

Each canonical skill has aliases. Matching is whole-word and case-insensitive, so 'java' never matches 'javascript'.
This is a fixed vocabulary: skills outside it are not detected (documented limitation)."""
from __future__ import annotations

import re

SKILLS: dict[str, list[str]] = {
    "python": ["python", "python3"], "java": ["java"], "javascript": ["javascript", "js", "es6"], "typescript": ["typescript"],
    "c++": ["c++"], "c#": ["c#"], "go": ["golang"], "sql": ["sql", "mysql", "postgresql", "postgres", "sqlite", "t-sql"],
    "mongodb": ["mongodb", "mongo"], "html/css": ["html", "css", "html5", "css3"], "react": ["react", "react.js", "reactjs"],
    "node.js": ["node.js", "nodejs", "node"], "fastapi": ["fastapi"], "flask": ["flask"], "django": ["django"],
    "rest apis": ["rest api", "rest apis", "restful", "rest"], "git": ["git", "github", "gitlab"],
    "docker": ["docker", "containerization", "containers"], "kubernetes": ["kubernetes", "k8s"],
    "linux": ["linux", "bash", "shell scripting"], "aws": ["aws", "amazon web services", "ec2", "s3"],
    "azure": ["azure"], "gcp": ["gcp", "google cloud"], "ci/cd": ["ci/cd", "github actions", "jenkins", "continuous integration"],
    "testing": ["pytest", "unit test", "unit tests", "unit testing", "unittest", "test-driven", "tdd"],
    "data structures": ["data structures", "dsa"], "algorithms": ["algorithms", "algorithm design", "dsa"],
    "pandas": ["pandas"], "numpy": ["numpy"], "data analysis": ["data analysis", "data analytics", "eda", "exploratory data analysis"],
    "data visualization": ["matplotlib", "seaborn", "plotly", "power bi", "tableau", "data visualization", "data visualisation"],
    "machine learning": ["machine learning", "ml", "scikit-learn", "sklearn", "xgboost", "supervised learning"],
    "deep learning": ["deep learning", "neural network", "neural networks", "cnn", "rnn", "lstm"],
    "pytorch": ["pytorch", "torch"], "tensorflow": ["tensorflow", "keras"], "nlp": ["nlp", "natural language processing", "text classification"],
    "computer vision": ["computer vision", "opencv", "image classification", "object detection"],
    "llms": ["llm", "llms", "large language model", "large language models", "gpt", "gemini", "claude", "openai api", "chatgpt"],
    "prompt engineering": ["prompt engineering", "prompt design", "prompting", "prompts"],
    "rag": ["rag", "retrieval augmented generation", "retrieval-augmented generation"],
    "embeddings": ["embeddings", "embedding", "sentence-transformers", "sentence transformers"],
    "vector databases": ["vector database", "vector databases", "vector db", "faiss", "pinecone", "chroma", "chromadb", "weaviate", "qdrant"],
    "langchain": ["langchain", "llamaindex", "llama-index"], "hugging face": ["hugging face", "huggingface", "transformers"],
    "fine-tuning": ["fine-tuning", "fine tuning", "finetuning", "lora", "peft"],
    "ai agents": ["ai agents", "agentic", "tool calling", "function calling", "multi-agent"],
    "model evaluation": ["model evaluation", "evaluation metrics", "precision and recall", "f1 score", "cross-validation", "benchmarking"],
    "mlops": ["mlops", "mlflow", "model deployment", "model serving", "dvc"],
    "streamlit": ["streamlit", "gradio"], "databases": ["database design", "orm", "sqlalchemy", "normalization"],
    "system design": ["system design", "microservices", "scalability"], "agile": ["agile", "scrum", "kanban"],
    "excel": ["excel", "spreadsheets"],
}

_PATTERNS: dict[str, re.Pattern] = {}
for _canon, _aliases in SKILLS.items():
    _alt = "|".join(re.escape(a) for a in sorted(set(_aliases + [_canon]), key=len, reverse=True))
    _PATTERNS[_canon] = re.compile(r"(?<![a-z0-9+#.])(?:" + _alt + r")(?![a-z0-9+#])", re.I)


def find_skills(text: str) -> list[str]:
    """Canonical skills mentioned in `text`, in vocabulary order."""
    if not text:
        return []
    return [c for c, pat in _PATTERNS.items() if pat.search(text)]


def canonical(name: str) -> str | None:
    """Map a user-typed skill/topic to its canonical name, or None if it is not in the vocabulary."""
    n = (name or "").strip().lower()
    if n in SKILLS:
        return n
    found = find_skills(n)
    return found[0] if len(found) == 1 else None
