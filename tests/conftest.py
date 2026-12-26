import pytest


@pytest.fixture(autouse=True)
def nothing_is_sent_to_langfuse(monkeypatch):
    """Your .env may have real keys. The tests must not fill your Langfuse with invented runs."""
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
