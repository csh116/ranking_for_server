from __future__ import annotations

from datetime import date


TEAM_POPULARITY = [
    "KIA",
    "LG",
    "롯데",
    "한화",
    "삼성",
    "두산",
    "SSG",
    "KT",
    "NC",
    "키움",
]

TEAM_HASHTAGS = {
    "KIA": "#KIA타이거즈",
    "LG": "#LG트윈스",
    "롯데": "#롯데자이언츠",
    "한화": "#한화이글스",
    "삼성": "#삼성라이온즈",
    "두산": "#두산베어스",
    "SSG": "#SSG랜더스",
    "KT": "#KT위즈",
    "NC": "#NC다이노스",
    "키움": "#키움히어로즈",
}

FALLBACK_HASHTAGS = [
    "#KBO리그",
    "#야구",
    "#오늘의야구",
    "#KBO순위",
    "#야구스타그램",
]


def build_hashtags(as_of: date, winning_teams: list[str]) -> list[str]:
    tags = ["#프로야구", f"#{as_of.month}월{as_of.day}일"]

    seen = set()
    winner_set = set(winning_teams)
    for team in TEAM_POPULARITY:
        if team not in winner_set or team in seen:
            continue
        tag = TEAM_HASHTAGS.get(team)
        if tag:
            tags.append(tag)
            seen.add(team)
        if len(tags) == 5:
            return tags

    for fallback in FALLBACK_HASHTAGS:
        if fallback not in tags:
            tags.append(fallback)
        if len(tags) == 5:
            return tags

    return tags[:5]
