"""The analysis queue: the server puts each exam in Redis and a worker (Celery) analyses them in turn. Used by the
server inside the desktop app, which starts both (standalone.py).

The app sees no difference: its request waits for the result. Redis only passes things on. An exam is deleted once
analysed or when its request gives up, a result once read, and both expire by themselves if a program crashes. Celery's
messages and logs carry a random id, never a file name, which can contain a patient's.
"""
from __future__ import annotations

import json
import logging
import uuid
from functools import cache

from celery import Celery
from django.conf import settings
from kombu.exceptions import OperationalError
from redis import Redis
from redis.exceptions import RedisError

from tala.api import container, errors, presenters
from tala.breast.domain.model import Laterality, View, ViewLabel

log = logging.getLogger("tala")

# The app gives up after 3 minutes, sending included (client/lib/features/breast/data/tala_api.dart): answer before.
WAIT_SECONDS = 170
UNREAD_RESULT_SECONDS = 30

app = Celery("tala", broker=settings.REDIS_URL)
app.conf.update(
    task_ignore_result=True,  # the result goes straight to the request that waits for it
    broker_connection_retry_on_startup=True,
)


@cache
def connection() -> Redis:
    # Longer than the wait for a result: by default, redis-py gives up on an answer after 5 seconds.
    return Redis.from_url(settings.REDIS_URL, socket_timeout=WAIT_SECONDS + 10)


def _exam_key(job: str) -> str:
    return f"tala:exam:{job}"


def _result_key(job: str) -> str:
    return f"tala:result:{job}"


def analyse_files(uploads: list[tuple[str, bytes]], labels: dict[int, ViewLabel]) -> tuple[int, dict]:
    """HTTP status and body of the answer, as the worker prepared them."""
    request = {"names": [name for name, _ in uploads],
               "labels": {i: [label.laterality, label.view] for i, label in labels.items()}}
    return _submit(request, [data for _, data in uploads])


def prepare_images(uploads: list[tuple[str, bytes]], labels: dict[int, ViewLabel]) -> tuple[int, list[dict]]:
    """Anonymised copies, for TALA Central. In the worker, which already holds the libraries that read DICOM files."""
    request = {"names": [name for name, _ in uploads], "prepare": True,
               "labels": {i: [label.laterality, label.view] for i, label in labels.items()}}
    return _submit(request, [data for _, data in uploads])


def analyse_demo_case(case_id: str) -> tuple[int, dict]:
    return _submit({"demo_case": case_id}, [])


def _submit(request: dict, files: list[bytes]) -> tuple[int, dict]:
    job = uuid.uuid4().hex
    try:
        redis = connection()
        try:
            with redis.pipeline() as pipe:  # all at once, so that nothing can stay without an expiry
                pipe.hset(_exam_key(job), "request", json.dumps(request))
                for i, data in enumerate(files):
                    pipe.hset(_exam_key(job), f"file{i}", data)
                pipe.expire(_exam_key(job), WAIT_SECONDS)
                pipe.execute()
            analyse.delay(job)
            answer = redis.blpop([_result_key(job)], timeout=WAIT_SECONDS)
        finally:
            redis.delete(_exam_key(job))  # if we gave up, the worker will skip it
    except (RedisError, OperationalError) as exc:
        log.error("The queue does not work: %s", exc)
        raise errors.Unavailable("Le serveur ne peut pas lancer d'analyse pour le moment. Réessayez dans une minute. "
                                 "Si cela continue, prévenez la personne qui s'en occupe.") from exc
    if answer is None:
        log.error("No result after %d s: too many exams waiting, or the worker is stopped", WAIT_SECONDS)
        raise errors.Unavailable("Le serveur a trop d'analyses en attente. Réessayez dans quelques minutes. "
                                 "Si cela continue, prévenez la personne qui s'en occupe.")
    status, body = json.loads(answer[1])
    return status, body


@app.task(name="tala.analyse")
def analyse(job: str) -> None:
    redis = connection()
    exam = redis.hgetall(_exam_key(job))
    if not exam:
        log.info("Exam %s skipped: nobody is waiting for it any more", job)
        return
    with redis.pipeline() as pipe:
        pipe.rpush(_result_key(job), json.dumps(_answer(exam)))
        pipe.expire(_result_key(job), UNREAD_RESULT_SECONDS)
        pipe.delete(_exam_key(job))
        pipe.execute()


def _answer(exam: dict[bytes, bytes]) -> tuple[int, dict]:
    try:
        request = json.loads(exam[b"request"])
        use_cases = container.use_cases()
        if "demo_case" in request:
            report = use_cases.demo_cases.execute(request["demo_case"])
        else:
            uploads = [(name, exam[b"file%d" % i]) for i, name in enumerate(request["names"])]
            labels = {int(i): ViewLabel(Laterality(side), View(view)) for i, (side, view) in request["labels"].items()}
            if request.get("prepare"):
                return 200, container.prepare_images(uploads, labels)
            report = use_cases.analyze.execute(uploads, labels)
        return 200, presenters.analysis(report)
    except Exception as exc:
        known = errors.answer(exc)
        if known is None:
            log.exception("Analysis failed")
        return known or (500, errors.SERVER_ERROR)
