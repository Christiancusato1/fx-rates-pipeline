"""Command-line entrypoint: ``fx-pipeline run`` and ``fx-pipeline report``."""

from __future__ import annotations

import argparse
import dataclasses
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

import httpx

from fx_pipeline import __version__, pipeline
from fx_pipeline.config import Settings
from fx_pipeline.fetch import FetchError

log = logging.getLogger("fx_pipeline")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data", type=Path, help="CSV history path (env FX_DATA_PATH)")
    common.add_argument("--docs-dir", type=Path, help="Report output dir (env FX_DOCS_DIR)")
    common.add_argument(
        "--threshold", type=float, help="Alert threshold in %% (env FX_ALERT_THRESHOLD_PCT)"
    )

    parser = argparse.ArgumentParser(
        prog="fx-pipeline", description="Track USD exchange rates for LATAM currencies."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help="Debug logging")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", parents=[common], help="Fetch, store, report and evaluate alerts")
    sub.add_parser("report", parents=[common], help="Rebuild dashboard and summary only")
    return parser


def apply_overrides(settings: Settings, args: argparse.Namespace) -> Settings:
    overrides = {
        "data_path": args.data,
        "docs_dir": args.docs_dir,
        "alert_threshold_pct": args.threshold,
    }
    return dataclasses.replace(settings, **{k: v for k, v in overrides.items() if v is not None})


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    settings = apply_overrides(Settings.from_env(), args)

    if args.command == "report":
        metrics = pipeline.report(settings)
        log.info("Report written to %s for %d currencies", settings.docs_dir, len(metrics))
        return 0

    try:
        with httpx.Client(timeout=settings.timeout_s, follow_redirects=True) as client:
            result = pipeline.run(settings, client)
    except FetchError as exc:
        log.error("Fetch failed: %s", exc)
        return 1

    log.info(
        "Provider date %s: %d new row(s) written to %s",
        result.snapshot.date,
        len(result.written),
        settings.data_path,
    )
    if result.alerts:
        log.warning("%d alert(s) written to %s", len(result.alerts), settings.alert_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
