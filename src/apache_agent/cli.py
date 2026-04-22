"""CLI entrypoint for apache-agent."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import yaml

from .reconcile import Reconciler

DEFAULT_CONFIG = "/etc/apache-agent/desired-state.yaml"
DEFAULT_SITES_AVAILABLE = "/etc/apache2/sites-available"
DEFAULT_SITES_ENABLED = "/etc/apache2/sites-enabled"
DEFAULT_STATE_FILE = "/var/lib/apache-agent/state.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="apache-agent",
        description=(
            "Reconcile Apache virtual host + reverse proxy config from a desired-state YAML file."
        ),
    )
    parser.add_argument(
        "--config",
        default=DEFAULT_CONFIG,
        help=f"Desired-state YAML path (default: {DEFAULT_CONFIG}).",
    )
    parser.add_argument(
        "--sites-available",
        default=DEFAULT_SITES_AVAILABLE,
        help=f"Apache sites-available path (default: {DEFAULT_SITES_AVAILABLE}).",
    )
    parser.add_argument(
        "--sites-enabled",
        default=DEFAULT_SITES_ENABLED,
        help=f"Apache sites-enabled path (default: {DEFAULT_SITES_ENABLED}).",
    )
    parser.add_argument(
        "--state-file",
        default=DEFAULT_STATE_FILE,
        help=f"State fingerprint file path (default: {DEFAULT_STATE_FILE}).",
    )
    parser.add_argument(
        "--apachectl",
        default="apachectl",
        help="Path to apachectl binary (default: apachectl).",
    )
    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=30,
        help="Loop interval for daemon mode (default: 30).",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run one reconciliation cycle and exit.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute and report changes without writing files or reloading Apache.",
    )
    parser.add_argument(
        "--prune-unmanaged",
        action="store_true",
        help=(
            "Delete managed files no longer declared in desired state "
            "(files beginning with apache-agent-)."
        ),
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        help="Logging level (default: INFO).",
    )
    return parser


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def run_once(args: argparse.Namespace) -> int:
    config_path = Path(args.config)
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError("config root must be a mapping")

    apache_paths = data.get("apache_paths")
    if apache_paths is None:
        apache_paths = {}
    if not isinstance(apache_paths, dict):
        raise ValueError("apache_paths must be a mapping")

    apache_paths["sites_available"] = args.sites_available
    apache_paths["sites_enabled"] = args.sites_enabled
    apache_paths["apachectl"] = args.apachectl
    data["apache_paths"] = apache_paths

    runtime_config = config_path
    if (
        apache_paths.get("sites_available") != args.sites_available
        or apache_paths.get("sites_enabled") != args.sites_enabled
        or apache_paths.get("apachectl") != args.apachectl
    ):
        runtime_config = config_path
    if True:
        runtime_config = Path("/tmp/apache-agent-runtime-config.yaml")
        runtime_config.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    reconciler = Reconciler(
        config_path=runtime_config,
        state_file=Path(args.state_file),
        dry_run=args.dry_run,
    )
    result = reconciler.reconcile_once(prune_unmanaged=args.prune_unmanaged)
    logging.info("reconcile finished changed=%s", result.changed)
    for message in result.messages:
        logging.info("%s", message)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(args.log_level)

    if args.once:
        return run_once(args)

    logging.info(
        "starting daemon loop config=%s interval=%ss", args.config, args.interval_seconds
    )
    while True:
        try:
            run_once(args)
        except Exception:  # pragma: no cover - defensive daemon behavior
            logging.exception("reconcile iteration failed")
        time.sleep(args.interval_seconds)


if __name__ == "__main__":
    sys.exit(main())
