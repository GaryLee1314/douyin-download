#!/usr/bin/env bash
set -euo pipefail

export XDG_RUNTIME_DIR=/run/user/1001
export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1001/bus

if systemctl --user status >/dev/null 2>&1; then
  systemctl --user start douyin-download.service || true
  systemctl --user start cloudflared-douyin.service || true
fi

if ! pgrep -u li923745997 -f "uvicorn main:app --host 127.0.0.1 --port 8001" >/dev/null 2>&1; then
  cd /home/li923745997/douyin-download
  nohup /home/li923745997/.local/bin/uv run uvicorn main:app --host 127.0.0.1 --port 8001 >/home/li923745997/douyin-uvicorn.log 2>&1 &
fi

if ! pgrep -u li923745997 -f "cloudflared tunnel --config /home/li923745997/.cloudflared/config.yml run" >/dev/null 2>&1; then
  nohup /home/li923745997/.local/bin/cloudflared tunnel --config /home/li923745997/.cloudflared/config.yml run >/home/li923745997/cloudflared.log 2>&1 &
fi
