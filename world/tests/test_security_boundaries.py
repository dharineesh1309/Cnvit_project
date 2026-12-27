"""Regression tests for SQLite isolation and delivery boundaries."""
import threading
from concurrent.futures import ThreadPoolExecutor

from contract.models import FraudStep
import world


def test_active_sandbox_is_not_evicted(tmp_path, monkeypatch):
    monkeypatch.setattr(world, "DATA", tmp_path)
    monkeypatch.setattr(world, "_worlds", {})
    monkeypatch.setattr(world, "MAX_SANDBOXES", 2)
    first = world.open_world("first")
    world.open_world("second")
    with first._db() as db:
        world.open_world("third")
        assert (tmp_path / "sandbox_first.sqlite").exists()
        assert not (tmp_path / "sandbox_second.sqlite").exists()
        assert db.execute("SELECT COUNT(*) FROM payments").fetchone()[0] > 0


def test_truncated_search_is_not_reported_as_complete(tmp_path, monkeypatch):
    monkeypatch.setattr(world, "DATA", tmp_path)
    monkeypatch.setattr(world, "_worlds", {})
    w = world.open_world("search")
    with w._db() as db:
        for i in range(21):
            db.execute("""INSERT INTO evidence
                SELECT ?, tool, system, summary, json_set(data, '$.text', 'uniquemarker'),
                employee_id, account_id, device_id, vendor_id, at, start, end
                FROM evidence WHERE tool='search_messages' LIMIT 1""", (f"test:{i}",))
    result = w.lookup("search_messages", {"query": "uniquemarker"})
    assert not result.ok and "narrow" in result.error
    assert not result.records


def test_amount_outside_sqlite_range_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(world, "DATA", tmp_path)
    monkeypatch.setattr(world, "_worlds", {})
    w = world.open_world("amount")
    result = w.apply_fraud_step(FraudStep(kind="CREATE_PAYMENT", person_id="E-01",
        as_account="ravi.k", device_id="LT-07", vendor_id="V-01", amount=2**63))
    assert not result.ok


def test_slow_webhook_does_not_block_writes(tmp_path, monkeypatch):
    monkeypatch.setattr(world, "DATA", tmp_path)
    monkeypatch.setattr(world, "_worlds", {})
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://example.invalid/hook")
    w = world.open_world("alert")
    entered, release = threading.Event(), threading.Event()

    class Response:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    def send(*args, **kwargs):
        entered.set()
        assert release.wait(5)
        return Response()

    monkeypatch.setattr(world.urllib.request, "urlopen", send)
    with ThreadPoolExecutor(max_workers=2) as pool:
        delivery = pool.submit(w.apply_action, "SEND_ALERT", "case", "test")
        try:
            assert entered.wait(5)
            hold = pool.submit(w.apply_action, "HOLD_PAYMENT", "P-01", "test")
            assert hold.result(timeout=2).ok
            assert not w.apply_action("SEND_ALERT", "case", "test").ok
        finally:
            release.set()
        assert delivery.result(timeout=5).ok
