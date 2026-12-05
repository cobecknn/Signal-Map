import pytest


@pytest.fixture(autouse=True)
def no_background_forecasts(monkeypatch):
    # Tests that want background forecasts pass prepare_forecasts=True to create_app.
    monkeypatch.setenv("SIGNALMAP_PREPARE_FORECASTS", "false")
