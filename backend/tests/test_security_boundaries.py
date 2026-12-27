"""Regression tests for request bounds and global demo quotas."""
from backend.limits import Limits, Window


def test_chunked_body_is_bounded(client):
    chunks = iter([b"x" * 12000, b"x" * 12000])
    response = client.post("/api/sandbox", content=chunks)
    assert response.status_code == 413
    assert response.headers["x-content-type-options"] == "nosniff"


def test_invalid_length_and_normal_body(client):
    response = client.post("/api/sandbox", content=b"", headers={"content-length": "invalid"})
    assert response.status_code == 400
    assert client.post("/api/sandbox").status_code == 200


def test_spoofed_visitors_cannot_bypass_global_limit():
    limits = Limits()
    assert all(limits.allow("sandbox", str(i)) for i in range(60))
    assert not limits.allow("sandbox", "new")


def test_key_flood_does_not_erase_active_counters():
    w = Window()
    assert w.allow("login", "victim", 1, 600)
    for i in range(6000):
        w.allow("login", str(i), 1, 600)
    assert not w.allow("login", "victim", 1, 600)


def test_failed_worker_ends_stream_and_allows_retry():
    import time
    from backend.runs import Runs

    def broken():
        raise RuntimeError("private internal detail")
        yield

    failures = []
    runs = Runs()
    run = runs.start("case", broken, lambda case: None, on_failed=lambda: failures.append(True))
    for _ in range(100):
        if run.over:
            break
        time.sleep(.01)
    assert failures == [True]
    assert [e.type for e in run.events] == ["error", "done"]
    assert "private" not in run.events[0].text


def test_active_worker_cap_rejects_new_runs(monkeypatch):
    import threading
    import pytest
    import backend.runs as module
    from backend.runs import RunCapacityError, Runs

    gate = threading.Event()
    def blocked():
        gate.wait(2)
        return
        yield

    monkeypatch.setattr(module, "MAX_ACTIVE", 1)
    runs = Runs()
    runs.start("first", blocked, lambda case: None)
    try:
        with pytest.raises(RunCapacityError):
            runs.start("second", blocked, lambda case: None)
    finally:
        gate.set()


def test_decision_is_not_published_until_actions_finish(client, world, monkeypatch):
    import threading
    from backend.tests.test_limits import investigate, approve

    investigate(client)
    entered, release = threading.Event(), threading.Event()
    original = world.apply_action

    def slow(*args):
        entered.set()
        assert release.wait(5)
        return original(*args)

    monkeypatch.setattr(world, "apply_action", slow)
    responses = []
    thread = threading.Thread(target=lambda: responses.append(approve(client)))
    thread.start()
    try:
        assert entered.wait(5)
        assert client.get("/api/cases/C-P-01").json()["status"] == "AWAITING_APPROVAL"
        assert approve(client).status_code == 409
        assert client.post("/api/cases/C-P-01/investigate").status_code == 409
    finally:
        release.set()
        thread.join(5)
    assert responses[0].json()["status"] == "ACTIONED"
    assert responses[0].json()["actions"][0]["result"]["ok"]
