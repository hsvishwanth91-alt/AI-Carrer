"""Shared fakes for Stage 3 tests. No live network access anywhere."""
import base64
from datetime import datetime, timedelta, timezone

import requests

NOW = datetime.now(timezone.utc)


def make_text_pdf(text: str) -> bytes:
    """Create a small text-only PDF for deterministic local upload tests."""
    lines = [line[:120] for line in text.splitlines() or [text]]
    escaped = "\\n".join(line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in lines)
    stream = ("BT /F1 10 Tf 72 760 Td 14 TL (" + escaped.replace("\\n", ") Tj T* (") + ") Tj ET").encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode("ascii"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)


def iso(days_ago: int) -> str:
    return (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeResp:
    def __init__(self, status=200, data=None, headers=None):
        self.status_code = status
        self._data = data
        self.headers = {"X-RateLimit-Remaining": "50", "X-RateLimit-Limit": "60", **(headers or {})}

    def json(self):
        if isinstance(self._data, Exception):
            raise ValueError("bad json")
        return self._data


GOOD_README = ("# API\n\nThis project is a REST API for managing tasks. " + "It supports many features. " * 12 +
               "\n## Installation\npip install -r requirements.txt\n## Usage\n```bash\nuvicorn app:app\n```\n"
               "## Features\n![s](a.png)\nhttps://example.com\n")

REPOS = [
    {"name": "api-proj", "html_url": "https://github.com/octo/api-proj", "description": "A REST API", "language": "Python",
     "stargazers_count": 3, "forks_count": 1, "fork": False, "pushed_at": iso(10), "created_at": iso(100), "size": 300,
     "topics": ["fastapi"], "license": {"spdx_id": "MIT"}, "archived": False},
    {"name": "old-java", "html_url": "https://github.com/octo/old-java", "description": None, "language": "Java",
     "stargazers_count": 0, "forks_count": 0, "fork": False, "pushed_at": iso(800), "created_at": iso(900), "size": 10,
     "topics": [], "license": None, "archived": False},
    {"name": "forked", "html_url": "u", "description": "x", "language": "C", "stargazers_count": 900, "forks_count": 5,
     "fork": True, "pushed_at": iso(5), "created_at": iso(50), "size": 99, "topics": [], "license": None},
]


class FakeGitHubSession:
    """Routes by URL like api.github.com. `overrides` maps a URL suffix to a FakeResp or an exception."""

    def __init__(self, overrides=None):
        self.overrides = overrides or {}
        self.requested: list[str] = []

    def get(self, url, headers=None, params=None, timeout=None):
        self.requested.append(url)
        self.last_headers = headers
        for suffix, val in self.overrides.items():
            if url.endswith(suffix):
                if isinstance(val, Exception):
                    raise val
                return val
        if url.endswith("/users/octo"):
            return FakeResp(200, {"login": "octo", "name": "Octo Cat", "bio": None, "public_repos": 3, "followers": 2})
        if url.endswith("/users/octo/repos"):
            return FakeResp(200, REPOS)
        if url.endswith("/repos/octo/api-proj/readme"):
            return FakeResp(200, {"encoding": "base64", "content": base64.b64encode(GOOD_README.encode()).decode()})
        if url.endswith("/repos/octo/api-proj"):
            return FakeResp(200, REPOS[0])
        if url.endswith("/languages"):
            return FakeResp(200, {"Python": 9000, "HTML": 1000})
        if url.endswith("/contents"):
            return FakeResp(200, [{"name": "README.md", "type": "file"}, {"name": "tests", "type": "dir"},
                                  {"name": "requirements.txt", "type": "file"}, {"name": "src", "type": "dir"}])
        if url.endswith("/commits"):
            return FakeResp(200, [{"commit": {"message": "Add auth\n\nbody", "author": {"date": iso(3)}}},
                                  {"commit": {"message": "update", "author": {"date": iso(4)}}}])
        if url.endswith("/stats/participation"):
            return FakeResp(200, {"all": [0] * 40 + [3, 0, 2, 1, 0, 4, 0, 0, 1, 2, 0, 1]})
        return FakeResp(404, {})


TIMEOUT = requests.Timeout("slow")
