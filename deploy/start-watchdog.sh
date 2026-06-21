#!/usr/bin/env bash
set -euo pipefail

pkill -u li923745997 -f "douyin-watchdog-loop" 2>/dev/null || true

setsid nohup bash -c '
  exec -a douyin-watchdog-loop bash -c "
    while true; do
      /home/li923745997/bin/douyin-watchdog.sh
      sleep 60
    done
  "
' >/home/li923745997/douyin-watchdog-loop.log 2>&1 < /dev/null &

sleep 2
pgrep -a -u li923745997 -f "douyin-watchdog-loop|cloudflared tunnel|uvicorn main:app" || true
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8001/
