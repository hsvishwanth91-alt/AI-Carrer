import re

from pydantic import BaseModel, Field, field_validator


class ScamRequest(BaseModel):
    job_description: str = Field(..., min_length=20, max_length=20000)
    company_name: str = Field("", max_length=200)
    recruiter_contact: str = Field("", max_length=500)
    application_url: str = Field("", max_length=2000)
    use_ai_summary: bool = True

    @field_validator("job_description")
    @classmethod
    def _desc(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 20:
            raise ValueError("Please paste at least a couple of sentences of the job description.")
        return v

    @field_validator("company_name", "recruiter_contact")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("application_url")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip()
        if not v:
            return v
        if re.search(r"\s", v):
            raise ValueError("The application URL must not contain spaces.")
        if re.match(r"^[a-z][a-z0-9+.\-]*:", v, re.I) and not re.match(r"^https?://", v, re.I):
            raise ValueError("Only http:// or https:// links are accepted (the link is never opened).")
        return v


class SignalOut(BaseModel):
    id: str
    title: str
    category: str
    points: int
    explanation: str
    evidence: list[str]


class ScamReport(BaseModel):
    analysis_id: int | None = None
    risk_score: int
    risk_category: str
    signals: list[SignalOut]
    scoring_breakdown: dict
    verified_facts: list[str]          # always empty unless a real verification is added later
    observed_details: list[str]        # things read from the input (not verified)
    unverified_notes: list[str]
    verification_steps: list[str]
    final_assessment: str
    uncertainty: list[str]
    ai_summary: str | None = None
    ai_summary_status: str
    disclaimer: str
