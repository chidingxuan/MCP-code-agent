import pytest


@pytest.fixture(autouse=True)
def audit_log_path(tmp_path, monkeypatch):
    """Keep test events out of the user's audit log."""
    path = tmp_path / "runtime" / "audit.jsonl"
    monkeypatch.setattr("agent.hooks.AUDIT_LOG_PATH", path)
    return path
