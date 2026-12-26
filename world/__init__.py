"""Simulated company systems. Owner: Sanjay. Interface: contract/world_api.py."""
from contract.fake_world import FakeWorld

_worlds: dict = {}


def open_world(sandbox_id: str | None = None):
    # Stand-in. Sanjay: return your real World here and delete the import above.
    return _worlds.setdefault(sandbox_id, FakeWorld(sandbox_id))
