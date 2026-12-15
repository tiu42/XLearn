from fastapi.testclient import TestClient

from xlearn_core.main import app

client = TestClient(app)


def test_health() -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_unknown_route_is_problem_json() -> None:
    res = client.get("/does-not-exist")
    assert res.status_code == 404
    assert res.headers["content-type"] == "application/problem+json"
    body = res.json()
    assert body["code"] == "NOT_FOUND"
    assert len(body["traceId"]) == 32
