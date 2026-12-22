#!/bin/zsh
# 아이맥에서 과거 댓글 소급 수집을 매일 새벽 04:17에 자동 실행하도록 launchd 에 등록한다.
#   설치:   zsh scripts/launchd/install_comment_backfill.sh
#   제거:   zsh scripts/launchd/install_comment_backfill.sh --remove
#   지금 한 번 실행: launchctl kickstart -k gui/$(id -u)/com.letspeople.comment-backfill
# 매번 git pull --rebase --autostash → 수집(하루 120작업, 막히면 중단) → data/comments 만 push. 로그: ~/Library/Logs/letspeople-comment-backfill.log
# 맥이 잠자기 중이면 깨어난 뒤 바로 실행된다. 남은 양은 `python3 scripts/backfill_person_comments.py --status`.
set -e
LABEL="com.letspeople.comment-backfill"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
if [ "$1" = "--remove" ]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "제거했습니다: $LABEL"
  exit 0
fi
PY="$(command -v python3)"
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/zsh</string><string>-lc</string>
    <string>cd "$REPO" &amp;&amp; git pull -q --rebase --autostash origin main ; "$PY" scripts/backfill_person_comments.py --since 2018 --max-jobs 120 --people 20 --push</string>
  </array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>4</integer><key>Minute</key><integer>17</integer></dict>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/letspeople-comment-backfill.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/letspeople-comment-backfill.log</string>
  <key>ProcessType</key><string>Background</string>
  <key>LowPriorityIO</key><true/>
  <key>Nice</key><integer>10</integer>
</dict>
</plist>
EOF
plutil -lint "$PLIST"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "등록했습니다: 매일 04:17 · 저장소 $REPO · 로그 ~/Library/Logs/letspeople-comment-backfill.log"
