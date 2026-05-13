# KBO Standings Discord Automation Roadmap

## Final Goal

경기가 있는 날에만 자동화가 작동한다. 당일 KBO 모든 경기가 종료되고, 공식 KBO 순위표에 당일 경기 결과가 모두 반영된 것이 확인되면 순위표 PNG를 생성한다. 그 다음 룰 기반으로 해시태그 5개를 생성하고, 디스코드 봇으로 순위표 이미지와 해시태그를 지정 채널에 전송한다.

이번 범위에서 제외하는 것:

- Instagram 자동 업로드
- OpenAI 또는 다른 AI 모델을 이용한 해시태그 생성
- 수동 승인 프롬프트

이번 범위에서 반드시 포함하는 것:

- 경기일 여부 확인
- 모든 경기 종료 감지
- 공식 순위표 반영 확인
- PNG 생성
- 해시태그 5개 생성
- 디스코드 봇 전송
- 날짜별 중복 전송 방지

## Existing Code To Reuse

| Purpose | Existing File | Notes |
| --- | --- | --- |
| 경기 상태 확인 | `kbo_game_alert/kbo_discord_alert.py` | KBO 영어 스코어보드 파싱, `Game` 모델, `scheduled/live/final/canceled/postponed/suspended` 상태 판정 로직 보유 |
| 디스코드 봇 전송 참고 | `kbo_game_alert/kbo_discord_alert.py` | 현재 텍스트 메시지 전송 로직이 있음. 이번 목표에는 이미지 첨부 전송이 추가로 필요 |
| 순위표 수집 | `kbo_ranking/sources/kbo_official.py` | KBO 공식 팀 순위 페이지 수집, 파싱, 무결성 확인, 기준일 보정 로직 보유 |
| 순위표 이미지 생성 | `render_standings.py` | `render_standings()`, `build_rows_from_rankings()`, `build_title_from_as_of()`, `build_date_text_from_as_of()`, `build_output_path_from_as_of()` 재사용 가능 |
| 기존 상태 저장 패턴 | `kbo_game_alert/.kbo_alert_state.json` | JSON 파일 기반 상태 저장 패턴 참고 가능 |

## High-Level Flow

```text
1. 한국시간 오늘 날짜 결정
2. 오늘 KBO 경기 목록 조회
3. 경기 목록이 비어 있으면 no_games 기록 후 종료
4. 경기 목록이 있으면 모든 경기 종료까지 주기적으로 확인
5. 모든 경기 종료 후 당일 final 경기 결과와 승리팀 목록 계산
6. KBO 공식 순위표를 반복 조회
7. 공식 순위표에 오늘 경기 결과가 모두 반영됐는지 검증
8. 검증 통과 시 순위표 PNG 생성
9. 승리팀 목록과 날짜를 기반으로 해시태그 5개 생성
10. 디스코드 봇으로 PNG 파일과 해시태그 메시지 전송
11. 날짜별 상태 파일에 discord_sent 기록
```

## Target Behavior

### 경기가 없는 날

- 오늘 경기 목록이 없으면 아무 이미지도 만들지 않는다.
- 디스코드에도 아무 메시지도 보내지 않는다.
- 상태 파일에는 `no_games`를 기록한다.

예상 상태:

```json
{
  "date": "2026-05-13",
  "state": "no_games",
  "games": [],
  "checked_at": "2026-05-13T12:00:00+09:00"
}
```

### 경기가 아직 진행 중인 날

- `scheduled` 또는 `live` 경기가 하나라도 있으면 대기한다.
- PNG 생성, 해시태그 생성, 디스코드 전송을 하지 않는다.
- 다음 interval에 다시 스코어보드를 확인한다.

### 모든 경기가 종료된 날

- 모든 경기가 종료성 상태이면 다음 단계로 넘어간다.
- 종료성 상태는 기본적으로 `final`, `canceled`, `postponed`이다.
- `suspended`는 자동 전송하지 않는 정책을 권장한다.

### 순위표 반영 전

- 공식 순위표가 아직 오늘 경기 결과를 반영하지 않았으면 대기한다.
- 일정 간격으로 재시도한다.
- 재시도 한도를 넘으면 `failed` 또는 `manual_review`로 기록한다.

### 순위표 반영 후

- 순위표 PNG를 생성한다.
- 해시태그 5개를 생성한다.
- 디스코드로 이미지와 해시태그를 전송한다.
- 성공하면 `discord_sent` 상태를 기록한다.

## State Machine

날짜별 상태 파일을 둔다. 권장 경로:

```text
data/automation/YYYY-MM-DD.json
```

상태 목록:

| State | Meaning | Terminal |
| --- | --- | --- |
| `watching_games` | 오늘 경기 상태 확인 중 | no |
| `no_games` | 오늘 편성 경기가 없음 | yes |
| `games_closed` | 모든 경기가 종료성 상태 | no |
| `manual_review` | 자동 처리하기 애매한 상태, 사람 확인 필요 | yes |
| `verifying_standings` | 공식 순위표 반영 확인 중 | no |
| `standings_verified` | 순위표 반영 검증 완료 | no |
| `rendered` | PNG 생성 완료 | no |
| `discord_sent` | 디스코드 전송 완료 | yes |
| `failed` | 재시도 불가 또는 한도 초과 | yes |

예상 상태 파일:

```json
{
  "date": "2026-05-13",
  "state": "discord_sent",
  "games_closed_at": "2026-05-13T22:37:41+09:00",
  "standings_verified_at": "2026-05-13T23:04:12+09:00",
  "rendered_at": "2026-05-13T23:04:14+09:00",
  "discord_sent_at": "2026-05-13T23:04:17+09:00",
  "rendered_image_path": "output/standings_20260513.png",
  "hashtags": [
    "#프로야구",
    "#5월13일",
    "#KIA타이거즈",
    "#LG트윈스",
    "#롯데자이언츠"
  ],
  "discord_message_id": "1234567890123456789",
  "attempts": {
    "scoreboard": 72,
    "standings": 4,
    "discord": 1
  }
}
```

## Game Detection Design

### Data Source

기존 `kbo_game_alert/kbo_discord_alert.py`의 KBO 영어 스코어보드 사용.

```text
https://eng.koreabaseball.com/Schedule/Scoreboard.aspx?searchDate=YYYY-MM-DD
```

재사용 후보:

- `scoreboard_url(game_date)`
- `fetch_text(url)`
- `parse_schedule(document, game_date)`
- `Game` dataclass
- `game_state(raw_status, away_score, home_score)`

### Game State Policy

| State | Meaning | Automation Handling |
| --- | --- | --- |
| `scheduled` | 시작 전 | wait |
| `live` | 진행 중 | wait |
| `final` | 종료 | closed |
| `canceled` | 취소 | closed, no winner |
| `postponed` | 순연 | closed, no winner |
| `suspended` | 서스펜디드 | recommended: manual_review |

초기 구현 권장:

```text
closed_states = {"final", "canceled", "postponed"}
manual_review_states = {"suspended"}
```

판정:

```text
if no games:
    state = no_games
elif any(game.state in manual_review_states for game in games):
    state = manual_review
elif all(game.state in closed_states for game in games):
    state = games_closed
else:
    state = watching_games
```

## Winner Extraction

승리팀은 `final` 경기만 대상으로 계산한다.

규칙:

- `away_score > home_score`: away team 승리
- `away_score < home_score`: home team 승리
- `away_score == home_score`: 무승부, 승리팀 없음
- `canceled`, `postponed`, `suspended`: 승리팀 없음

예상 함수:

```python
def extract_winning_teams(games: list[Game]) -> list[str]:
    ...
```

반환값 예:

```python
["KIA", "LG", "롯데", "삼성", "한화"]
```

주의:

- 영어 스코어보드의 팀 표기가 기존 `TEAM_KO` 매핑과 맞는지 확인해야 한다.
- 최종 해시태그 로직은 한국어 팀 약칭 기준으로 통일하는 것이 좋다.

## Team Name Normalization

경기 데이터, 순위표 데이터, 해시태그 데이터의 팀명 표기가 다를 수 있다. 내부 표준 팀명은 현재 순위표에서 쓰는 한국어 약칭 기준으로 맞춘다.

표준 팀명:

```text
LG
KT
SSG
삼성
NC
KIA
두산
롯데
한화
키움
```

영어 스코어보드에서 들어올 수 있는 값은 표준 팀명으로 변환한다.

예상 매핑:

```python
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
    "SSG Landers": "SSG"
}
```

## Standings Verification

디스코드 전송 전에 반드시 공식 순위표 반영 여부를 확인한다.

### Minimum Verification

최소 조건:

- `fetch_rankings()`가 성공한다.
- `payload["teams"]`가 10개 팀을 가진다.
- `payload["as_of"]`가 오늘 날짜이거나, `date_correction.to`가 오늘 날짜다.
- `integrity.team_vs_mismatches`가 없거나, `date_correction`으로 보정 완료된 상태다.

### Strong Verification

권장 조건:

- 경기 시작 전 또는 전날 기준 순위표 snapshot을 저장한다.
- 당일 `final` 경기 결과로 각 팀의 승/패/무 증가분을 계산한다.
- 최신 공식 순위표의 팀별 승/패/무가 `baseline + today_delta`와 일치하는지 확인한다.

초기 구현은 최소 검증으로 시작할 수 있지만, 자동 전송 정확도를 높이려면 strong verification을 목표로 한다.

### Baseline Snapshot

권장 운영:

- 매일 낮 또는 첫 경기 전 공식 순위표 snapshot 저장
- 저장 경로: `data/baseline/YYYY-MM-DD.json`
- 자동화가 밤에 순위표 반영 여부를 검증할 때 사용

baseline이 없을 때 정책:

- 보수적 정책: 자동 전송 중단, `manual_review`
- 실용 정책: 기존 `kbo_official.py`의 `integrity`와 `date_correction`만으로 판단

정확성 우선이면 보수적 정책이 낫다.

## PNG Rendering

기존 `render_standings.py` 함수를 직접 호출한다.

예상 흐름:

```python
payload = fetch_rankings()
output_path = build_output_path_from_as_of(payload["as_of"])

render_standings(
    build_title_from_as_of(payload["as_of"]),
    build_rows_from_rankings(payload),
    output_path,
    build_date_text_from_as_of(payload["as_of"]),
)
```

렌더링 후 확인:

- 파일이 존재해야 한다.
- 파일 크기가 0보다 커야 한다.
- 이미지 사이즈가 `1080x1350`이어야 한다.
- 파일명 날짜가 `payload["as_of"]`와 일치해야 한다.

주의:

- 자동화에서는 `render_standings.py`의 `input()` 승인 프롬프트를 사용하지 않는다.
- subprocess로 `python render_standings.py -y`를 호출하는 것보다 내부 함수를 import하는 편이 상태 관리가 쉽다.

## Hashtag Generation

AI를 사용하지 않는다. 완전히 deterministic한 로직으로 생성한다.

### Required Output

항상 총 5개 해시태그를 만든다.

필수 태그:

1. `#프로야구`
2. 날짜 태그. 예: `#5월13일`

나머지 3개:

- 당일 승리팀 중 인기순 우선순위가 높은 3팀의 팀 해시태그
- 승리팀이 3팀 미만이면 fallback 태그로 채운다.

### Team Popularity Priority

사용자가 직접 조정할 수 있는 고정 리스트로 둔다.

초안:

```python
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
```

이 순서는 나중에 사용자가 원하는 순서로 바꾸면 된다.

### Team Hashtags

```python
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
```

### Fallback Hashtags

승리팀 태그가 3개 미만일 때 채운다.

```python
FALLBACK_HASHTAGS = [
    "#KBO리그",
    "#야구",
    "#오늘의야구",
    "#KBO순위",
    "#야구스타그램",
]
```

### Hashtag Function

예상 함수:

```python
def build_hashtags(as_of: date, winning_teams: list[str]) -> list[str]:
    required = ["#프로야구", f"#{as_of.month}월{as_of.day}일"]
    winners = sorted_unique_winners_by_popularity(winning_teams)
    team_tags = [TEAM_HASHTAGS[team] for team in winners[:3]]
    return fill_to_five(required + team_tags, FALLBACK_HASHTAGS)
```

예시:

```text
as_of = 2026-05-13
winning_teams = ["LG", "KIA", "NC", "키움", "삼성"]

result:
#프로야구 #5월13일 #KIA타이거즈 #LG트윈스 #삼성라이온즈
```

취소가 많아 승리팀이 2팀인 경우:

```text
#프로야구 #5월13일 #KIA타이거즈 #LG트윈스 #KBO리그
```

## Discord Sending

이번 목표는 디스코드 봇 전송이다. 웹훅이 아니라 봇 토큰 기반으로 전송한다.

### Expected Env

사용자는 이미 `.env` 파일을 준비했다고 했다. 구현 시 실제 key 이름을 확인해야 한다.

권장 key:

```env
DISCORD_BOT_TOKEN=...
DISCORD_CHANNEL_ID=...
DISCORD_CHANNEL_NAME=...
```

현재 `kbo_game_alert/.env.example`은 다음 형태를 사용한다.

```env
DISCORD_BOT_TOKEN=your_bot_token_here
DISCORD_CHANNEL_ID=123456789012345678
DISCORD_USERNAME=KBO 경기 알림
```

채널 이름만 있는 경우:

- Discord API에서 guild의 channel list를 조회해 이름으로 channel id를 찾아야 한다.
- 이 경우 `DISCORD_GUILD_ID`가 추가로 필요할 수 있다.

권장:

- 가능하면 `DISCORD_CHANNEL_ID`를 사용한다.
- 채널 이름은 로그 표시용 또는 설정 확인용으로만 둔다.

### Message Format

디스코드 메시지는 간단하게 해시태그만 보낸다.

예:

```text
#프로야구 #5월13일 #KIA타이거즈 #LG트윈스 #삼성라이온즈
```

첨부:

```text
output/standings_20260513.png
```

추가 정보 문구는 초기 버전에서는 넣지 않는 편이 좋다. 인스타 업로드용으로 복사하기 쉬워야 하기 때문이다.

### Discord API Endpoint

봇 메시지 전송:

```text
POST https://discord.com/api/v10/channels/{channel_id}/messages
```

이미지 첨부가 있으므로 `multipart/form-data` 요청이 필요하다.

전송 성공 조건:

- HTTP status가 200 또는 201 계열이다.
- response JSON에 message `id`가 있다.
- 상태 파일에 `discord_message_id`를 저장한다.

## Duplicate Prevention

중복 방지는 필수다.

규칙:

- `data/automation/YYYY-MM-DD.json`의 `state`가 `discord_sent`이면 같은 날짜에는 다시 전송하지 않는다.
- 이미지 파일이 이미 있어도 `discord_sent`가 아니면 이후 단계부터 재시도할 수 있다.
- 디스코드 전송 성공 후 상태 저장에 실패할 가능성에 대비해, 성공 response는 로그에 반드시 남긴다.

수동 재전송:

- 초기 버전에서는 지원하지 않아도 된다.
- 필요하면 나중에 `--force-send` 옵션을 추가한다.

## Suggested Module Layout

기존 코드를 크게 흔들지 않는 방향:

```text
kbo_ranking/
  discord_automation.py   # 전체 루프와 상태 머신
  game_status.py          # 스코어보드 조회/파싱/승리팀 계산
  hashtags.py             # 룰 기반 해시태그 생성
  discord_bot.py          # 봇 메시지와 이미지 첨부 전송
  automation_state.py     # 날짜별 상태 파일 read/write
  standings_verify.py     # 순위표 반영 검증
```

초기에는 파일 수를 줄여도 된다.

최소 구현:

```text
kbo_ranking/
  discord_automation.py
  hashtags.py
  discord_bot.py
```

그리고 기존 `kbo_game_alert/kbo_discord_alert.py`와 `render_standings.py`를 import해 재사용한다.

## CLI Proposal

운영 명령:

```bash
python -m kbo_ranking discord-automate
```

디버그 명령:

```bash
python -m kbo_ranking discord-automate --once
python -m kbo_ranking discord-automate --dry-run
python -m kbo_ranking discord-automate --date 2026-05-13
python -m kbo_ranking discord-automate --skip-discord
```

옵션:

| Option | Meaning |
| --- | --- |
| `--once` | 한 번만 확인하고 종료 |
| `--dry-run` | 이미지 생성/디스코드 전송 없이 판단 결과만 출력 |
| `--date YYYY-MM-DD` | 특정 날짜 기준으로 테스트 |
| `--skip-discord` | PNG와 해시태그까지만 만들고 전송하지 않음 |
| `--interval SECONDS` | 경기 상태 확인 주기 |
| `--standings-interval SECONDS` | 순위표 반영 확인 주기 |

## Polling Defaults

권장 기본값:

```text
scoreboard interval: 60 seconds
standings verification interval: 120 seconds
minimum interval guard: 10 seconds
standings max wait: 90 minutes
```

운영 방식:

- 서버에서 장기 실행 프로세스로 돌린다.
- 경기가 없거나 디스코드 전송 완료 후에는 해당 날짜 terminal 상태가 된다.
- 다음 날짜에는 새 상태 파일로 다시 시작한다.

## Failure Handling

| Failure | Action |
| --- | --- |
| 스코어보드 요청 실패 | 로그 남기고 다음 interval 재시도 |
| 스코어보드 파싱 결과 이상 | `failed`보다는 재시도 우선 |
| 오늘 경기 없음 | `no_games` 기록 |
| `scheduled/live` 존재 | 계속 대기 |
| `suspended` 존재 | 권장: `manual_review` |
| 순위표 fetch 실패 | 순위표 interval로 재시도 |
| 순위표가 오늘 결과 미반영 | 최대 대기 시간까지 재시도 |
| 순위표 무결성 실패 | 재시도 후 한도 초과 시 `manual_review` |
| PNG 생성 실패 | `failed` 기록 |
| 해시태그 생성 실패 | `failed` 기록. 단, 로직 기반이라 거의 없어야 함 |
| 디스코드 전송 실패 | 제한 재시도 후 `failed` |
| 디스코드 성공 후 상태 저장 실패 | response message id를 로그에 남김 |

## Logging

로그는 운영자가 나중에 원인을 알 수 있게 이벤트 중심으로 남긴다.

필수 로그:

- 오늘 날짜
- 발견한 경기 수
- 경기별 상태 요약
- 모든 경기 종료 감지 시각
- 승리팀 목록
- 순위표 기준일
- 순위표 반영 검증 결과
- 생성된 PNG 경로
- 생성된 해시태그 5개
- 디스코드 전송 성공 message id
- 실패 response body

예:

```text
2026-05-13T18:00:02+09:00 games_found count=5
2026-05-13T22:37:41+09:00 games_closed final=5 canceled=0 postponed=0
2026-05-13T22:37:41+09:00 winners=KIA,LG,삼성,NC,키움
2026-05-13T22:39:42+09:00 standings_not_ready as_of=2026-05-12
2026-05-13T23:04:12+09:00 standings_verified as_of=2026-05-13
2026-05-13T23:04:14+09:00 rendered output/standings_20260513.png
2026-05-13T23:04:15+09:00 hashtags="#프로야구 #5월13일 #KIA타이거즈 #LG트윈스 #삼성라이온즈"
2026-05-13T23:04:17+09:00 discord_sent message_id=1234567890123456789
```

## Implementation Milestones

### Milestone 1: Dry-Run 판단기

목표:

- 오늘 경기 목록 조회
- 경기 있음/없음 판단
- 모든 경기 종료 여부 판단
- 승리팀 추출
- 해시태그 5개 생성
- 디스코드 전송 없음

성공 기준:

- `--once --dry-run`으로 현재 상태와 생성될 해시태그를 확인할 수 있다.

### Milestone 2: 순위표 반영 확인 연결

목표:

- `fetch_rankings()`를 이용해 공식 순위표를 가져온다.
- 오늘 기준 순위표인지 확인한다.
- 무결성 검증 실패 시 전송하지 않는다.

성공 기준:

- 순위표 반영 전에는 `standings_not_ready`로 대기한다.
- 반영 후에만 다음 단계로 넘어간다.

### Milestone 3: PNG 생성

목표:

- 검증 통과 후 `render_standings.py`의 함수로 PNG를 생성한다.

성공 기준:

- `output/standings_YYYYMMDD.png`가 생성된다.
- 이미지 파일 검증을 통과한다.

### Milestone 4: 디스코드 이미지 전송

목표:

- 봇 토큰과 채널 ID를 사용해 PNG 파일을 첨부 전송한다.
- 메시지 본문은 해시태그 5개로 한다.

성공 기준:

- 디스코드 채널에 이미지와 해시태그가 올라간다.
- response message id를 저장한다.

### Milestone 5: 날짜별 상태와 중복 방지

목표:

- `data/automation/YYYY-MM-DD.json` 상태 파일을 사용한다.
- `discord_sent` 상태면 재전송하지 않는다.

성공 기준:

- 같은 날짜에 여러 번 실행해도 디스코드 메시지는 한 번만 올라간다.

## Open Decisions Before Coding

구현 전에 확인할 것:

1. `.env` 파일 위치: 프로젝트 루트인지, `kbo_game_alert/.env`인지.
2. 디스코드 채널 설정: `DISCORD_CHANNEL_ID`가 있는지, 채널 이름만 있는지.
3. 인기팀 순위 최종값.
4. `suspended` 발생 시 자동 중단으로 확정할지.
5. baseline snapshot 없이 최소 검증으로 시작할지, strong verification까지 바로 구현할지.

권장 결정:

- `.env`는 프로젝트 루트 또는 명시 경로 하나로 통일.
- 디스코드는 `DISCORD_CHANNEL_ID` 사용.
- 해시태그 인기순은 사용자가 직접 리스트 수정 가능하게 상수화.
- `suspended`는 `manual_review`.
- 첫 구현은 최소 검증으로 만들고, 이후 baseline snapshot 기반 strong verification을 추가.
