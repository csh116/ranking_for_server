from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.error import URLError

from .history import HistoryWriteError, save_daily_ranking
from .sources.kbo_official import RankingParseError, fetch_rankings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kbo_ranking")
    subparsers = parser.add_subparsers(dest="command", required=True)

    fetch_parser = subparsers.add_parser("fetch", help="Fetch KBO team rankings as JSON.")
    fetch_parser.add_argument(
        "--output",
        "-o",
        type=Path,
        help="Write JSON to this path instead of stdout.",
    )
    record_parser = subparsers.add_parser(
        "record",
        help="Fetch live KBO team rankings and save them to data/history/{as_of}.json.",
    )
    record_parser.add_argument(
        "--history-dir",
        type=Path,
        default=Path("data/history"),
        help="Directory where daily ranking snapshots are stored.",
    )
    discord_parser = subparsers.add_parser(
        "discord-automate",
        help="Wait for KBO games, render standings, and send the PNG to Discord.",
    )
    discord_parser.add_argument("--once", action="store_true")
    discord_parser.add_argument("--dry-run", action="store_true")
    discord_parser.add_argument("--date")
    discord_parser.add_argument("--skip-discord", action="store_true")
    discord_parser.add_argument("--force", action="store_true")
    discord_parser.add_argument("--require-baseline", action="store_true")
    discord_parser.add_argument("--interval", type=int)
    discord_parser.add_argument("--idle-interval", type=int)
    discord_parser.add_argument("--standings-interval", type=int)
    discord_parser.add_argument("--standings-max-wait", type=int)
    discord_parser.add_argument("--state-dir", type=Path)
    discord_parser.add_argument("--baseline-dir", type=Path)
    discord_parser.add_argument("--bot-token")
    discord_parser.add_argument("--channel-id")

    args = parser.parse_args(argv)

    if args.command == "fetch":
        payload = _fetch_or_report_error()
        if payload is None:
            return 1
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text + "\n", encoding="utf-8")
        else:
            print(text)
        return 0

    if args.command == "record":
        payload = _fetch_or_report_error()
        if payload is None:
            return 1

        try:
            output_path = save_daily_ranking(payload, args.history_dir)
        except HistoryWriteError as exc:
            print(f"Failed to write KBO ranking history: {exc}", file=sys.stderr)
            return 1

        print(f"Saved live KBO rankings for {payload['as_of']} to {output_path}")
        return 0

    if args.command == "discord-automate":
        from .discord_automation import main as discord_main

        forwarded = _forward_discord_args(args)
        return discord_main(forwarded)

    parser.print_help(sys.stderr)
    return 2


def _forward_discord_args(args: argparse.Namespace) -> list[str]:
    forwarded = []
    for flag in ["once", "dry_run", "skip_discord", "force", "require_baseline"]:
        if getattr(args, flag):
            forwarded.append(f"--{flag.replace('_', '-')}")
    for flag in [
        "date",
        "interval",
        "idle_interval",
        "standings_interval",
        "standings_max_wait",
        "state_dir",
        "baseline_dir",
        "bot_token",
        "channel_id",
    ]:
        value = getattr(args, flag)
        if value is not None:
            forwarded.extend([f"--{flag.replace('_', '-')}", str(value)])
    return forwarded


def _fetch_or_report_error() -> dict | None:
    try:
        return fetch_rankings()
    except RankingParseError as exc:
        print(f"Failed to parse KBO rankings: {exc}", file=sys.stderr)
        return None
    except URLError as exc:
        print(f"Failed to fetch KBO rankings: {exc}", file=sys.stderr)
        return None
