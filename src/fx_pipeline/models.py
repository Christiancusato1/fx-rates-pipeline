"""Core value objects shared across the pipeline."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Snapshot:
    """One validated daily response from the rates provider.

    ``rates`` maps an ISO 4217 code to units of that currency per one unit of ``base``.
    """

    date: dt.date
    base: str
    rates: dict[str, float]
    provider_updated_at: dt.datetime


@dataclass(frozen=True, slots=True)
class RateRecord:
    """A single row of the CSV history."""

    date: dt.date
    base: str
    currency: str
    rate: float

    @property
    def key(self) -> tuple[dt.date, str, str]:
        """Natural key used to keep the history idempotent."""
        return (self.date, self.base, self.currency)
