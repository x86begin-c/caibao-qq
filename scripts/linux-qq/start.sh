#!/bin/bash
# Only for the pinned server image. Run as the unprivileged QQ user.
set -euo pipefail
set +x
umask 077
cd /app/napcat
key=/run/caibao-slot/webui-key
settings=config/webui.json
[[ $EUID == 10001 && -r "$key" && ! -L "$key" && ! -L "$settings" ]]
[[ $(<"$key") =~ ^[0-9a-f]{64}$ ]]
if [[ ${CAIBAO_QQ_ON_DEMAND:-0} == 1 ]]; then
  # The console owns the only persistent signal. A one-off update probe
  # wakes this process through tmpfs without granting it a writable key volume.
  request=/run/caibao-slot/start-requested
  [[ ! -L "$request" ]]
  touch /dev/shm/caibao-standby
  while [[ ! -f "$request" && ! -f /dev/shm/caibao-probe ]]; do
    sleep 1
  done
  rm -f /dev/shm/caibao-standby
fi
if [[ ! -e "$settings" ]]; then
  jq -n --rawfile token "$key" \
    '{host:"0.0.0.0",port:6099,prefix:"",token:$token,loginRate:3,disableWebUI:false}' > "$settings.new"
  mv "$settings.new" "$settings"
fi
# Never silently replace a mismatched management key or reset 2FA.
jq -e --rawfile token "$key" \
  '.token == $token and .port == 6099 and (.disableWebUI != true)' "$settings" >/dev/null
if [[ ! -e config/onebot11.json ]]; then
  printf '%s\n' '{"network":{"httpServers":[],"httpSseServers":[],"httpClients":[],"websocketServers":[],"websocketClients":[],"plugins":[]}}' > config/onebot11.new
  mv config/onebot11.new config/onebot11.json
fi
export NAPCAT_WEBUI_PREFERRED_PORT=6099
ulimit -c 0
exec xvfb-run -a -s '-screen 0 1080x760x16 -nolisten tcp' /opt/QQ/qq --no-sandbox
