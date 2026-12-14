"""Shared fixtures. Tests never touch the network."""

from __future__ import annotations

from pathlib import Path

import pytest

from fx_pipeline.config import Settings

from helpers import CURRENCIES, URL

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def synthetic_csv() -> Path:
    return FIXTURES / "synthetic_rates.csv"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        source_url=URL,
        currencies=CURRENCIES,
        alert_threshold_pct=3.0,
        data_path=tmp_path / "data" / "rates.csv",
        docs_dir=tmp_path / "docs",
        alert_path=tmp_path / "build" / "alert.md",
        retries=1,
    )
