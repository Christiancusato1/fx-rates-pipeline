from __future__ import annotations

from pathlib import Path

import pytest

from fx_pipeline import cli, pipeline
from fx_pipeline.config import Settings
from fx_pipeline.fetch import FetchError


def test_report_command_renders_synthetic_history(tmp_path: Path, synthetic_csv: Path) -> None:
    code = cli.main(["report", "--data", str(synthetic_csv), "--docs-dir", str(tmp_path)])
    assert code == 0
    assert "2026-02-14" in (tmp_path / "SUMMARY.md").read_text()
    assert (tmp_path / "index.html").exists()


def test_run_command_returns_1_on_fetch_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(settings: Settings, client: object) -> None:
        raise FetchError("provider down")

    monkeypatch.setattr(pipeline, "run", boom)
    assert cli.main(["run", "--data", str(tmp_path / "rates.csv")]) == 1


def test_cli_flags_override_settings() -> None:
    args = cli.build_parser().parse_args(["run", "--threshold", "1.5", "--data", "x.csv"])
    settings = cli.apply_overrides(Settings(), args)
    assert settings.alert_threshold_pct == 1.5
    assert settings.data_path == Path("x.csv")
    assert settings.docs_dir == Path("docs")
