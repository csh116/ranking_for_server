# KBO Discord Game Alert

KBO 경기가 실제로 시작되거나 종료되면 Discord 봇 또는 웹훅으로 알림을 보내는 작은 파이썬 스크립트입니다. 공식 스코어보드가 취소, 순연, 서스펜디드 같은 상태 문자열을 표시하면 그 상태 변경도 알립니다.

데이터는 KBO 공식 영어 스코어보드 페이지를 확인합니다.

```text
https://eng.koreabaseball.com/Schedule/Scoreboard.aspx
```

## 준비

봇으로 보낼 때는 Discord Developer Portal의 봇 토큰과 메시지를 보낼 채널 ID를 `.env` 파일에 넣습니다.

```bash
cp .env.example .env
```

그다음 `.env`를 열어서 아래 값을 실제 값으로 바꿉니다.

```env
DISCORD_BOT_TOKEN=봇_토큰
DISCORD_CHANNEL_ID=채널_ID
```

채널 ID는 Discord 설정에서 개발자 모드를 켠 뒤 채널을 우클릭하고 `Copy Channel ID`로 복사합니다. `.env` 파일을 만들면 이후에는 파이썬 파일만 실행하면 됩니다.

웹훅으로 보낼 수도 있습니다.

```env
DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
```

## 실행

한 번만 확인:

```bash
python3 kbo_discord_alert.py --once
```

계속 확인:

```bash
python3 kbo_discord_alert.py
```

기본 확인 주기는 60초입니다. 바꾸려면:

```bash
KBO_ALERT_INTERVAL=30 python3 kbo_discord_alert.py
```

기본은 한국시간 기준 오늘 경기만 확인합니다. 전날 경기도 같이 보고 싶으면:

```bash
KBO_DAY_OFFSETS=-1,0 python3 kbo_discord_alert.py
```

## 테스트

봇 토큰과 채널 권한이 맞는지 Discord 테스트 메시지 보내기:

```bash
python3 kbo_discord_alert.py --test-message
```

Discord로 보내지 않고 현재 파싱되는 경기 목록만 확인:

```bash
python3 kbo_discord_alert.py --once --dry-run --list-games
```

Discord로 보내지 않고 알림 발생 여부만 확인:

```bash
python3 kbo_discord_alert.py --once --dry-run
```

## 중복 알림 방지

스크립트는 `.kbo_alert_state.json`에 마지막으로 본 경기 상태를 저장합니다. 그래서 같은 경기의 시작/종료 알림을 반복해서 보내지 않습니다.

처음 실행할 때 이미 진행 중이거나 종료된 경기가 있으면 알림이 나갈 수 있습니다. 운영 전에 한 번 아래 명령으로 상태 파일을 먼저 만들어두면 이후 변화부터 알림을 받습니다.

```bash
python3 kbo_discord_alert.py --once --dry-run --list-games
```

## 백그라운드 실행 예시

터미널을 닫아도 계속 돌리고 싶으면 macOS/Linux에서 `nohup`을 사용할 수 있습니다.

```bash
nohup python3 kbo_discord_alert.py > kbo-alert.log 2>&1 &
```
