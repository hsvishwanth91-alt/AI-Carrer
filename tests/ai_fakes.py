"""Scripted fake LLM for Stage 2/4 tests. It answers according to the 'TASK:' marker the services put in every prompt,
so tests exercise real parsing/validation code without any network or API key."""
import json

from ai_engine.base import AIResponse, LLMProvider
from ai_engine.errors import AIRequestError

GOOD_SCORES = {"technical_correctness": 8, "reasoning_problem_solving": 7, "clarity_explanation": 8, "depth_completeness": 6}
WEAK_SCORES = {"technical_correctness": 3, "reasoning_problem_solving": 3, "clarity_explanation": 4, "depth_completeness": 2}


def evaluation(scores):
    return {"scores": scores, "rationale": {k: f"why {k}" for k in scores}, "strengths": ["clear structure"], "weaknesses": ["missed edge cases"],
            "improvements": ["mention trade-offs"], "model_answer": "A model answer.", "summary": "ok"}


class ScriptedAI(LLMProvider):
    name, model, is_configured = "scripted", "scripted-1", True

    def __init__(self, scores=None, fail_tasks=(), bad_json_tasks=()):
        self.scores = scores or GOOD_SCORES
        self.fail_tasks, self.bad_json_tasks = set(fail_tasks), set(bad_json_tasks)
        self.prompts: list[str] = []
        self.counter = 0

    def generate(self, prompt, *, system=None, temperature=0.2, json_mode=False):
        self.prompts.append(prompt)
        task = prompt.split("TASK:")[1].split("\n")[0].strip() if "TASK:" in prompt else "other"
        if task in self.fail_tasks:
            raise AIRequestError("scripted failure")
        if task in self.bad_json_tasks:
            return AIResponse("not json at all", self.name, self.model, 1)
        self.counter += 1
        if task == "generate_questions":
            n = int(prompt.split("Number of questions:")[1].split("\n")[0])
            topics = eval(prompt.split("Topics:")[1].split("\n")[0])  # noqa: S307 - test-only, our own prompt
            data = {"questions": [{"topic": topics[i % len(topics)], "question": f"AI question {self.counter}.{i} about {topics[i % len(topics)]}?"} for i in range(n)]}
        elif task == "evaluate_answer":
            data = evaluation(self.scores)
        elif task == "hint":
            data = {"hint": "Think about the core trade-off."}
        elif task == "followup":
            data = {"question": f"Follow-up {self.counter}: can you go deeper on your weakest point?"}
        elif task == "other" and "Rewrite each week" in prompt:
            data = {"weeks": [{"week": 1, "coding_task": "AI rewritten coding task that extends your RAG chatbot project.", "mini_project": "AI rewritten mini project text for week one."}]}
        elif task == "other" and "suggestions" in prompt:
            data = {"suggestions": ["Add metrics to project one."]}
        else:
            data = {}
        return AIResponse(json.dumps(data), self.name, self.model, 1)
