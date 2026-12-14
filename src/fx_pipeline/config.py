"""Runtime configuration, read from environment variables with sensible defaults."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_SOURCE_URL = "https://open.er-api.com/v6/latest/USD"
DEFAULT_CURRENCIES = ("VES", "COP", "ARS", "BRL", "MXN", "CLP", "PEN", "EUR")


@dataclass(frozen=True, slots=True)
class Settings:
    source_url: str = DEFAULT_SOURCE_URL
    currencies: tuple[str, ...] = DEFAULT_CURRENCIES
    alert_threshold_pct: float = 3.0
    data_path: Path = Path("data/rates.csv")
    docs_dir: Path = Path("docs")
    alert_path: Path = Path("build/alert.md")
    timeout_s: float = 10.0
    retries: int = 3

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Build settings from ``FX_*`` environment variables."""
        env = os.environ if env is None else env
        defaults = cls()
        currencies = env.get("FX_CURRENCIES")
        return cls(
            source_url=env.get("FX_SOURCE_URL", defaults.source_url),
            currencies=_parse_currencies(currencies) if currencies else defaults.currencies,
            alert_threshold_pct=float(
                env.get("FX_ALERT_THRESHOLD_PCT", defaults.alert_threshold_pct)
            ),
            data_path=Path(env.get("FX_DATA_PATH", defaults.data_path)),
            docs_dir=Path(env.get("FX_DOCS_DIR", defaults.docs_dir)),
            alert_path=Path(env.get("FX_ALERT_PATH", defaults.alert_path)),
            timeout_s=float(env.get("FX_TIMEOUT_S", defaults.timeout_s)),
            retries=int(env.get("FX_RETRIES", defaults.retries)),
        )


def _parse_currencies(raw: str) -> tuple[str, ...]:
    codes = tuple(code.strip().upper() for code in raw.split(",") if code.strip())
    invalid = [code for code in codes if len(code) != 3 or not code.isalpha()]
    if invalid:
        raise ValueError(f"Invalid currency codes in FX_CURRENCIES: {', '.join(invalid)}")
    return codes
