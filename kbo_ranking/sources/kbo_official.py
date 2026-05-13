from __future__ import annotations

import re
import json
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen


SOURCE_NAME = "kbo_official"
TEAM_RANK_DAILY_URL = "https://www.koreabaseball.com/Record/TeamRank/TeamRankDaily.aspx"
SCHEDULE_MONTH_URL = "https://www.koreabaseball.com/ws/Schedule.asmx/GetMonthSchedule"
EXPECTED_COLUMNS = [
    "순위",
    "팀명",
    "경기",
    "승",
    "패",
    "무",
    "승률",
    "게임차",
    "최근10경기",
    "연속",
    "홈",
    "방문",
]


@dataclass(frozen=True)
class TeamRanking:
    rank: int
    team: str
    games: int
    wins: int
    losses: int
    draws: int
    win_rate: str
    games_behind: str
    last_10: str
    streak: str
    home: str
    away: str


class RankingParseError(RuntimeError):
    pass


class _KboRankingTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.as_of: str | None = None
        self.input_values: dict[str, str] = {}
        self._tables: list[list[list[str]]] = []
        self._in_table = False
        self._current_table: list[list[str]] | None = None
        self._current_row: list[str] | None = None
        self._current_cell: list[str] | None = None
        self._table_class = ""
        self._table_summary = ""
        self._span_class = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key: value or "" for key, value in attrs}

        if tag == "input":
            key = attrs_dict.get("id") or attrs_dict.get("name")
            if key:
                self.input_values[key] = attrs_dict.get("value", "").strip()

        if tag == "span":
            self._span_class = attrs_dict.get("class", "")

        if tag == "table":
            self._table_class = attrs_dict.get("class", "")
            self._table_summary = attrs_dict.get("summary", "")
            if self._table_class == "tData":
                self._in_table = True
                self._current_table = []

        if self._in_table and tag == "tr":
            self._current_row = []

        if self._in_table and tag in {"th", "td"}:
            self._current_cell = []

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text:
            return

        if self._span_class == "exp2" and "기준" in text:
            self.as_of = text

        if self._current_cell is not None:
            self._current_cell.append(text)

    def handle_endtag(self, tag: str) -> None:
        if tag == "span":
            self._span_class = ""

        if self._in_table and tag in {"th", "td"} and self._current_cell is not None:
            assert self._current_row is not None
            self._current_row.append(" ".join(self._current_cell).strip())
            self._current_cell = None

        if self._in_table and tag == "tr" and self._current_row is not None:
            assert self._current_table is not None
            if self._current_row:
                self._current_table.append(self._current_row)
            self._current_row = None

        if self._in_table and tag == "table":
            assert self._current_table is not None
            self._tables.append(self._current_table)
            self._current_table = None
            self._in_table = False
            self._table_class = ""
            self._table_summary = ""

    @property
    def ranking_table(self) -> list[list[str]]:
        for table in self._tables:
            if table and table[0] == EXPECTED_COLUMNS:
                return table
        raise RankingParseError("KBO ranking table was not found in the HTML.")

    @property
    def tables(self) -> list[list[list[str]]]:
        return self._tables


def fetch_rankings(url: str = TEAM_RANK_DAILY_URL) -> dict[str, Any]:
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; kbo-ranking-bot/0.1)",
        },
    )
    with urlopen(request, timeout=15) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        html = response.read().decode(charset, errors="replace")
    payload = parse_rankings(html)
    _apply_schedule_date_correction(payload)
    return payload


def parse_rankings(html: str) -> dict[str, Any]:
    parser = _KboRankingTableParser()
    parser.feed(html)

    as_of = _normalize_as_of(parser.as_of)
    rows = parser.ranking_table[1:]
    teams = [_parse_team_row(row) for row in rows]
    _validate_teams(teams)

    return {
        "source": SOURCE_NAME,
        "as_of": as_of,
        "display_as_of": as_of,
        "date_correction": None,
        "source_dates": _extract_source_dates(parser.input_values, as_of),
        "integrity": _build_integrity_report(teams, parser.tables),
        "teams": [asdict(team) for team in teams],
    }


def _parse_team_row(row: list[str]) -> TeamRanking:
    if len(row) != len(EXPECTED_COLUMNS):
        raise RankingParseError(f"Expected {len(EXPECTED_COLUMNS)} columns, got {len(row)}: {row}")

    return TeamRanking(
        rank=_parse_int(row[0], "rank"),
        team=_require_text(row[1], "team"),
        games=_parse_int(row[2], "games"),
        wins=_parse_int(row[3], "wins"),
        losses=_parse_int(row[4], "losses"),
        draws=_parse_int(row[5], "draws"),
        win_rate=_require_text(row[6], "win_rate"),
        games_behind=_require_text(row[7], "games_behind"),
        last_10=_require_text(row[8], "last_10"),
        streak=_require_text(row[9], "streak"),
        home=_require_text(row[10], "home"),
        away=_require_text(row[11], "away"),
    )


def _normalize_as_of(raw_text: str | None) -> str:
    if raw_text is None:
        raise RankingParseError("Ranking 기준일 text was not found.")

    match = re.search(r"(\d{4})년\s*(\d{2})월(\d{2})일", raw_text)
    if not match:
        raise RankingParseError(f"Could not parse ranking 기준일: {raw_text}")

    year, month, day = match.groups()
    return f"{year}-{month}-{day}"


def _parse_int(value: str, field: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise RankingParseError(f"Invalid integer for {field}: {value}") from exc


def _require_text(value: str, field: str) -> str:
    value = value.strip()
    if not value:
        raise RankingParseError(f"Missing value for {field}.")
    return value


def _validate_teams(teams: list[TeamRanking]) -> None:
    if len(teams) != 10:
        raise RankingParseError(f"Expected 10 KBO teams, got {len(teams)}.")

    seen = set()
    for team in teams:
        if team.team in seen:
            raise RankingParseError(f"Duplicate team in ranking data: {team.team}")
        seen.add(team.team)


def _extract_source_dates(input_values: dict[str, str], as_of: str) -> dict[str, str]:
    return {
        "as_of": as_of,
        "calendar_value": _normalize_compact_date(
            input_values.get("cphContents_cphContents_cphContents_txtCanlendar", "")
        ),
        "hidden_search_date": _normalize_compact_date(
            input_values.get("cphContents_cphContents_cphContents_hfSearchDate", "")
        ),
        "hidden_prev_date": _normalize_compact_date(
            input_values.get("cphContents_cphContents_cphContents_hfPrevDate", "")
        ),
    }


def _normalize_compact_date(value: str) -> str:
    value = value.strip()
    if not re.fullmatch(r"\d{8}", value):
        return value
    return f"{value[:4]}-{value[4:6]}-{value[6:8]}"


def _build_integrity_report(
    teams: list[TeamRanking],
    tables: list[list[list[str]]],
) -> dict[str, Any]:
    totals = _extract_team_vs_totals(tables)
    mismatches = []

    for team in teams:
        total = totals.get(team.team)
        if total is None:
            continue

        wins, losses, draws = total
        if (team.wins, team.losses, team.draws) != total:
            mismatches.append(
                {
                    "team": team.team,
                    "ranking": f"{team.wins}-{team.losses}-{team.draws}",
                    "team_vs_total": f"{wins}-{losses}-{draws}",
                }
            )

    return {
        "team_vs_totals_checked": bool(totals),
        "team_vs_totals": {
            team: f"{wins}-{losses}-{draws}"
            for team, (wins, losses, draws) in totals.items()
        },
        "team_vs_mismatches": mismatches,
    }


def _extract_team_vs_totals(tables: list[list[list[str]]]) -> dict[str, tuple[int, int, int]]:
    totals: dict[str, tuple[int, int, int]] = {}

    for table in tables:
        if not table or not table[0] or table[0][0] != "팀명" or table[0][-1] != "합계":
            continue

        for row in table[1:]:
            if len(row) < 2:
                continue

            match = re.fullmatch(r"(\d+)-(\d+)-(\d+)", row[-1])
            if match:
                totals[row[0]] = tuple(int(value) for value in match.groups())

    return totals


def _apply_schedule_date_correction(payload: dict[str, Any]) -> None:
    integrity = payload.get("integrity", {})
    if not integrity.get("team_vs_mismatches"):
        return

    source_dates = payload.get("source_dates", {})
    base_date = source_dates.get("calendar_value") or payload["as_of"]
    search_date = source_dates.get("hidden_search_date") or payload["as_of"]
    if not base_date or not search_date or search_date <= base_date:
        return

    base_totals = _parse_record_map(integrity.get("team_vs_totals", {}))
    ranking_totals = {
        str(team["team"]): (int(team["wins"]), int(team["losses"]), int(team["draws"]))
        for team in payload["teams"]
    }
    if not base_totals:
        return

    completed_games = _fetch_completed_games_for_month(search_date[:4], search_date[5:7])
    running_totals = dict(base_totals)

    for game_date in sorted({game["date"] for game in completed_games}):
        if game_date <= base_date or game_date > search_date:
            continue

        for game in [game for game in completed_games if game["date"] == game_date]:
            _apply_game_result(running_totals, game)

        if running_totals == ranking_totals:
            payload["as_of"] = game_date
            payload["date_correction"] = {
                "from": base_date,
                "to": game_date,
                "reason": "KBO 순위표 승패가 일정 API의 완료 경기 결과와 일치해 기준일을 보정했습니다.",
            }
            return


def _parse_record_map(records: dict[str, str]) -> dict[str, tuple[int, int, int]]:
    parsed = {}
    for team, record in records.items():
        match = re.fullmatch(r"(\d+)-(\d+)-(\d+)", record)
        if match:
            parsed[team] = tuple(int(value) for value in match.groups())
    return parsed


def _fetch_completed_games_for_month(year: str, month: str) -> list[dict[str, Any]]:
    data = urlencode(
        {
            "leId": "1",
            "srIdList": "0",
            "seasonId": year,
            "gameMonth": month,
        }
    ).encode()
    request = Request(
        SCHEDULE_MONTH_URL,
        data=data,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; kbo-ranking-bot/0.1)",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": "https://www.koreabaseball.com/Schedule/Schedule.aspx",
        },
    )
    with urlopen(request, timeout=15) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        raw = response.read().decode(charset, errors="replace")

    payload = json.loads(raw)
    games = []
    for row in payload.get("rows", []):
        for cell in row.get("row", []):
            games.extend(_parse_completed_games_from_schedule_html(str(cell.get("Text", "")), year, month))
    return games


def _parse_completed_games_from_schedule_html(html: str, year: str, month: str) -> list[dict[str, Any]]:
    day_match = re.search(r'<li class="dayNum">(\d+)</li>', html)
    if not day_match:
        return []

    date = f"{year}-{month}-{int(day_match.group(1)):02d}"
    games = []
    pattern = re.compile(
        r"gameDate=(\d{8}).*?<li>([^<]+)\s+<b>(\d+)\s*:\s*(\d+)</b>\s+([^<]+)",
        re.DOTALL,
    )
    for match in pattern.finditer(html):
        compact_date, away, away_score, home_score, home = match.groups()
        games.append(
            {
                "date": _normalize_compact_date(compact_date) or date,
                "away": away.strip(),
                "home": home.strip(),
                "away_score": int(away_score),
                "home_score": int(home_score),
            }
        )
    return games


def _apply_game_result(records: dict[str, tuple[int, int, int]], game: dict[str, Any]) -> None:
    away = game["away"]
    home = game["home"]
    away_score = game["away_score"]
    home_score = game["home_score"]

    records.setdefault(away, (0, 0, 0))
    records.setdefault(home, (0, 0, 0))

    if away_score == home_score:
        records[away] = _add_record(records[away], draws=1)
        records[home] = _add_record(records[home], draws=1)
    elif away_score > home_score:
        records[away] = _add_record(records[away], wins=1)
        records[home] = _add_record(records[home], losses=1)
    else:
        records[away] = _add_record(records[away], losses=1)
        records[home] = _add_record(records[home], wins=1)


def _add_record(
    record: tuple[int, int, int],
    wins: int = 0,
    losses: int = 0,
    draws: int = 0,
) -> tuple[int, int, int]:
    return (record[0] + wins, record[1] + losses, record[2] + draws)
