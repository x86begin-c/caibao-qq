#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "${1:-}" = "qq" ]; then
  export CAIBAO_QQ_COUNT="${2:-1}"
  case "$CAIBAO_QQ_COUNT" in
    1) set -- ;;
    2) set -- --profile qq2 ;;
    3) set -- --profile qq2 --profile qq3 ;;
    *) echo '用法：sh start.sh qq [1|2|3]' >&2; exit 2 ;;
  esac
  set -- -f compose.yaml -f compose.qq.yaml "$@"
  docker compose version >/dev/null && docker info >/dev/null || {
    echo '服务器 QQ 模式需要 Docker Engine 和 Compose v2。' >&2
    exit 1
  }
  qq_image=$(docker compose "$@" config --images qq1 | sed '/^caibao-console:local$/d')
  if [ -z "$qq_image" ] || ! docker image inspect "$qq_image" >/dev/null 2>&1; then
    echo '缺少本地授权的 NapCat-Docker 镜像，未改动现有服务。' >&2
    echo '请由部署人员导入可信镜像，在 .env 指定 NAPCAT_IMAGE 后重新运行。详见 docs/server-qq.md。' >&2
    exit 1
  fi
elif [ "${1:-}" = "native" ] || ! command -v docker >/dev/null || ! docker compose version >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
  exec python3 scripts/start.py
else
  set --
fi
# Reuse only an existing default installation. Explicit project selections always win.
if [ -z "${COMPOSE_PROJECT_NAME:-}" ] &&
   ! grep -Eq '^[[:space:]]*(export[[:space:]]+)?COMPOSE_PROJECT_NAME[[:space:]]*=' .env 2>/dev/null &&
   ! docker volume inspect caibao_console_data >/dev/null 2>&1 &&
   [ "$(docker volume inspect -f '{{index .Labels "com.docker.compose.project"}}' yunqiao_console_data 2>/dev/null || true)" = yunqiao ]; then
  export COMPOSE_PROJECT_NAME=yunqiao
  echo '检测到原版财宝数据卷，沿用原项目。后续手动运维请保持相同的 COMPOSE_PROJECT_NAME。'
fi
docker compose "$@" up -d --build --wait
docker compose "$@" port console 3000
docker compose "$@" exec -T console python -c "from pathlib import Path; p=Path('/app/data/setup-code'); print('一次性初始化码 '+p.read_text().strip() if p.exists() else '请使用已设置的管理员账号登录。')"
