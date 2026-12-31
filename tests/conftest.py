from types import SimpleNamespace

import pytest

import personal


@pytest.fixture(autouse=True)
def browser_store(monkeypatch):
    """AppTest mocks the v2 registry and can't run JavaScript. Simulate one browser per test."""
    storage = {}

    def bridge(*, data, **kwargs):
        if "write" in data:
            storage.update(data["profile"])
        snapshot = {"id": "initial", "profile": storage.copy()} if data["load"] else None
        return SimpleNamespace(snapshot=snapshot)

    monkeypatch.setattr(personal, "_bridge", bridge)
    return storage
