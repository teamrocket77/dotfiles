#!/usr/bin/env bash
set -euo pipefail

STACK_DIR="${STACK_DIR:-/home/drif/code/services/media-stack}"
OUT_FILE="${OUT_FILE:-$STACK_DIR/api-keys.env}"
JF_DB="${JF_DB:-$STACK_DIR/config/jellyfin/data/data/jellyfin.db}"

{
  echo "# Auto-generated homelab API keys (untracked, chmod 600)"

  for app in sonarr radarr lidarr prowlarr; do
    f="$STACK_DIR/config/$app/config.xml"
    if [ -r "$f" ]; then
      val=$(grep -oP '(?<=<ApiKey>)[^<]+' "$f" || true)
      if [ -n "$val" ]; then
        printf '%s_API_KEY=%s\n' "${app^^}" "$val"
      fi
    fi
  done

  if [ -r "$STACK_DIR/config/seerr/settings.json" ]; then
    val=$(jq -r '.main.apiKey // empty' "$STACK_DIR/config/seerr/settings.json" || true)
    if [ -n "$val" ]; then
      printf 'SEERR_API_KEY=%s\n' "$val"
    fi
  fi

  if [ -r "$STACK_DIR/config/jackett/Jackett/ServerConfig.json" ]; then
    val=$(jq -r '.APIKey // empty' "$STACK_DIR/config/jackett/Jackett/ServerConfig.json" || true)
    if [ -n "$val" ]; then
      printf 'JACKETT_API_KEY=%s\n' "$val"
    fi
  fi

  if [ -r "$STACK_DIR/config/bazarr/config/config.yaml" ]; then
    val=$(grep -m1 -oP '(?<=apikey: ).*' "$STACK_DIR/config/bazarr/config/config.yaml" | tr -d "\"' " || true)
    if [ -n "$val" ]; then
      printf 'BAZARR_API_KEY=%s\n' "$val"
    fi
  fi

  if [ -r "$JF_DB" ] && command -v sqlite3 >/dev/null 2>&1; then
    sqlite3 -readonly "$JF_DB" "SELECT Name || '=' || AccessToken FROM ApiKeys;" 2>/dev/null \
      | while IFS='=' read -r name tok; do
          safe=$(printf '%s' "$name" | tr '[:lower:]' '[:upper:]' | tr -cs 'A-Z0-9' '_' | sed 's/^_//; s/_$//')
          if [ -n "$safe" ] && [ -n "$tok" ]; then
            printf 'JELLYFIN_%s_API_KEY=%s\n' "$safe" "$tok"
          fi
        done || true
  fi

  if [ -r "$STACK_DIR/tmdb.env" ]; then
    cat "$STACK_DIR/tmdb.env"
  fi

  if [ -r "$STACK_DIR/slskd.env" ]; then
    grep -E '^SLSKD_API_KEY=' "$STACK_DIR/slskd.env" || true
  fi
} > "$OUT_FILE"

chmod 600 "$OUT_FILE"
if [ "$(id -u)" -eq 0 ] && id drif >/dev/null 2>&1; then
  chown drif:users "$OUT_FILE"
fi

echo "Wrote $OUT_FILE (mode 0600):"
sed 's/=.*/=***REDACTED***/' "$OUT_FILE"
