"""The server with its queue: same answers as without, and nothing left in Redis. Real Celery and Redis: see
packaging/smoke_test.py."""
import json
import logging

import fakeredis
import pytest
from django.test import Client
from redis.exceptions import ConnectionError as NoRedis

from tala.accounts import service
from tala.accounts.models import Role, Session
from tala.api import container, queue
from tala.api.container import UseCases
from tala.breast.application.analyze import AnalyzeMammograms, RunDemoCase
from tala.breast.infrastructure.demo_cases import FileSystemDemoCaseCatalog
from tala.exams.models import Exam
from tests.api.test_http import upload
from tests.fakes import FakeCatalog, FakeDecoder, FakeDetector, policy


@pytest.fixture
def redis(monkeypatch):
    server = fakeredis.FakeRedis()
    monkeypatch.setattr(queue, "connection", lambda: server)
    return server


@pytest.fixture
def client(monkeypatch, db, settings_override, redis):
    """The task runs at once, in place of a worker."""
    detector = FakeDetector()
    detector.scores = {"L1.dcm": 0.9, "L2.dcm": 0.7}
    analyze = AnalyzeMammograms(FakeDecoder(), detector, policy(0.5))
    use_cases = UseCases(analyze, RunDemoCase(FakeCatalog(), analyze))
    monkeypatch.setattr(container, "use_cases", lambda: use_cases)
    queue.app.conf.task_always_eager = True
    settings_override(REDIS_URL="redis://queue.invalid")
    token = Session.open(service.create("HGR Kinshasa", "4826", Role.DOCTOR, by="test"))
    yield Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {token}"}, raise_request_exception=False)
    queue.app.conf.task_always_eager = False


def answers(client):
    def without_identifier(body):  # made at random for each analysis
        return {key: value for key, value in body.items() if key != "exam"}

    return [(res.status_code, without_identifier(res.json())) for res in (
        upload(client, "L1.dcm", "L2.dcm", "bad.txt"),
        upload(client, "L1.dcm", "a.png"),
        upload(client, "a.png", labels=json.dumps({"0": {"side": "R", "view": "CC"}})),
        upload(client, "bad.txt"),
        upload(client, *[f"L{i}.dcm" for i in range(5)]),
        client.post("/api/breast/demo-cases/A/analyses"),
        client.post("/api/breast/demo-cases/Z/analyses"),
    )]


def test_same_answers_as_without_a_queue_and_nothing_stays_in_redis(client, redis, settings_override):
    queued = answers(client)
    assert [status for status, _ in queued] == [200, 422, 200, 422, 422, 200, 404]
    assert redis.keys() == []
    assert Exam.objects.count() == 2  # kept, also when the worker analyses them; not the demo case
    settings_override(REDIS_URL=None)
    assert queued == answers(client)


def test_a_failure_in_the_worker_is_a_500_without_its_details(client, redis, monkeypatch):
    def broken():
        raise RuntimeError("secret detail")

    monkeypatch.setattr(container, "use_cases", broken)
    res = upload(client, "L1.dcm")
    assert res.status_code == 500
    assert res.json() == {"detail": {"message": "Erreur du serveur. Réessayez."}}
    assert redis.keys() == []


def test_gives_up_when_no_worker_answers_and_deletes_the_images(client, redis, monkeypatch):
    waiting = []
    monkeypatch.setattr(queue, "WAIT_SECONDS", 1)
    monkeypatch.setattr(queue.analyse, "delay", lambda job: waiting.append((job, redis.ttl(f"tala:exam:{job}"))))
    res = upload(client, "L1.dcm")
    assert res.status_code == 503
    assert "trop d'analyses en attente" in res.json()["detail"]["message"]
    [(job, ttl)] = waiting
    assert 0 < ttl <= 1  # would expire even if this server had crashed
    assert redis.keys() == []
    queue.analyse(job)  # a worker that comes back later skips it
    assert redis.keys() == []


def test_says_so_when_redis_is_stopped(client, monkeypatch):
    def stopped():
        raise NoRedis("refused")

    monkeypatch.setattr(queue, "connection", stopped)
    res = upload(client, "L1.dcm")
    assert res.status_code == 503
    assert "Réessayez dans une minute" in res.json()["detail"]["message"]


def test_file_names_are_neither_logged_nor_sent_through_celery(client, monkeypatch, caplog):
    sent, delay = [], queue.analyse.delay
    monkeypatch.setattr(queue.analyse, "delay", lambda *args: (sent.append(args), delay(*args)))
    with caplog.at_level(logging.DEBUG):
        upload(client, "L_MUKENDI_CC.dcm")
    assert len(sent) == 1
    assert "MUKENDI" not in str(sent) + caplog.text


def test_lists_the_demo_cases_without_loading_the_model(client, monkeypatch):
    def loads_the_model():
        raise AssertionError("loaded the model")

    monkeypatch.setattr(container, "use_cases", loads_the_model)
    monkeypatch.setattr(FileSystemDemoCaseCatalog, "list", lambda self: [FakeCatalog().case])
    assert [c["id"] for c in client.get("/api/breast/demo-cases").json()] == ["A"]
