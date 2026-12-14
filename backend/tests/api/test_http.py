import pytest
from fastapi.testclient import TestClient

from tala.api.app import UseCases, create_app
from tala.breast.application.analyze import AnalyzeMammograms, RunDemoCase
from tala.shared.config import Settings
from tests.fakes import FakeCatalog, FakeDecoder, FakeDetector, policy


@pytest.fixture
def client():
    detector = FakeDetector()
    detector.scores = {"L1.dcm": 0.9, "L2.dcm": 0.7}
    analyze = AnalyzeMammograms(FakeDecoder(), detector, policy(0.5))
    app = create_app(Settings.from_env(), UseCases(analyze, RunDemoCase(FakeCatalog(), analyze)))
    return TestClient(app)


def test_serves_the_frontend(client):
    assert "TALA" in client.get("/").text
    assert client.get("/css/app.css").status_code == 200


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_analysis_returns_views_verdicts_and_evaluation(client):
    res = client.post("/api/breast/analyses", files=[("files", ("L1.dcm", b"x")), ("files", ("L2.dcm", b"x"))])
    assert res.status_code == 200
    body = res.json()
    assert [r["cancer"] for r in body["results"]] == [0.9, 0.7]
    assert body["breasts"] == [{"side": "L", "views": 2, "score": pytest.approx(0.8), "flagged": True,
                                "names": ["L1.dcm", "L2.dcm"], "cancer_rate_in_study": None}]
    assert body["evaluation"]["threshold"] == 0.5
    assert body["results"][0]["overlay"].startswith("data:image/png;base64,")


def test_unreadable_upload_gives_a_422_with_reasons(client):
    res = client.post("/api/breast/analyses", files=[("files", ("bad.txt", b"x"))])
    assert res.status_code == 422
    assert res.json()["detail"]["files"] == [{"name": "bad.txt", "problem": "illisible"}]


def test_demo_cases(client):
    assert [c["id"] for c in client.get("/api/breast/demo-cases").json()] == ["A"]
    body = client.post("/api/breast/demo-cases/A/analyses").json()
    assert body["case"]["truth"]["label"] == "Malignant"
    assert client.post("/api/breast/demo-cases/Z/analyses").status_code == 404
