"""Unit tests for the API. The database is replaced with a fake `query` function,
so these run anywhere (CI included) without MySQL."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app as api  # noqa: E402

STUDENTS = [
    {"id": 1, "name": "Alice", "major": "Computer Science", "gpa": 3.85},
    {"id": 2, "name": "Bob", "major": "Biology", "gpa": 3.10},
]


@pytest.fixture
def client(monkeypatch):
    calls = []

    def fake_query(sql, params=(), one=False):
        calls.append((sql, params))
        if "COUNT(*) AS total" in sql:
            return {"total": 2, "avg_gpa": 3.475, "highest_gpa": 3.85,
                    "lowest_gpa": 3.10, "major_count": 2}
        if "SELECT 1" in sql:
            return {"ok": 1}
        return STUDENTS

    monkeypatch.setattr(api, "query", fake_query)
    api.app.config["TESTING"] = True
    with api.app.test_client() as c:
        c.calls = calls
        yield c


def test_health_does_not_touch_db(client):
    assert client.get("/health").get_json() == {"status": "ok"}
    assert client.calls == []


def test_ready_checks_db(client):
    assert client.get("/ready").status_code == 200
    assert len(client.calls) == 1


def test_students_list(client):
    body = client.get("/students").get_json()
    assert [s["name"] for s in body] == ["Alice", "Bob"]
    assert body[0]["gpa"] == 3.85


def test_major_filter_is_parameterized(client):
    client.get("/students?major=Biology'; DROP TABLE students;--")
    sql, params = client.calls[-1]
    assert "%s" in sql and params == ("Biology'; DROP TABLE students;--",)


@pytest.mark.parametrize("raw, expected", [("5", 5), ("0", 1), ("-3", 1), ("5000", 100)])
def test_top_limit_is_clamped(client, raw, expected):
    client.get(f"/students/top?limit={raw}")
    assert client.calls[-1][1] == (expected,)


def test_summary(client):
    body = client.get("/analytics/summary").get_json()
    assert body["total_students"] == 2 and body["major_count"] == 2


def test_db_error_returns_503(monkeypatch):
    def broken(*a, **k):
        raise api.Error("connection refused")

    monkeypatch.setattr(api, "query", broken)
    with api.app.test_client() as c:
        resp = c.get("/students")
    assert resp.status_code == 503
    assert resp.get_json() == {"error": "database unavailable"}
