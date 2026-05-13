from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from .game_status import normalize_team


def reflected_date(payload: dict[str, Any]) -> str:
    correction = payload.get("date_correction")
    if correction and correction.get("to"):
        return str(correction["to"])
    return str(payload.get("as_of", ""))


def verify_minimum(payload: dict[str, Any], target_date: date) -> tuple[bool, str]:
    teams = payload.get("teams")
    if not isinstance(teams, list) or len(teams) != 10:
        return False, "official standings did not include 10 teams"

    as_of = reflected_date(payload)
    if as_of != target_date.isoformat():
        return False, f"standings_not_ready as_of={as_of or 'unknown'}"

    integrity = payload.get("integrity") or {}
    if integrity.get("team_vs_mismatches") and not payload.get("date_correction"):
        return False, "official standings integrity mismatch"

    return True, f"standings_verified as_of={as_of}"


def verify_with_baseline(
    payload: dict[str, Any],
    baseline_payload: dict[str, Any],
    final_games: list[Any],
) -> tuple[bool, str]:
    expected = _record_map(baseline_payload)
    actual = _record_map(payload)
    if not expected or not actual:
        return False, "baseline or current standings records are missing"

    for game in final_games:
        if game.state != "final" or game.away_score is None or game.home_score is None:
            continue
        away = normalize_team(game.away)
        home = normalize_team(game.home)
        expected.setdefault(away, (0, 0, 0))
        expected.setdefault(home, (0, 0, 0))
        if game.away_score == game.home_score:
            expected[away] = _add_record(expected[away], draws=1)
            expected[home] = _add_record(expected[home], draws=1)
        elif game.away_score > game.home_score:
            expected[away] = _add_record(expected[away], wins=1)
            expected[home] = _add_record(expected[home], losses=1)
        else:
            expected[away] = _add_record(expected[away], losses=1)
            expected[home] = _add_record(expected[home], wins=1)

    mismatches = [
        f"{team}: expected {record[0]}-{record[1]}-{record[2]}, got {actual.get(team)}"
        for team, record in sorted(expected.items())
        if actual.get(team) != record
    ]
    if mismatches:
        return False, "; ".join(mismatches[:3])
    return True, "baseline_delta_verified"


def load_baseline(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else None


def _record_map(payload: dict[str, Any]) -> dict[str, tuple[int, int, int]]:
    records = {}
    for team in payload.get("teams", []):
        records[normalize_team(str(team["team"]))] = (
            int(team["wins"]),
            int(team["losses"]),
            int(team["draws"]),
        )
    return records


def _add_record(
    record: tuple[int, int, int],
    wins: int = 0,
    losses: int = 0,
    draws: int = 0,
) -> tuple[int, int, int]:
    return (record[0] + wins, record[1] + losses, record[2] + draws)
