from __future__ import annotations

from pathlib import Path

import pytest

from fx_pipeline.config import DEFAULT_CURRENCIES, Settings


def test_defaults_when_env_is_empty() -> None:
    settings = Settings.from_env({})
    assert settings.currencies == DEFAULT_CURRENCIES
    assert "VES" in settings.currencies
    assert settings.alert_threshold_pct == 3.0


def test_env_overrides() -> None:
    settings = Settings.from_env(
        {
            "FX_CURRENCIES": " ves, cop ,",
            "FX_ALERT_THRESHOLD_PCT": "2.5",
            "FX_DATA_PATH": "/tmp/r.csv",
            "FX_RETRIES": "5",
        }
    )
    assert settings.currencies == ("VES", "COP")
    assert settings.alert_threshold_pct == 2.5
    assert settings.data_path == Path("/tmp/r.csv")
    assert settings.retries == 5


def test_invalid_currency_codes_are_rejected() -> None:
    with pytest.raises(ValueError, match="DOLLAR"):
        Settings.from_env({"FX_CURRENCIES": "VES,DOLLAR"})
