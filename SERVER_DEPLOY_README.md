# KBO Discord Automation Server Bundle

이 폴더는 KBO 순위표 Discord 자동화 서버 이전용 묶음입니다.

## 포함 파일

- `kbo_ranking/`: 순위표 수집, 검증, 상태 저장, 해시태그, Discord 자동화 코드
- `kbo_game_alert/`: KBO 영어 스코어보드 파싱 코드
- `render_standings.py`: 순위표 PNG 생성 코드
- `DISCORD_AUTOMATION_ROADMAP.md`: 구현 기준 문서
- `.env.example`: 서버에서 만들어야 할 환경변수 예시
- `requirements.txt`: Python 의존성

## 서버 준비

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

`.env.example`을 참고해서 서버에 `.env`를 만듭니다.

```env
DISCORD_BOT_TOKEN=...
DISCORD_CHANNEL_ID=...
```

## 실행

현재 상태만 확인:

```bash
python -m kbo_ranking discord-automate --once --dry-run
```

이미지 생성까지만 확인:

```bash
python -m kbo_ranking discord-automate --once --skip-discord
```

운영 실행:

```bash
python -m kbo_ranking discord-automate
```

운영 실행은 계속 살아있는 프로세스입니다. 경기 전/경기 중에는 `KBO_AUTOMATION_INTERVAL`
간격으로 확인하고, 경기 종료 후 순위표 반영을 기다릴 때는 `KBO_STANDINGS_INTERVAL`
간격으로 확인합니다. 오늘 작업이 이미 끝난 상태(`discord_sent`, `no_games` 등)면
`KBO_IDLE_INTERVAL` 간격으로 다시 확인하다가 한국 시간 기준 날짜가 바뀌면 새 날짜를
자동으로 감시합니다.

```env
KBO_AUTOMATION_INTERVAL=60
KBO_STANDINGS_INTERVAL=120
KBO_IDLE_INTERVAL=3600
```

## 상태 파일

날짜별 상태는 기본적으로 아래에 저장됩니다.

```text
data/automation/YYYY-MM-DD.json
```

`state`가 `discord_sent`이면 같은 날짜에는 다시 전송하지 않습니다.

## 주의

`render_standings.py`는 현재 폰트 경로가 아래처럼 로컬 Mac 경로로 잡혀 있습니다.

```text
/Users/s.h.choi/Library/Fonts/esamanru OTF Medium.otf
```

서버에도 같은 폰트를 설치하거나, `render_standings.py`의 `FONT_PATH`를 서버 폰트 경로로 바꿔야 PNG 생성이 됩니다.
