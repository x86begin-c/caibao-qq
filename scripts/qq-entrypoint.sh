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
# Only the authenticated plugin router is used. Preserve explicit opt-outs.
install_caibao_groups() {
  local plugin="napcat-plugin-caibao-groups"
  local folder="/app/napcat/plugins/$plugin" config="/app/napcat/config/plugins.json"
  [ -f /run/caibao-groups.mjs ] || return 1
  [ ! -L "$folder" ] && [ ! -L "$config" ] || return 1
  mkdir -p "$folder" /app/napcat/config || return 1
  install -m 644 /run/caibao-groups.mjs "$folder/index.mjs" || return 1
  if [ ! -e "$config" ]; then
    printf '{"%s":true}\n' "$plugin" >"$config" || return 1
  elif command -v jq >/dev/null; then
    local temp
    temp=$(mktemp /app/napcat/config/.caibao-XXXXXX) || return 1
    if jq --arg id "$plugin" 'if has($id) then . else .[$id]=true end' "$config" >"$temp" && [ -s "$temp" ]; then
      chmod --reference="$config" "$temp" && chown --reference="$config" "$temp" && mv -f "$temp" "$config" || return 1
    else
      rm -f "$temp"
      return 1
    fi
  elif ! grep -q "$plugin" "$config"; then
    return 1
  fi
}
install_caibao_groups || echo "Check the Caibao groups extension in this instance's NapCat plugin settings." >&2
# Configure only the in-app connection after a successful personal QQ login.
unset ACCOUNT MODE ONEBOT_URL NAPCAT_QUICK_ACCOUNT NAPCAT_QUICK_PASSWORD NAPCAT_QUICK_PASSWORD_MD5
exec /bin/bash /app/entrypoint.sh
