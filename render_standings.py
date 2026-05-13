from __future__ import annotations

import argparse
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from kbo_ranking.sources.kbo_official import fetch_rankings


CANVAS_WIDTH = 1080
CANVAS_HEIGHT = 1350
SCALE = 2

FONT_PATH = "/Users/s.h.choi/Library/Fonts/esamanru OTF Medium.otf"

OUTPUT_DIR = "output"
OUTPUT_FILENAME_PREFIX = "standings"
TITLE_TEXT = "5월 3일 순위"
DEFAULT_INSTAGRAM_HANDLE = "@news_kbo"

COLOR_NAVY_BG = "#062966"
CARD_BG = "#DBE6FB"
GRID_COLOR = "#C8D5F0"
COLOR_TEXT_TITLE = "#062966"
COLOR_TEXT_DEFAULT = "#000000"
COLOR_TEXT_HEADER = "#111111"
COLOR_TEXT_TOP_META = "#FFFFFF"
COLOR_TEXT_HANDLE = "#FFFFFF"
ROW_BG = "#FFFFFF"
COLOR_BORDER_DEFAULT = "#000000"
COLOR_BORDER_HIGHLIGHT = "#C8104F"
COLOR_BORDER_UP = "#E60012"
COLOR_BORDER_DOWN = "#005BAC"
CROWN_COLOR = "#F2C400"
UP_ICON_COLOR = "#FF0000"
DOWN_ICON_COLOR = "#0000FF"

TEAM_BORDER_COLORS = {
    "LG": "#C30452",
    "KT": "#000000",
    "SSG": "#CE0E2D",
    "삼성": "#074CA1",
    "NC": "#315288",
    "KIA": "#EA0029",
    "두산": "#131230",
    "롯데": "#041E42",
    "한화": "#FF6600",
    "키움": "#570514",
}

CARD_X = 20
CARD_Y = 26
CARD_WIDTH = 1040
CARD_HEIGHT = 1298
CARD_RADIUS = 138

GRID_SPACING = 30
GRID_WIDTH = 1

FONT_SIZE_TITLE = 110
FONT_SIZE_HEADER = 20
FONT_SIZE_TEAM = 30
FONT_SIZE_BODY = 25
FONT_SIZE_DATE = 20
FONT_SIZE_INSTAGRAM = 30
TITLE_LETTER_SPACING = -4

TITLE_CENTER_X = 540
TITLE_CENTER_Y = 145
DATE_Y = 4
INSTAGRAM_Y = CARD_Y + 4

HEADER_Y = 272
HEADER_X_RANK = 165
HEADER_X_TEAM = 380
HEADER_X_WINRATE = 620
HEADER_X_GAP = 770
HEADER_X_STREAK = 915

ROW_X = 110
ROW_WIDTH = 880
ROW_HEIGHT = 68
ROW_RADIUS = 34
ROW_START_Y = 305
ROW_GAP = 25
ROW_BORDER_WIDTH = 5

ROW_X_RANK = 170
ROW_X_TEAM = 380
ROW_X_WINRATE = 620
ROW_X_GAP = 770
ROW_X_STREAK = 915

ICON_X = 205
ICON_SIZE = 24

CROWN_X = 205
CROWN_WIDTH = 30
CROWN_HEIGHT = 22

REPEAT_TABLE = True
SECOND_TABLE_START_Y = 770
TABLE_ROW_LIMIT = 10
TABLE_SECTION_SIZE = 5

SAMPLE_ROWS = [
    {"rank": "1", "team": "KT", "winrate": "0.677", "gap": "0", "streak": "1승", "status": "first"},
    {"rank": "2", "team": "LG", "winrate": "0.633", "gap": "1.5", "streak": "1패", "status": "highlight"},
    {"rank": "3", "team": "SSG", "winrate": "0.567", "gap": "3.5", "streak": "3패", "status": "up"},
    {"rank": "4", "team": "삼성", "winrate": "0.517", "gap": "5.0", "streak": "1승", "status": "down"},
    {"rank": "5", "team": "NC", "winrate": "0.467", "gap": "6.5", "streak": "1승", "status": "normal"},
]

HEADERS = [
    ("순위", HEADER_X_RANK),
    ("팀", HEADER_X_TEAM),
    ("승률", HEADER_X_WINRATE),
    ("게임차", HEADER_X_GAP),
    ("연승/패", HEADER_X_STREAK),
]


def s(value: float | int) -> int:
    return int(round(value * SCALE))


def load_font(size: int) -> ImageFont.FreeTypeFont:
    if not os.path.exists(FONT_PATH):
        raise FileNotFoundError(f"{FONT_PATH} 파일을 찾을 수 없습니다")
    return ImageFont.truetype(FONT_PATH, s(size))


def draw_centered_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: float,
    y: float,
    font: ImageFont.FreeTypeFont,
    fill: str,
) -> None:
    draw.text((s(x), s(y)), str(text), font=font, fill=fill, anchor="mm")


def draw_centered_text_with_spacing(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: float,
    y: float,
    font: ImageFont.FreeTypeFont,
    fill: str,
    spacing: float,
) -> None:
    text = str(text)
    if not text:
        return

    glyph_widths = [draw.textlength(char, font=font) for char in text]
    total_width = sum(glyph_widths) + s(spacing) * (len(text) - 1)
    current_x = s(x) - total_width / 2

    for char, width in zip(text, glyph_widths):
        draw.text((current_x, s(y)), char, font=font, fill=fill, anchor="lm")
        current_x += width + s(spacing)


def draw_card_background(img: Image.Image) -> None:
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [s(CARD_X), s(CARD_Y), s(CARD_X + CARD_WIDTH), s(CARD_Y + CARD_HEIGHT)],
        radius=s(CARD_RADIUS),
        fill=CARD_BG,
    )


def draw_grid(img: Image.Image) -> None:
    grid_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    grid_draw = ImageDraw.Draw(grid_layer)

    left = s(CARD_X)
    top = s(CARD_Y)
    right = s(CARD_X + CARD_WIDTH)
    bottom = s(CARD_Y + CARD_HEIGHT)
    spacing = s(GRID_SPACING)

    for x in range(left, right + 1, spacing):
        grid_draw.line([(x, top), (x, bottom)], fill=GRID_COLOR, width=s(GRID_WIDTH))

    for y in range(top, bottom + 1, spacing):
        grid_draw.line([(left, y), (right, y)], fill=GRID_COLOR, width=s(GRID_WIDTH))

    mask = Image.new("L", img.size, 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.rounded_rectangle(
        [left, top, right, bottom],
        radius=s(CARD_RADIUS),
        fill=255,
    )

    clipped_grid = Image.new("RGBA", img.size, (0, 0, 0, 0))
    clipped_grid.paste(grid_layer, (0, 0), mask)
    img.alpha_composite(clipped_grid)


def draw_title(draw: ImageDraw.ImageDraw, title_text: str) -> None:
    draw_centered_text_with_spacing(
        draw,
        title_text,
        TITLE_CENTER_X,
        TITLE_CENTER_Y,
        load_font(FONT_SIZE_TITLE),
        COLOR_TEXT_TITLE,
        TITLE_LETTER_SPACING,
    )


def draw_top_meta(draw: ImageDraw.ImageDraw, date_text: str, instagram_handle: str) -> None:
    date_font = load_font(FONT_SIZE_DATE)
    handle_font = load_font(FONT_SIZE_INSTAGRAM)

    date_bbox = draw.textbbox((0, 0), date_text, font=date_font)
    handle_bbox = draw.textbbox((0, 0), instagram_handle, font=handle_font)
    date_x = (s(CANVAS_WIDTH) - (date_bbox[2] - date_bbox[0])) / 2 - date_bbox[0]
    handle_x = (s(CANVAS_WIDTH) - (handle_bbox[2] - handle_bbox[0])) / 2 - handle_bbox[0]

    draw.text((date_x, s(DATE_Y) - date_bbox[1]), date_text, font=date_font, fill=COLOR_TEXT_TOP_META)
    draw.text(
        (handle_x, s(INSTAGRAM_Y) - handle_bbox[1]),
        instagram_handle,
        font=handle_font,
        fill=COLOR_TEXT_HANDLE,
    )


def draw_headers(draw: ImageDraw.ImageDraw) -> None:
    font = load_font(FONT_SIZE_HEADER)
    for header, x in HEADERS:
        draw_centered_text(draw, header, x, HEADER_Y, font, COLOR_TEXT_HEADER)


def get_border_color(status: str) -> str:
    if status == "highlight":
        return COLOR_BORDER_HIGHLIGHT
    if status == "up":
        return COLOR_BORDER_UP
    if status == "down":
        return COLOR_BORDER_DOWN
    return COLOR_BORDER_DEFAULT


def get_row_border_color(row: dict[str, Any], status: str) -> str:
    team = str(row.get("team", ""))
    return TEAM_BORDER_COLORS.get(team, get_border_color(status))


def draw_triangle(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    direction: str,
    size: float,
    fill: str,
) -> None:
    half = size / 2
    if direction == "up":
        points = [(x, y - half), (x - half, y + half), (x + half, y + half)]
    else:
        points = [(x, y + half), (x - half, y - half), (x + half, y - half)]
    draw.polygon([(s(px), s(py)) for px, py in points], fill=fill)


def draw_crown(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    width: float,
    height: float,
    fill: str,
) -> None:
    left = x - width / 2
    right = x + width / 2
    top = y - height / 2
    bottom = y + height / 2
    base_top = y + height * 0.12

    crown_points = [
        (left, base_top),
        (left + width * 0.14, top + height * 0.32),
        (left + width * 0.32, base_top),
        (x, top),
        (left + width * 0.68, base_top),
        (right - width * 0.14, top + height * 0.32),
        (right, base_top),
        (right - width * 0.08, bottom),
        (left + width * 0.08, bottom),
    ]
    draw.polygon([(s(px), s(py)) for px, py in crown_points], fill=fill)
    draw.rectangle(
        [s(left + width * 0.08), s(bottom - height * 0.22), s(right - width * 0.08), s(bottom)],
        fill=fill,
    )

    dot_radius = max(2, s(2.3))
    for dot_x, dot_y in [
        (left + width * 0.14, top + height * 0.32),
        (x, top),
        (right - width * 0.14, top + height * 0.32),
    ]:
        cx = s(dot_x)
        cy = s(dot_y)
        draw.ellipse([cx - dot_radius, cy - dot_radius, cx + dot_radius, cy + dot_radius], fill=fill)


def draw_row(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    y: float,
    force_normal: bool = False,
) -> None:
    status = "normal" if force_normal else str(row.get("status", "normal"))
    row_center_y = y + ROW_HEIGHT / 2
    border_color = get_row_border_color(row, status)

    draw.rounded_rectangle(
        [s(ROW_X), s(y), s(ROW_X + ROW_WIDTH), s(y + ROW_HEIGHT)],
        radius=s(ROW_RADIUS),
        fill=ROW_BG,
        outline=border_color,
        width=s(ROW_BORDER_WIDTH),
    )

    body_font = load_font(FONT_SIZE_BODY)
    team_font = load_font(FONT_SIZE_TEAM)

    draw_centered_text(draw, row.get("rank", ""), ROW_X_RANK, row_center_y, body_font, COLOR_TEXT_DEFAULT)
    draw_centered_text(draw, row.get("team", ""), ROW_X_TEAM, row_center_y, team_font, COLOR_TEXT_DEFAULT)
    draw_centered_text(draw, row.get("winrate", ""), ROW_X_WINRATE, row_center_y, body_font, COLOR_TEXT_DEFAULT)
    draw_centered_text(draw, row.get("gap", ""), ROW_X_GAP, row_center_y, body_font, COLOR_TEXT_DEFAULT)
    draw_centered_text(draw, row.get("streak", ""), ROW_X_STREAK, row_center_y, body_font, COLOR_TEXT_DEFAULT)

    if status == "first":
        draw_crown(draw, CROWN_X, row_center_y, CROWN_WIDTH, CROWN_HEIGHT, CROWN_COLOR)
    elif status == "up":
        draw_triangle(draw, ICON_X, row_center_y, "up", ICON_SIZE, UP_ICON_COLOR)
    elif status == "down":
        draw_triangle(draw, ICON_X, row_center_y, "down", ICON_SIZE, DOWN_ICON_COLOR)


def render_standings(
    title_text: str,
    rows: list[dict[str, Any]],
    output_path: str,
    date_text: str,
    instagram_handle: str = DEFAULT_INSTAGRAM_HANDLE,
) -> None:
    img = Image.new("RGBA", (s(CANVAS_WIDTH), s(CANVAS_HEIGHT)), COLOR_NAVY_BG)

    draw_card_background(img)
    draw_grid(img)

    draw = ImageDraw.Draw(img)
    draw_top_meta(draw, date_text, instagram_handle)
    draw_title(draw, title_text)
    draw_headers(draw)

    first_section = rows[:TABLE_SECTION_SIZE]
    second_section = rows[TABLE_SECTION_SIZE:TABLE_ROW_LIMIT]

    for index, row in enumerate(first_section):
        row_y = ROW_START_Y + index * (ROW_HEIGHT + ROW_GAP)
        draw_row(draw, row, row_y)

    if REPEAT_TABLE:
        for index, row in enumerate(second_section):
            row_y = SECOND_TABLE_START_Y + index * (ROW_HEIGHT + ROW_GAP)
            draw_row(draw, row, row_y)

    final_img = img.convert("RGB").resize((CANVAS_WIDTH, CANVAS_HEIGHT), Image.Resampling.LANCZOS)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    final_img.save(output, "PNG")


def build_rows_from_rankings(payload: dict[str, Any]) -> list[dict[str, str]]:
    rows = []
    for team in payload["teams"][:TABLE_ROW_LIMIT]:
        status = "first" if int(team["rank"]) == 1 else "normal"
        rows.append(
            {
                "rank": str(team["rank"]),
                "team": str(team["team"]),
                "winrate": str(team["win_rate"]),
                "gap": str(team["games_behind"]),
                "streak": str(team["streak"]),
                "status": status,
            }
        )
    return rows


def build_title_from_as_of(as_of: str) -> str:
    _, month, day = as_of.split("-")
    return f"{int(month)}월 {int(day)}일 순위"


def build_date_text_from_as_of(as_of: str) -> str:
    return as_of.replace("-", ".")


def build_output_path_from_as_of(as_of: str) -> str:
    return str(Path(OUTPUT_DIR) / f"{OUTPUT_FILENAME_PREFIX}_{as_of.replace('-', '')}.png")


def print_generation_check(payload: dict[str, Any], output_path: str) -> None:
    as_of = str(payload["as_of"])
    title_text = build_title_from_as_of(as_of)
    date_text = build_date_text_from_as_of(as_of)
    rows = build_rows_from_rankings(payload)
    source_dates = payload.get("source_dates", {})
    date_correction = payload.get("date_correction")
    integrity = payload.get("integrity", {})
    mismatches = integrity.get("team_vs_mismatches", [])
    today = datetime.now().date()
    as_of_date = datetime.strptime(as_of, "%Y-%m-%d").date()

    print()
    print("[데이터 갱신 확인]")
    print(f"- 공식 페이지 기준일: {as_of}")
    if date_correction:
        print(
            "- 기준일 보정: "
            f"KBO 표시일 {date_correction['from']} -> 실제 반영 경기일 {date_correction['to']}"
        )
        print(f"  * 근거: {date_correction['reason']}")
    if as_of_date == today:
        print("- 기준일 상태: 오늘 날짜 기준 최신 데이터로 확인했습니다.")
    elif as_of_date < today:
        days_old = (today - as_of_date).days
        print(f"- 기준일 상태: 오늘보다 {days_old}일 전 데이터입니다. 공식 페이지에 오늘 결과가 아직 반영되지 않았을 수 있습니다.")
    else:
        print("- 기준일 상태: 기준일이 실행일보다 미래입니다. 공식 페이지 날짜를 확인해 주세요.")

    print(f"- 팀 데이터 확인: {len(rows)}개 팀 순위 데이터를 가져왔습니다.")
    if source_dates:
        print(
            "- 원본 날짜 필드: "
            f"기준문구={source_dates.get('as_of', '')}, "
            f"달력값={source_dates.get('calendar_value', '')}, "
            f"숨은검색일={source_dates.get('hidden_search_date', '')}"
        )
    if integrity.get("team_vs_totals_checked"):
        if mismatches:
            if date_correction:
                print("- 전체 갱신 확인: 보정 완료. 순위표와 일정 API 완료 경기 결과가 일치합니다.")
            else:
                print("- 전체 갱신 확인: 실패. 순위표와 팀간 승패표 합계가 서로 다릅니다.")
            for mismatch in mismatches:
                print(
                    f"  * {mismatch['team']}: "
                    f"순위표 {mismatch['ranking']} / 팀간승패표 {mismatch['team_vs_total']}"
                )
        else:
            print("- 전체 갱신 확인: 통과. 순위표와 팀간 승패표 합계가 일치합니다.")
    else:
        print("- 전체 갱신 확인: 팀간 승패표 합계를 찾지 못해 교차 검증하지 못했습니다.")
    print(f"- 날짜 반영 확인: 제목 '{title_text}', 상단 날짜 '{date_text}', 파일명 '{Path(output_path).name}'에 같은 기준일을 적용합니다.")
    print()
    print("[생성 예정 순위]")
    print("순위  팀      승률    게임차   연승/패")
    print("----  ------  ------  ------  ------")
    for row in rows:
        print(
            f"{row['rank']:>2}    "
            f"{row['team']:<6}  "
            f"{row['winrate']:>6}  "
            f"{row['gap']:>6}  "
            f"{row['streak']:<6}"
        )
    print()
    print(f"생성 예정 파일: {output_path}")


def ask_generation_approval() -> bool:
    try:
        answer = input("이 기준일 데이터로 이미지를 최종 생성할까요? [y/N] ").strip().lower()
    except EOFError:
        return False

    return answer in {"y", "yes", "예", "네"}


def has_integrity_mismatch(payload: dict[str, Any]) -> bool:
    if payload.get("date_correction"):
        return False

    integrity = payload.get("integrity", {})
    return bool(integrity.get("team_vs_mismatches"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch live KBO rankings and render a standings image.")
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Skip the final generation approval prompt.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Render even when KBO source integrity checks fail.",
    )
    args = parser.parse_args()

    try:
        payload = fetch_rankings()
        output_path = build_output_path_from_as_of(payload["as_of"])
        print_generation_check(payload, output_path)

        if has_integrity_mismatch(payload) and not args.force:
            print("KBO 원본 데이터가 부분 갱신 상태로 보여 생성을 중단했습니다. 그래도 만들려면 --force를 붙여 실행하세요.")
            return 1

        if not args.yes and not ask_generation_approval():
            print("생성을 취소했습니다.")
            return 1

        render_standings(
            build_title_from_as_of(payload["as_of"]),
            build_rows_from_rankings(payload),
            output_path,
            build_date_text_from_as_of(payload["as_of"]),
        )
    except FileNotFoundError as exc:
        print(exc)
        return 1

    print(f"saved: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
