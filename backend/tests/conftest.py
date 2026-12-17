"""Shared test setup."""
import pytest


@pytest.fixture(autouse=True)
def no_real_api_keys(monkeypatch):
    """Tests must never call real paid/quota'd APIs or print real keys in failure output.
    app.traffic loads .env at import, so remove the TomTom key for every test; tests
    that need one pass key="KEY" explicitly."""
    monkeypatch.delenv("TOMTOM_API_KEY", raising=False)
