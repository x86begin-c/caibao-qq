#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "${1:-}" != "native" ] && command -v docker >/dev/null && docker compose version >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  docker compose up -d --build --wait
  docker compose port console 3000
  docker compose exec -T console python -c "from pathlib import Path; p=Path('/app/data/setup-code'); print('一次性初始化码 '+p.read_text().strip() if p.exists() else '请使用已设置的管理员账号登录。')"
else
  exec python3 scripts/start.py
fi
