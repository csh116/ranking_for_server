#!/usr/bin/env python3
"""Send Discord alerts when KBO games start and finish."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None


BASE_URL = "https://eng.koreabaseball.com"
SCOREBOARD_PATH = "/Schedule/Scoreboard.aspx"
SCOREBOARD_URL = f"{BASE_URL}{SCOREBOARD_PATH}"
DISCORD_API_BASE = "https://discord.com/api/v10"
DEFAULT_STATE_FILE = ".kbo_alert_state.json"
USER_AGENT = "kbo-game-alert/1.0 (+https://eng.koreabaseball.com)"
ENV_FILE = Path(__file__).with_name(".env")

TEAMS = [
    "DOOSAN",
    "HANWHA",
    "KIA",
    "KIWOOM",
    "KT",
    "LG",
    "LOTTE",
    "NC",
    "SAMSUNG",
    "SSG",
]

TEAM_KO = {
    "DOOSAN": "두산",
    "HANWHA": "한화",
    "KIA": "KIA",
    "KIWOOM": "키움",
    "KT": "KT",
    "LG": "LG",
    "LOTTE": "롯데",
    "NC": "NC",
    "SAMSUNG": "삼성",
    "SSG": "SSG",
}

SCOREBOARD_BLOCK_RE = re.compile(
    r'<div class="scoreboard_time">(?P<header>.*?)</div>\s*'
    r'<div class="scoreboard_local">(?P<local>.*?)</div>',
    re.DOTALL,
)
TEAM_NAME_RE = re.compile(r'<span class="team_name">\s*(?P<team>.*?)\s*</span>', re.DOTALL)
AWAY_SCORE_RE = re.compile(r"lblAwayTeamScore_\d+[^>]*>(?P<score>.*?)</span>", re.DOTALL)
HOME_SCORE_RE = re.compile(r"lblHomeTeamScore_\d+[^>]*>(?P<score>.*?)</span>", re.DOTALL)
GAME_STATE_RE = re.compile(r"lblGameState_\d+[^>]*>(?P<state>.*?)</span>", re.DOTALL)
LOCAL_TIME_RE = re.compile(r'<span class="local_time">\s*(?P<local>.*?)\s*</span>', re.DOTALL)

SPECIAL_STATES = {
    "CANCEL": "canceled",
    "CANCELLED": "canceled",
    "CANCELED": "canceled",
    "POSTPONED": "postponed",
    "SUSPENDED": "suspended",
    "RAIN": "canceled",
}


def load_dotenv(path: Path = ENV_FILE) -> None:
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


@dataclass(frozen=True)
class Game:
    id: str
    url: str
    date: str
    away: str
    home: str
    state: str
    raw_status: str
    away_score: int | None = None
    home_score: int | None = None
    start_time: str | None = None
    venue: str | None = None

    @property
    def matchup_ko(self) -> str:
        return f"{TEAM_KO.get(self.away, self.away)} @ {TEAM_KO.get(self.home, self.home)}"

    @property
    def score_text(self) -> str:
        if self.away_score is None or self.home_score is None:
            return ""
        return f"{self.away_score}:{self.home_score}"


def fetch_text(url: str, timeout: int = 20) -> str:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def clean_html(value: str) -> str:
    without_tags = re.sub(r"<[^>]+>", " ", value)
    return " ".join(html.unescape(without_tags).split())


def first_match(pattern: re.Pattern[str], text: str, group: str) -> str:
    match = pattern.search(text)
    return clean_html(match.group(group)) if match else ""


def scoreboard_url(game_date: date) -> str:
    return f"{SCOREBOARD_URL}?{urlencode({'searchDate': game_date.isoformat()})}"


def game_state(raw_status: str, away_score: str, home_score: str) -> str:
    upper_status = raw_status.upper()
    for keyword, state in SPECIAL_STATES.items():
        if keyword in upper_status:
            return state
    if upper_status.startswith("FINAL"):
        return "final"
    if away_score and home_score:
        return "live"
    return "scheduled"


def parse_score(value: str) -> int | None:
    return int(value) if value.isdigit() else None


def parse_schedule(document: str, game_date: date) -> list[Game]:
    games: list[Game] = []
    url = scoreboard_url(game_date)

    for index, block in enumerate(SCOREBOARD_BLOCK_RE.finditer(document), start=1):
        header = block.group("header")
        local = block.group("local")
        teams = [clean_html(match.group("team")) for match in TEAM_NAME_RE.finditer(header)]
        if len(teams) != 2:
            continue

        away, home = teams
        raw_status = first_match(GAME_STATE_RE, header, "state")
        away_score = first_match(AWAY_SCORE_RE, header, "score")
        home_score = first_match(HOME_SCORE_RE, header, "score")
        local_time = first_match(LOCAL_TIME_RE, local, "local")
        venue = local_time.split()[0] if local_time else None
        state = game_state(raw_status, away_score, home_score)
        start_time = raw_status if state == "scheduled" else None

        games.append(
            Game(
                id=f"{game_date.isoformat()}-{away}-{home}",
                url=url,
                date=game_date.isoformat(),
                away=away,
                home=home,
                state=state,
                raw_status=raw_status or "scheduled",
                away_score=parse_score(away_score),
                home_score=parse_score(home_score),
                start_time=start_time,
                venue=venue,
            )
        )

    return sorted(games, key=lambda game: (game.date, game.id))


def target_dates(day_offsets: list[int]) -> list[date]:
    if ZoneInfo is None:
        today = date.today()
    else:
        today = datetime.now(ZoneInfo("Asia/Seoul")).date()
    return [today + timedelta(days=offset) for offset in day_offsets]


def load_state(path: Path) -> dict[str, dict[str, str]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def save_state(path: Path, state: dict[str, dict[str, str]]) -> None:
    path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def build_alerts(games: list[Game], previous: dict[str, dict[str, str]]) -> list[str]:
    alerts: list[str] = []
    for game in games:
        old = previous.get(game.id, {})
        old_state = old.get("state")

        if game.state == "live" and old_state in (None, "scheduled"):
            alerts.append(
                f"⚾ KBO 경기 시작: {game.matchup_ko}"
                f"\n현재 {game.raw_status}, 스코어 {game.score_text}"
                f"\n{game.url}"
            )
        elif game.state == "final" and old_state != "final":
            alerts.append(
                f"🏁 KBO 경기 종료: {game.matchup_ko}"
                f"\n최종 스코어 {game.score_text} ({game.raw_status})"
                f"\n{game.url}"
            )
        elif game.state in ("canceled", "postponed", "suspended") and old_state != game.state:
            alerts.append(
                f"⚠️ KBO 경기 상태 변경: {game.matchup_ko}"
                f"\n상태: {game.raw_status}"
                f"\n{game.url}"
            )

    return alerts


def post_discord(webhook_url: str, content: str, username: str | None = None) -> None:
    payload = {"content": content}
    if username:
        payload["username"] = username
    body = json.dumps(payload).encode("utf-8")
    request = Request(
        webhook_url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    with urlopen(request, timeout=20) as response:
        if response.status >= 300:
            raise RuntimeError(f"Discord webhook failed: HTTP {response.status}")


def post_discord_bot(bot_token: str, channel_id: str, content: str) -> None:
    payload = {"content": content}
    body = json.dumps(payload).encode("utf-8")
    request = Request(
        f"{DISCORD_API_BASE}/channels/{channel_id}/messages",
        data=body,
        headers={
            "Authorization": f"Bot {bot_token}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    with urlopen(request, timeout=20) as response:
        if response.status >= 300:
            raise RuntimeError(f"Discord bot message failed: HTTP {response.status}")


def send_discord(args: argparse.Namespace, content: str) -> None:
    if args.bot_token and args.channel_id:
        post_discord_bot(args.bot_token, args.channel_id, content)
        return
    post_discord(args.webhook_url, content, args.username)


def poll_once(args: argparse.Namespace) -> int:
    games: list[Game] = []
    for game_date in target_dates(args.day_offsets):
        games.extend(parse_schedule(fetch_text(scoreboard_url(game_date)), game_date))

    deduped = {game.id: game for game in games}
    games = sorted(deduped.values(), key=lambda game: (game.date, game.id))

    state_path = Path(args.state_file)
    previous = load_state(state_path)
    alerts = build_alerts(games, previous)

    if args.list_games:
        for game in games:
            detail = game.score_text or f"{game.start_time or ''} {game.venue or ''}".strip()
            print(f"{game.date} {game.matchup_ko} [{game.state}] {detail}")

    if alerts:
        for alert in alerts:
            if args.dry_run:
                print(alert)
            else:
                send_discord(args, alert)

    next_state = dict(previous)
    checked_at = datetime.now().isoformat(timespec="seconds")
    for game in games:
        record = asdict(game)
        record["checked_at"] = checked_at
        next_state[game.id] = record
    save_state(state_path, next_state)

    return len(alerts)


def parse_offsets(raw: str) -> list[int]:
    offsets = []
    for item in raw.split(","):
        item = item.strip()
        if item:
            offsets.append(int(item))
    return offsets or [0]


def build_parser() -> argparse.ArgumentParser:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Poll KBO game status and send start/final alerts to Discord.",
    )
    parser.add_argument(
        "--webhook-url",
        default=os.getenv("DISCORD_WEBHOOK_URL"),
        help="Discord webhook URL. Defaults to DISCORD_WEBHOOK_URL.",
    )
    parser.add_argument(
        "--bot-token",
        default=os.getenv("DISCORD_BOT_TOKEN"),
        help="Discord bot token. Defaults to DISCORD_BOT_TOKEN.",
    )
    parser.add_argument(
        "--channel-id",
        default=os.getenv("DISCORD_CHANNEL_ID"),
        help="Discord channel ID for bot messages. Defaults to DISCORD_CHANNEL_ID.",
    )
    parser.add_argument(
        "--state-file",
        default=os.getenv("KBO_ALERT_STATE_FILE", DEFAULT_STATE_FILE),
        help=f"Path to state JSON. Defaults to {DEFAULT_STATE_FILE}.",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=int(os.getenv("KBO_ALERT_INTERVAL", "60")),
        help="Polling interval in seconds when running continuously.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Poll once and exit.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print alerts instead of sending Discord messages.",
    )
    parser.add_argument(
        "--list-games",
        action="store_true",
        help="Print parsed games for verification.",
    )
    parser.add_argument(
        "--test-message",
        action="store_true",
        help="Send a Discord test message and exit.",
    )
    parser.add_argument(
        "--username",
        default=os.getenv("DISCORD_USERNAME", "KBO 경기 알림"),
        help="Discord webhook display name.",
    )
    parser.add_argument(
        "--day-offsets",
        type=parse_offsets,
        default=parse_offsets(os.getenv("KBO_DAY_OFFSETS", "0")),
        help="Comma-separated day offsets to check. 0=today, -1=yesterday, 1=tomorrow.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    has_bot_config = bool(args.bot_token and args.channel_id)
    has_webhook_config = bool(args.webhook_url)
    if not args.dry_run and not (has_bot_config or has_webhook_config):
        parser.error(
            "create .env with DISCORD_BOT_TOKEN and DISCORD_CHANNEL_ID, "
            "or set DISCORD_WEBHOOK_URL, unless --dry-run is used"
        )
    if not args.dry_run and bool(args.bot_token) != bool(args.channel_id):
        parser.error("DISCORD_BOT_TOKEN and DISCORD_CHANNEL_ID must be set together")

    if args.test_message:
        if args.dry_run:
            print("KBO 경기 알림 테스트 메시지입니다.")
        else:
            send_discord(args, "KBO 경기 알림 테스트 메시지입니다.")
        return 0

    while True:
        try:
            count = poll_once(args)
            print(f"{datetime.now().isoformat(timespec='seconds')} checked, alerts={count}")
        except (HTTPError, URLError, TimeoutError, RuntimeError) as error:
            print(f"poll failed: {error}", file=sys.stderr)
        if args.once:
            return 0
        time.sleep(max(args.interval, 10))


if __name__ == "__main__":
    raise SystemExit(main())
