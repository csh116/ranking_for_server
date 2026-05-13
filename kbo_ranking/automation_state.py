from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any


TERMINAL_STATES = {"no_games", "manual_review", "discord_sent", "failed"}


def state_path_for_day(state_dir: Path, day: date) -> Path:
    return state_dir / f"{day.isoformat()}.json"


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def merge_state(existing: dict[str, Any], **updates: Any) -> dict[str, Any]:
    next_state = dict(existing)
    new_state = updates.get("state")
    if new_state and new_state not in {"failed", "manual_review"}:
        next_state.pop("failed_at", None)
        next_state.pop("reason", None)
    attempts = dict(next_state.get("attempts") or {})
    update_attempts = updates.pop("attempts", None)
    if update_attempts:
        attempts.update(update_attempts)
    next_state.update({key: value for key, value in updates.items() if value is not None})
    if attempts:
        next_state["attempts"] = attempts
    return next_state
