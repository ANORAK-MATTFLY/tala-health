import threading

from tala.shared.background import Background


def test_a_failure_does_not_stop_the_work_and_it_can_be_asked_for_sooner(caplog):
    turns, done = [], threading.Semaphore(0)

    def work():
        turns.append(1)
        done.release()
        if len(turns) == 1:
            raise RuntimeError("no internet")

    background = Background(3600, "Nothing could be sent")
    background.start(work)
    assert done.acquire(timeout=10)
    for _ in range(2):
        background.soon()
        assert done.acquire(timeout=10)
    assert "Nothing could be sent" in caplog.text
