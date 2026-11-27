from pydantic import BaseModel, Field, field_validator


class GitHubRequest(BaseModel):
    username: str = Field("", max_length=300, description="GitHub username or public profile URL")
    repo_url: str = Field("", max_length=300, description="Optional repository URL for a detailed review")
    use_ai_summary: bool = True

    @field_validator("username", "repo_url")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class RepoCard(BaseModel):
    name: str
    url: str
    description: str | None
    language: str | None
    stars: int
    forks: int
    last_push_days_ago: int | None
    maintenance: str
    readme_score: int | None
    readme_level: str | None
    strength_score: int
    strengths: list[str]


class RetrievalLedger(BaseModel):
    retrieved: list[str]
    not_retrieved: list[str]
    api_calls: int
    rate_limit_remaining: int | None
    authenticated: bool


class GitHubReport(BaseModel):
    analysis_id: int | None = None
    username: str
    profile: dict
    summary: dict
    indicator_scores: dict          # documentation/organization/maintenance/diversity (0-100 or null)
    indicator_notes: str
    strongest_repositories: list[RepoCard]
    all_repositories: list[RepoCard]
    documentation_assessment: str
    diversity_analysis: str
    skill_observations: list[str]
    strengths: list[str]
    weaknesses: list[str]
    recommendations: list[str]
    internship_readiness: list[str]
    repo_detail: dict | None = None
    data_access: RetrievalLedger
    limitations: list[str]
    ai_summary: str | None = None
    ai_summary_status: str
