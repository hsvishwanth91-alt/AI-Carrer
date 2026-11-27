"""Thin client for the official GitHub REST API (https://api.github.com).

* Works without a token (60 requests/hour). A token, if configured in .env, is sent only in the
  Authorization header and is never logged, returned or stored.
* Every failure is mapped to a typed exception with a message safe to show to the user.
"""
from __future__ import annotations

import base64
import logging
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)
API = "https://api.github.com"
USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
RESERVED_PATHS = {"orgs", "settings", "login", "about", "pricing", "features", "marketplace", "topics", "explore",
                  "sponsors", "notifications", "search", "new", "organizations", "enterprise"}


class GitHubError(Exception):
    """Base class. `str(exc)` is always user-safe."""


class GitHubInputError(GitHubError):
    pass


class GitHubNotFound(GitHubError):
    pass


class GitHubRateLimited(GitHubError):
    def __init__(self, message: str, reset_at: str | None = None):
        super().__init__(message)
        self.reset_at = reset_at


class GitHubUnavailable(GitHubError):
    pass


def parse_target(username_or_url: str, repo_url: str = "") -> tuple[str, str | None]:
    """Return (username, repo_name_or_None) from a username, profile URL or repo URL."""
    raw = (username_or_url or "").strip()
    repo_name: str | None = None
    if not raw and repo_url.strip():
        raw = repo_url.strip()
    if not raw:
        raise GitHubInputError("Enter a GitHub username or profile URL.")

    def from_url(u: str) -> tuple[str, str | None]:
        u = u if re.match(r"^https?://", u, re.I) else "https://" + u
        parsed = urlparse(u)
        host = (parsed.hostname or "").lower()
        if host not in ("github.com", "www.github.com"):
            raise GitHubInputError("Only github.com URLs are supported.")
        parts = [p for p in parsed.path.split("/") if p]
        if not parts or parts[0].lower() in RESERVED_PATHS:
            raise GitHubInputError("That URL does not point to a GitHub user profile or repository.")
        repo = parts[1].removesuffix(".git") if len(parts) > 1 else None
        return parts[0], repo

    if "/" in raw or "github.com" in raw.lower():
        user, repo_name = from_url(raw)
    else:
        user = raw.lstrip("@")
    if not USERNAME_RE.match(user):
        raise GitHubInputError(f"'{user}' is not a valid GitHub username (letters, numbers and single hyphens, max 39 characters).")

    if repo_url.strip():
        ru, rn = from_url(repo_url.strip())
        if ru.lower() != user.lower():
            raise GitHubInputError("The repository URL belongs to a different user than the username entered.")
        repo_name = rn
        if not rn:
            raise GitHubInputError("The repository URL must look like https://github.com/<user>/<repository>.")
    if repo_name is not None and not REPO_RE.match(repo_name):
        raise GitHubInputError(f"'{repo_name}' is not a valid repository name.")
    return user, repo_name


def _iso_to_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class GitHubClient:
    def __init__(self, token: str | None = None, timeout: int = 10, session: Any | None = None):
        self._token = token or None
        self.timeout = timeout
        self.session = session or requests.Session()
        self.rate_remaining: int | None = None
        self.rate_limit: int | None = None
        self.calls_made = 0

    @property
    def authenticated(self) -> bool:
        return bool(self._token)

    def _headers(self) -> dict[str, str]:
        h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
             "User-Agent": "ai-career-intelligence-platform"}
        if self._token:
            h["Authorization"] = f"Bearer {self._token}"
        return h

    def _get(self, path: str, params: dict | None = None, allow_404: bool = False,
             allow_202: bool = False) -> Any:
        url = f"{API}{path}"
        try:
            resp = self.session.get(url, headers=self._headers(), params=params, timeout=self.timeout)
        except requests.Timeout as exc:
            raise GitHubUnavailable("GitHub did not respond in time. Try again in a minute.") from exc
        except requests.RequestException as exc:
            raise GitHubUnavailable("Could not reach GitHub (network problem). Check your connection and retry.") from exc
        self.calls_made += 1
        h = getattr(resp, "headers", {}) or {}
        try:
            self.rate_remaining = int(h.get("X-RateLimit-Remaining")) if h.get("X-RateLimit-Remaining") is not None else self.rate_remaining
            self.rate_limit = int(h.get("X-RateLimit-Limit")) if h.get("X-RateLimit-Limit") is not None else self.rate_limit
        except (TypeError, ValueError):
            pass
        status = resp.status_code
        if status == 202 and allow_202:
            return None
        if status == 409 and allow_404:  # e.g. commits of an empty repository
            return None
        if status == 404:
            if allow_404:
                return None
            raise GitHubNotFound("GitHub returned 'not found'. Check the spelling; the account or repository may not exist or may be private.")
        if status in (403, 429):
            remaining = h.get("X-RateLimit-Remaining")
            if remaining == "0" or status == 429:
                reset = h.get("X-RateLimit-Reset")
                reset_at = None
                if reset and str(reset).isdigit():
                    reset_at = datetime.fromtimestamp(int(reset), tz=timezone.utc).strftime("%H:%M UTC")
                hint = " Add a free GITHUB_TOKEN to .env to raise the limit from 60 to 5000 requests/hour." if not self.authenticated else ""
                raise GitHubRateLimited(
                    "GitHub's API rate limit has been reached." + (f" It resets around {reset_at}." if reset_at else "") + hint,
                    reset_at)
            raise GitHubUnavailable("GitHub refused the request (HTTP 403). The data may be restricted.")
        if status == 401:
            raise GitHubUnavailable("GitHub rejected the configured GITHUB_TOKEN (invalid or expired). Remove it from .env to use unauthenticated access, or replace it.")
        if status >= 500:
            raise GitHubUnavailable(f"GitHub is having problems (HTTP {status}). Try again later.")
        if status >= 400:
            raise GitHubUnavailable(f"GitHub returned an unexpected error (HTTP {status}).")
        try:
            return resp.json()
        except ValueError as exc:
            raise GitHubUnavailable("GitHub returned a response that could not be read.") from exc

    # ---- endpoints ----
    def get_user(self, username: str) -> dict:
        data = self._get(f"/users/{username}")
        if not isinstance(data, dict) or "login" not in data:
            raise GitHubUnavailable("GitHub returned an unexpected profile response.")
        return data

    def list_repos(self, username: str, max_repos: int = 100) -> list[dict]:
        repos: list[dict] = []
        page = 1
        while len(repos) < max_repos:
            batch = self._get(f"/users/{username}/repos",
                              params={"per_page": min(100, max_repos), "page": page, "sort": "pushed", "type": "owner"})
            if not isinstance(batch, list):
                break
            repos.extend(batch)
            if len(batch) < min(100, max_repos):
                break
            page += 1
        return repos[:max_repos]

    def get_repo(self, owner: str, repo: str) -> dict:
        data = self._get(f"/repos/{owner}/{repo}")
        if not isinstance(data, dict) or "name" not in data:
            raise GitHubUnavailable("GitHub returned an unexpected repository response.")
        return data

    def get_readme(self, owner: str, repo: str) -> str | None:
        data = self._get(f"/repos/{owner}/{repo}/readme", allow_404=True)
        if not data:
            return None
        try:
            if data.get("encoding") == "base64":
                return base64.b64decode(data.get("content", "")).decode("utf-8", errors="replace")
            return data.get("content") or ""
        except (ValueError, AttributeError):
            return None

    def get_languages(self, owner: str, repo: str) -> dict[str, int] | None:
        data = self._get(f"/repos/{owner}/{repo}/languages", allow_404=True)
        return data if isinstance(data, dict) else None

    def get_contents(self, owner: str, repo: str, path: str = "") -> list[dict] | None:
        data = self._get(f"/repos/{owner}/{repo}/contents/{path}".rstrip("/"), allow_404=True)
        return data if isinstance(data, list) else None

    def get_recent_commits(self, owner: str, repo: str, n: int = 30) -> list[dict] | None:
        # 409 (empty repo) is treated as "no commits" by the generic error path -> handled by caller
        data = self._get(f"/repos/{owner}/{repo}/commits", params={"per_page": n}, allow_404=True)
        return data if isinstance(data, list) else None

    def get_participation(self, owner: str, repo: str) -> dict | None:
        """Weekly commit counts for the last 52 weeks. GitHub may still be computing (HTTP 202)."""
        data = self._get(f"/repos/{owner}/{repo}/stats/participation", allow_404=True, allow_202=True)
        return data if isinstance(data, dict) and "all" in data else None
