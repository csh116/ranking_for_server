from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from datetime import date

from kbo_game_alert.kbo_discord_alert import (
    Game,
    fetch_text,
    parse_schedule,
    scoreboard_url,
)


TEAM_TO_STANDARD = {
    "DOOSAN": "두산",
    "Doosan Bears": "두산",
    "HANWHA": "한화",
    "Hanwha Eagles": "한화",
    "KIA": "KIA",
    "Kia Tigers": "KIA",
    "KIWOOM": "키움",
    "Kiwoom Heroes": "키움",
    "KT": "KT",
    "KT Wiz": "KT",
    "LG": "LG",
    "LG Twins": "LG",
    "LOTTE": "롯데",
    "Lotte Giants": "롯데",
    "NC": "NC",
    "NC Dinos": "NC",
    "SAMSUNG": "삼성",
    "Samsung Lions": "삼성",
    "SSG": "SSG",
    "SSG Landers": "SSG",
}

CLOSED_STATES = {"final", "canceled", "postponed"}
MANUAL_REVIEW_STATES = {"suspended"}


def fetch_games(game_date: date) -> list[Game]:
    return parse_schedule(fetch_text(scoreboard_url(game_date)), game_date)


def normalize_team(value: str) -> str:
    return TEAM_TO_STANDARD.get(value.strip(), value.strip())


def classify_games(games: list[Game]) -> str:
    if not games:
        return "no_games"
    if any(game.state in MANUAL_REVIEW_STATES for game in games):
        return "manual_review"
    if all(game.state in CLOSED_STATES for game in games):
        return "games_closed"
    return "watching_games"


def extract_winning_teams(games: list[Game]) -> list[str]:
    winners = []
    for game in games:
        if game.state != "final" or game.away_score is None or game.home_score is None:
            continue
        if game.away_score > game.home_score:
            winners.append(normalize_team(game.away))
        elif game.home_score > game.away_score:
            winners.append(normalize_team(game.home))
    return winners


def summarize_games(games: list[Game]) -> dict[str, object]:
    counts = Counter(game.state for game in games)
    return {
        "count": len(games),
        "states": dict(sorted(counts.items())),
        "games": [asdict(game) for game in games],
    }
