from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

from PIL import Image

from render_standings import (
    CANVAS_HEIGHT,
    CANVAS_WIDTH,
    build_date_text_from_as_of,
    build_output_path_from_as_of,
    build_rows_from_rankings,
    build_title_from_as_of,
    render_standings,
)

from .automation_state import load_state, merge_state, save_state, state_path_for_day
from .discord_bot import DiscordSendError, send_image_message
from .game_status import (
    classify_games,
    extract_winning_teams,
    fetch_games,
    summarize_games,
)
from .hashtags import build_hashtags
from .sources.kbo_official import RankingParseError, fetch_rankings
from .standings_verify import load_baseline, reflected_date, verify_minimum, verify_with_baseline

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None


DEFAULT_STATE_DIR = Path("data/automation")
DEFAULT_BASELINE_DIR = Path("data/baseline")
MIN_INTERVAL_SECONDS = 10
DAILY_DONE_STATES = {"no_games", "manual_review", "rendered", "discord_sent"}


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def now_kst() -> datetime:
    if ZoneInfo is None:
        return datetime.now().astimezone()
    return datetime.now(ZoneInfo("Asia/Seoul"))


def parse_date(value: str | None) -> date:
    if value:
        return date.fromisoformat(value)
    return now_kst().date()


def iso_now() -> str:
    return now_kst().isoformat(timespec="seconds")


def log_event(message: str) -> None:
    print(f"{iso_now()} {message}", flush=True)


def run_once(args: argparse.Namespace) -> str:
    target_date = parse_date(args.date)
    state_path = state_path_for_day(args.state_dir, target_date)
    state = load_state(state_path)

    if state.get("state") == "discord_sent" and not args.force:
        log_event(f"already_sent date={target_date.isoformat()} message_id={state.get('discord_message_id', '')}")
        return "discord_sent"
    if args.skip_discord and state.get("state") == "rendered" and not args.force:
        log_event(f"already_rendered date={target_date.isoformat()} image={state.get('rendered_image_path', '')}")
        return "rendered"

    attempts = dict(state.get("attempts") or {})
    attempts["scoreboard"] = int(attempts.get("scoreboard", 0)) + 1

    games = fetch_games(target_date)
    game_state = classify_games(games)
    summary = summarize_games(games)
    log_event(f"games_found count={summary['count']} states={summary['states']}")

    if game_state == "no_games":
        next_state = merge_state(
            state,
            date=target_date.isoformat(),
            state="no_games",
            games=[],
            checked_at=iso_now(),
            attempts=attempts,
        )
        write_state_if_needed(args, state_path, next_state)
        return "no_games"

    if game_state == "manual_review":
        next_state = merge_state(
            state,
            date=target_date.isoformat(),
            state="manual_review",
            games=summary["games"],
            checked_at=iso_now(),
            reason="suspended game found",
            attempts=attempts,
        )
        write_state_if_needed(args, state_path, next_state)
        return "manual_review"

    if game_state != "games_closed":
        next_state = merge_state(
            state,
            date=target_date.isoformat(),
            state="watching_games",
            games=summary["games"],
            checked_at=iso_now(),
            attempts=attempts,
        )
        write_state_if_needed(args, state_path, next_state)
        return "watching_games"

    winners = extract_winning_teams(games)
    log_event(f"games_closed winners={','.join(winners) if winners else '-'}")
    state = merge_state(
        state,
        date=target_date.isoformat(),
        state="games_closed",
        games=summary["games"],
        games_closed_at=state.get("games_closed_at") or iso_now(),
        winning_teams=winners,
        attempts=attempts,
    )
    write_state_if_needed(args, state_path, state)

    return finish_after_games_closed(args, target_date, state_path, state, games, winners)


def finish_after_games_closed(
    args: argparse.Namespace,
    target_date: date,
    state_path: Path,
    state: dict[str, Any],
    games: list[Any],
    winners: list[str],
) -> str:
    attempts = dict(state.get("attempts") or {})
    attempts["standings"] = int(attempts.get("standings", 0)) + 1

    payload = fetch_rankings()
    ok, reason = verify_minimum(payload, target_date)
    log_event(reason)
    if ok:
        baseline_path = args.baseline_dir / f"{target_date.isoformat()}.json"
        baseline = load_baseline(baseline_path)
        if baseline:
            ok, reason = verify_with_baseline(payload, baseline, games)
            log_event(reason)
        elif args.require_baseline:
            ok = False
            reason = f"baseline_missing path={baseline_path}"
            log_event(reason)

    if not ok:
        state = merge_state(
            state,
            state="verifying_standings",
            standings_checked_at=iso_now(),
            standings_reason=reason,
            standings_as_of=reflected_date(payload),
            attempts=attempts,
        )
        write_state_if_needed(args, state_path, state)
        return "verifying_standings"

    state = merge_state(
        state,
        state="standings_verified",
        standings_verified_at=iso_now(),
        standings_as_of=reflected_date(payload),
        attempts=attempts,
    )
    write_state_if_needed(args, state_path, state)

    hashtags = build_hashtags(target_date, winners)
    message = " ".join(hashtags)

    if args.dry_run:
        log_event(f"dry_run hashtags=\"{message}\"")
        return "standings_verified"

    output_path = Path(build_output_path_from_as_of(str(payload["as_of"])))
    render_standings(
        build_title_from_as_of(str(payload["as_of"])),
        build_rows_from_rankings(payload),
        str(output_path),
        build_date_text_from_as_of(str(payload["as_of"])),
    )
    validate_image(output_path)
    log_event(f"rendered {output_path}")

    state = merge_state(
        state,
        state="rendered",
        rendered_at=iso_now(),
        rendered_image_path=str(output_path),
        hashtags=hashtags,
    )
    write_state_if_needed(args, state_path, state)

    if args.skip_discord:
        log_event(f"skip_discord hashtags=\"{message}\"")
        return "rendered"

    if not args.bot_token or not args.channel_id:
        state = merge_state(
            state,
            state="failed",
            failed_at=iso_now(),
            reason="DISCORD_BOT_TOKEN and DISCORD_CHANNEL_ID are required",
        )
        write_state_if_needed(args, state_path, state)
        return "failed"

    attempts = dict(state.get("attempts") or {})
    attempts["discord"] = int(attempts.get("discord", 0)) + 1
    message_id = send_image_message(args.bot_token, args.channel_id, message, output_path)
    log_event(f"discord_sent message_id={message_id}")

    state = merge_state(
        state,
        state="discord_sent",
        discord_sent_at=iso_now(),
        discord_message_id=message_id,
        attempts=attempts,
    )
    write_state_if_needed(args, state_path, state)
    return "discord_sent"


def validate_image(path: Path) -> None:
    if not path.exists() or path.stat().st_size <= 0:
        raise RuntimeError(f"Rendered image is missing or empty: {path}")
    with Image.open(path) as image:
        if image.size != (CANVAS_WIDTH, CANVAS_HEIGHT):
            raise RuntimeError(f"Rendered image size is {image.size}, expected {(CANVAS_WIDTH, CANVAS_HEIGHT)}")


def write_state_if_needed(args: argparse.Namespace, path: Path, state: dict[str, Any]) -> None:
    if args.dry_run:
        log_event(f"dry_run state={state.get('state')} path={path}")
        return
    save_state(path, state)


def build_parser() -> argparse.ArgumentParser:
    load_dotenv(Path(".env"))
    load_dotenv(Path("kbo_game_alert/.env"))

    parser = argparse.ArgumentParser(description="Create and send KBO standings images to Discord.")
    parser.add_argument("--once", action="store_true", help="Check once and exit.")
    parser.add_argument("--dry-run", action="store_true", help="Only print decisions; do not write state, render, or send.")
    parser.add_argument("--date", help="Target date in YYYY-MM-DD. Defaults to today in Korea.")
    parser.add_argument("--skip-discord", action="store_true", help="Render PNG and hashtags but do not send to Discord.")
    parser.add_argument("--force", action="store_true", help="Ignore an existing discord_sent state for this date.")
    parser.add_argument("--require-baseline", action="store_true", help="Require data/baseline/YYYY-MM-DD.json delta verification.")
    parser.add_argument(
        "--interval",
        type=int,
        default=int(os.getenv("KBO_AUTOMATION_INTERVAL", "60")),
        help="Game status polling interval in seconds.",
    )
    parser.add_argument(
        "--idle-interval",
        type=int,
        default=int(os.getenv("KBO_IDLE_INTERVAL", "3600")),
        help="Polling interval in seconds after today's work is already done.",
    )
    parser.add_argument(
        "--standings-interval",
        type=int,
        default=int(os.getenv("KBO_STANDINGS_INTERVAL", "120")),
        help="Standings polling interval in seconds.",
    )
    parser.add_argument(
        "--standings-max-wait",
        type=int,
        default=int(os.getenv("KBO_STANDINGS_MAX_WAIT", "5400")),
        help="Maximum seconds to wait for standings after games close.",
    )
    parser.add_argument(
        "--state-dir",
        type=Path,
        default=Path(os.getenv("KBO_AUTOMATION_STATE_DIR", str(DEFAULT_STATE_DIR))),
        help="Directory for date-based automation state files.",
    )
    parser.add_argument(
        "--baseline-dir",
        type=Path,
        default=Path(os.getenv("KBO_BASELINE_DIR", str(DEFAULT_BASELINE_DIR))),
        help="Directory for optional baseline snapshots.",
    )
    parser.add_argument(
        "--bot-token",
        default=os.getenv("DISCORD_BOT_TOKEN"),
        help="Discord bot token. Defaults to DISCORD_BOT_TOKEN.",
    )
    parser.add_argument(
        "--channel-id",
        default=os.getenv("DISCORD_CHANNEL_ID"),
        help="Discord channel ID. Defaults to DISCORD_CHANNEL_ID.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.interval = max(args.interval, MIN_INTERVAL_SECONDS)
    args.idle_interval = max(args.idle_interval, MIN_INTERVAL_SECONDS)
    args.standings_interval = max(args.standings_interval, MIN_INTERVAL_SECONDS)

    if not args.dry_run and not args.skip_discord and (not args.bot_token or not args.channel_id):
        parser.error("DISCORD_BOT_TOKEN and DISCORD_CHANNEL_ID are required unless --dry-run or --skip-discord is used")

    standings_wait_started: datetime | None = None
    while True:
        try:
            result = run_once(args)
            if args.once:
                return 0 if result != "failed" else 1
            if result == "verifying_standings":
                if standings_wait_started is None:
                    standings_wait_started = now_kst()
                elapsed = (now_kst() - standings_wait_started).total_seconds()
                if elapsed >= args.standings_max_wait:
                    mark_failed(args, "standings max wait exceeded")
                    standings_wait_started = None
                    time.sleep(args.idle_interval)
                    continue
                time.sleep(args.standings_interval)
            elif result in DAILY_DONE_STATES:
                standings_wait_started = None
                time.sleep(args.idle_interval)
            else:
                standings_wait_started = None
                time.sleep(args.interval)
        except (HTTPError, URLError, TimeoutError, RankingParseError, DiscordSendError, RuntimeError) as exc:
            log_event(f"automation_error {exc}")
            if args.once:
                if not args.dry_run:
                    mark_failed(args, str(exc))
                return 1
            time.sleep(args.interval)


def mark_failed(args: argparse.Namespace, reason: str) -> None:
    target_date = parse_date(args.date)
    path = state_path_for_day(args.state_dir, target_date)
    state = load_state(path)
    state = merge_state(state, date=target_date.isoformat(), state="failed", failed_at=iso_now(), reason=reason)
    write_state_if_needed(args, path, state)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
