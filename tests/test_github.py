import pytest
import requests

from modules.github_analyzer import analysis, service
from modules.github_analyzer.client import (GitHubClient, GitHubInputError, GitHubNotFound, GitHubRateLimited,
                                            GitHubUnavailable, parse_target)
from modules.github_analyzer.schemas import GitHubRequest
from tests.helpers import GOOD_README, FakeGitHubSession, FakeResp, iso


def client(**ov):
    s = FakeGitHubSession(ov)
    return GitHubClient(session=s), s


# ---- input parsing / invalid usernames ----
@pytest.mark.parametrize("raw,expected", [("octo", ("octo", None)), ("@octo", ("octo", None)),
                                          ("https://github.com/octo", ("octo", None)),
                                          ("github.com/octo/api-proj", ("octo", "api-proj")),
                                          ("https://github.com/octo/api-proj.git", ("octo", "api-proj"))])
def test_parse_valid(raw, expected):
    assert parse_target(raw) == expected


@pytest.mark.parametrize("raw", ["", "  ", "-bad", "bad-", "a--b", "has space", "x" * 40, "oct!o",
                                 "https://gitlab.com/octo", "https://github.com/settings", "https://github.com/"])
def test_parse_invalid(raw):
    with pytest.raises(GitHubInputError):
        parse_target(raw)


def test_repo_url_must_match_user():
    assert parse_target("octo", "https://github.com/octo/api-proj") == ("octo", "api-proj")
    with pytest.raises(GitHubInputError):
        parse_target("octo", "https://github.com/someone/else")
    with pytest.raises(GitHubInputError):
        parse_target("octo", "https://github.com/octo")


# ---- API response handling ----
def test_missing_user_raises_not_found():
    c, _ = client(**{"/users/octo": FakeResp(404, {})})
    with pytest.raises(GitHubNotFound):
        service.analyze(GitHubRequest(username="octo"), c)


def test_rate_limit_message_and_token_hint():
    resp = FakeResp(403, {}, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1900000000"})
    c, _ = client(**{"/users/octo": resp})
    with pytest.raises(GitHubRateLimited) as e:
        c.get_user("octo")
    assert "rate limit" in str(e.value).lower() and "GITHUB_TOKEN" in str(e.value) and e.value.reset_at


def test_429_and_authenticated_message_has_no_hint():
    c = GitHubClient(token="secret-token", session=FakeGitHubSession({"/users/octo": FakeResp(429, {})}))
    with pytest.raises(GitHubRateLimited) as e:
        c.get_user("octo")
    assert "secret-token" not in str(e.value) and "Add a free" not in str(e.value)


def test_403_without_rate_limit_is_unavailable_not_rate_limited():
    c, _ = client(**{"/users/octo": FakeResp(403, {}, {"X-RateLimit-Remaining": "10"})})
    with pytest.raises(GitHubUnavailable):
        c.get_user("octo")


@pytest.mark.parametrize("exc", [requests.Timeout("t"), requests.ConnectionError("c")])
def test_network_errors_become_unavailable(exc):
    c, _ = client(**{"/users/octo": exc})
    with pytest.raises(GitHubUnavailable):
        c.get_user("octo")


def test_server_error_and_bad_json_and_bad_token():
    for resp in (FakeResp(503, {}), FakeResp(200, ValueError("x")), FakeResp(401, {})):
        c, _ = client(**{"/users/octo": resp})
        with pytest.raises(GitHubUnavailable):
            c.get_user("octo")


def test_token_only_in_authorization_header_and_works_without_one():
    s = FakeGitHubSession()
    GitHubClient(token="tok123", session=s).get_user("octo")
    assert s.last_headers["Authorization"] == "Bearer tok123"
    s2 = FakeGitHubSession()
    GitHubClient(session=s2).get_user("octo")
    assert "Authorization" not in s2.last_headers


def test_all_requests_target_official_api_only():
    c, s = client()
    service.analyze(GitHubRequest(username="octo", repo_url="https://github.com/octo/api-proj"), c)
    assert s.requested and all(u.startswith("https://api.github.com/") for u in s.requested)


# ---- full analysis with mocked data ----
def test_full_profile_analysis():
    c, _ = client()
    r = service.analyze(GitHubRequest(username="https://github.com/octo"), c)
    assert r.summary["original_repos"] == 2 and r.summary["forked_repos"] == 1
    assert r.strongest_repositories[0].name == "api-proj"
    # a repo with no README counts as 0, so the average of (strong, missing) sits mid-range
    assert 40 <= r.indicator_scores["documentation"] <= 60
    assert r.strongest_repositories[0].readme_level == "Strong"
    assert "forked" not in [c.name for c in r.all_repositories]  # forks excluded from scoring
    assert any("README text for 1 of 2" in x for x in r.data_access.retrieved)
    assert any("no README file in: old-java" in x for x in r.data_access.retrieved)  # 404 reported honestly
    assert r.data_access.not_retrieved == []  # both original repos were checked; nothing was inaccessible
    assert r.ai_summary is None
    assert any("not treated as a measure of ability" in l or "not a measure of ability" in l for l in r.limitations)


def test_detail_mode_reports_structure_and_commit_caveat():
    c, _ = client()
    r = service.analyze(GitHubRequest(username="octo", repo_url="https://github.com/octo/api-proj"), c)
    d = r.repo_detail
    assert d["available"] and "Tests folder or test files" in d["structure"]["found"]
    assert d["commits"]["commits_last_52_weeks"] == 14 and d["commits"]["vague_message_ratio"] == 0.5
    assert "not skill" in d["commit_caveat"]


def test_partial_report_when_rate_limited_midway():
    c, _ = client(**{"/repos/octo/api-proj/readme": FakeResp(403, {}, {"X-RateLimit-Remaining": "0"})})
    r = service.analyze(GitHubRequest(username="octo"), c)
    assert r.summary["readmes_checked"] == 0
    assert any("rate limit" in x.lower() for x in r.data_access.not_retrieved)
    assert "No README" in r.documentation_assessment


def test_missing_detail_repo_is_reported_not_fatal():
    c, _ = client(**{"/repos/octo/ghost": FakeResp(404, {})})
    r = service.analyze(GitHubRequest(username="octo", repo_url="https://github.com/octo/ghost"), c)
    assert r.repo_detail["available"] is False
    assert any("ghost" in x for x in r.data_access.not_retrieved)


def test_empty_profile_gives_honest_output():
    c, _ = client(**{"/users/octo/repos": FakeResp(200, [])})
    r = service.analyze(GitHubRequest(username="octo"), c)
    assert r.summary["original_repos"] == 0
    assert all(v is None for v in r.indicator_scores.values())
    assert r.weaknesses and "No public original repositories" in r.weaknesses[0]


# ---- analysis helpers ----
def test_readme_rubric():
    assert analysis.readme_quality(None)["level"] == "Missing"
    assert analysis.readme_quality("# Hi")["level"] == "Weak"
    good = analysis.readme_quality(GOOD_README)
    assert good["level"] == "Strong" and good["score"] >= 70


def test_stars_do_not_dominate_strength():
    base = {"description": "d", "pushed_at": iso(5), "created_at": iso(80), "size": 100}
    famous = {**base, "stargazers_count": 100000}
    plain = {**base, "stargazers_count": 0}
    assert analysis.repo_strength(famous, None)[0] - analysis.repo_strength(plain, None)[0] <= 5


def test_maintenance_buckets():
    assert analysis.repo_maintenance({"pushed_at": iso(5)})["status"].startswith("Active")
    assert analysis.repo_maintenance({"pushed_at": iso(200)})["status"].startswith("Recently")
    assert analysis.repo_maintenance({"pushed_at": iso(700)})["status"].startswith("Dormant")
    assert analysis.repo_maintenance({"pushed_at": iso(5), "archived": True})["status"] == "Archived"
    assert analysis.repo_maintenance({})["status"] == "Unknown"
