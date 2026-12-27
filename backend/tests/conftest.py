import pytest
from fastapi.testclient import TestClient

from backend import app as app_module, service
from contract.fake_world import FakeWorld


@pytest.fixture
def world(monkeypatch):
    """These tests pin the borrowed-login story, so they use the stand-in company whatever world/ becomes."""
    w = FakeWorld()
    monkeypatch.setattr(service, "open_world", lambda sandbox_id=None: w)
    return w


@pytest.fixture
def client(world, monkeypatch):
    """The app with nothing remembered from other tests."""
    monkeypatch.setattr(app_module, "open_world", lambda sandbox_id=None: world)
    for name, fresh in (("cases", {}), ("checked", set()), ("opened", {}), ("finished", {}), ("fixes", {}), ("sandboxes", {}),
                        ("runs", app_module.Runs()), ("limits", app_module.Limits())):
        monkeypatch.setattr(app_module, name, fresh)
    return TestClient(app_module.app)
