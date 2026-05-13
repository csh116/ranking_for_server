from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


DEFAULT_HISTORY_DIR = Path("data/history")


class HistoryWriteError(RuntimeError):
    pass


def save_daily_ranking(payload: dict[str, Any], history_dir: Path = DEFAULT_HISTORY_DIR) -> Path:
    as_of = payload.get("as_of")
    if not isinstance(as_of, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", as_of):
        raise HistoryWriteError(f"Invalid ranking as_of value: {as_of}")

    history_dir.mkdir(parents=True, exist_ok=True)
    output_path = history_dir / f"{as_of}.json"
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return output_path
