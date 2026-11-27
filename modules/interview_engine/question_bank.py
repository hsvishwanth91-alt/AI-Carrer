"""Offline question bank. Used ONLY to generate questions when no AI key is configured (answers still need AI to be evaluated).
Entries are (difficulty, question)."""
from __future__ import annotations

BANK: dict[str, list[tuple[str, str]]] = {
    "python": [("beginner", "What is the difference between a list and a tuple in Python, and when would you choose each?"),
               ("intermediate", "Explain how Python generators work and give a case where they are better than building a list."),
               ("advanced", "How does the GIL affect multithreaded Python programs, and what would you use for CPU-bound versus I/O-bound work?")],
    "machine learning": [("beginner", "What is overfitting and how can you detect and reduce it?"),
                         ("intermediate", "Explain precision, recall and F1. When would you prefer recall over precision?"),
                         ("advanced", "You have a model with 99% accuracy on an imbalanced dataset that performs poorly in production. How do you diagnose and fix it?")],
    "deep learning": [("beginner", "What does backpropagation do in training a neural network?"),
                      ("intermediate", "Why do we use activation functions such as ReLU, and what problem can ReLU have?"),
                      ("advanced", "Explain vanishing gradients and two techniques that mitigate them.")],
    "llms": [("beginner", "What is a large language model and what does 'tokens' mean in that context?"),
             ("intermediate", "What causes LLM hallucinations and what practical steps reduce them in an application?"),
             ("advanced", "Compare fine-tuning, RAG and prompt engineering for adding domain knowledge to an LLM application. When do you choose each?")],
    "rag": [("beginner", "What is Retrieval-Augmented Generation and what problem does it solve?"),
            ("intermediate", "How would you choose a chunking strategy for a RAG system over technical documents?"),
            ("advanced", "How would you evaluate and improve the retrieval quality of a RAG pipeline in production?")],
    "prompt engineering": [("beginner", "Name three techniques for writing better prompts and explain why they help."),
                           ("intermediate", "How would you get an LLM to return reliably structured JSON in an application?"),
                           ("advanced", "How do you defend an LLM application against prompt injection from user-supplied content?")],
    "embeddings": [("intermediate", "What is an embedding and how is similarity between two embeddings measured?")],
    "vector databases": [("intermediate", "What does a vector database do differently from a relational database, and what is approximate nearest neighbour search?")],
    "rest apis": [("beginner", "What is the difference between GET, POST, PUT and DELETE, and what makes an endpoint idempotent?"),
                  ("intermediate", "How would you design error handling and status codes for a REST API?")],
    "fastapi": [("beginner", "What are Pydantic models used for in FastAPI?"),
                ("intermediate", "How does dependency injection work in FastAPI, and why is it useful for testing?")],
    "sql": [("beginner", "Explain the difference between INNER JOIN and LEFT JOIN with an example."),
            ("intermediate", "What is an index, and what are the trade-offs of adding one?")],
    "git": [("beginner", "What is the difference between git merge and git rebase?")],
    "docker": [("beginner", "What is the difference between a Docker image and a container?"),
               ("intermediate", "How would you reduce the size of a Docker image for a Python service?")],
    "data structures": [("beginner", "When would you use a hash map instead of a list, and what is the time complexity of lookup in each?"),
                        ("intermediate", "Explain how you would detect a cycle in a linked list.")],
    "algorithms": [("beginner", "What is Big-O notation and why does it matter?")],
    "testing": [("beginner", "What is the difference between a unit test and an integration test?"),
                ("intermediate", "How do you test code that calls an external API without making real network calls?")],
    "model evaluation": [("intermediate", "How do you evaluate a classification model beyond accuracy, and why use cross-validation?")],
    "pytorch": [("intermediate", "Describe the structure of a basic PyTorch training loop.")],
    "pandas": [("beginner", "How do you handle missing values in a pandas DataFrame? Name two approaches and trade-offs.")],
    "nlp": [("intermediate", "What is the difference between bag-of-words/TF-IDF representations and contextual embeddings?")],
    "ai agents": [("intermediate", "What is an LLM agent with tool calling, and what can go wrong when you let it act autonomously?")],
}


def pick(topic: str, difficulty: str, asked: set[str]) -> tuple[str, str] | None:
    """(question, difficulty_used) closest to the requested difficulty that has not been asked yet."""
    entries = [(d, q) for d, q in BANK.get(topic, []) if q not in asked]
    if not entries:
        return None
    order = ["beginner", "intermediate", "advanced"]
    target = order.index(difficulty) if difficulty in order else 1
    d, q = min(entries, key=lambda e: abs(order.index(e[0]) - target))
    return q, d


def has_topic(topic: str) -> bool:
    return topic in BANK
