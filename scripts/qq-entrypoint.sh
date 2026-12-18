#!/bin/bash
# Executed inside the operator's dedicated NapCat image. Never log the management secret.
set -eu
set +x
cd /app
if [ ! -f /app/entrypoint.sh ]; then
  echo "The QQ image needs /app/entrypoint.sh" >&2
  exit 1
fi

key=/run/caibao-slot/webui-key
for ((i=0; i<90; i++)); do
  if [ -r "$key" ]; then break; fi
  sleep 1
done
if [ ! -r "$key" ]; then
  echo "Waiting for the console pairing volume failed" >&2
  exit 1
fi
WEBUI_TOKEN="$(<"$key")"
if ! [[ "$WEBUI_TOKEN" =~ ^[0-9a-f]{64}$ ]]; then
  echo "Invalid console pairing key" >&2
  exit 1
fi
export WEBUI_TOKEN
export NAPCAT_WEBUI_SECRET_KEY="$WEBUI_TOKEN"
export NAPCAT_WEBUI_PREFERRED_PORT=6099
# Configure only the in-app connection after a successful personal QQ login.
unset ACCOUNT MODE ONEBOT_URL NAPCAT_QUICK_ACCOUNT NAPCAT_QUICK_PASSWORD NAPCAT_QUICK_PASSWORD_MD5
exec /bin/bash /app/entrypoint.sh
