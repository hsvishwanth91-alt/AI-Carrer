import pytest

from database.db import init_db
from database.repository import Repository


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "r.db"
    init_db(path)
    return Repository(path)


def test_save_and_get_roundtrip(repo):
    aid = repo.save_analysis("resume", "My resume", {"skills": ["Python"]}, score=72.5)
    got = repo.get_analysis(aid)
    assert got["payload"] == {"skills": ["Python"]}
    assert got["score"] == 72.5


def test_list_filters_by_module_newest_first(repo):
    repo.save_analysis("resume", "a", {})
    repo.save_analysis("scam", "b", {})
    repo.save_analysis("resume", "c", {})
    titles = [r["title"] for r in repo.list_analyses(module="resume")]
    assert titles == ["c", "a"]


def test_module_stats_uses_latest_scored(repo):
    repo.save_analysis("scam", "x", {}, score=10)
    repo.save_analysis("scam", "y", {}, score=80)
    repo.save_analysis("scam", "z", {})  # unscored does not hide the latest score
    stats = repo.module_stats()
    assert stats["scam"] == {"count": 3, "latest_score": 80}


def test_delete_and_validation(repo):
    aid = repo.save_analysis("gap", "t", {})
    assert repo.delete_analysis(aid) is True
    assert repo.delete_analysis(aid) is False
    with pytest.raises(ValueError):
        repo.save_analysis("", "t", {})
