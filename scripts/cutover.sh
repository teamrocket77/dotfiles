#!/usr/bin/env bash
set -euo pipefail

FLAKE_DIR="${NH_FLAKE:-/home/drif/.config/dotfiles}"
PUSH=false

usage() {
  cat <<'EOF'
Usage: ./scripts/cutover.sh [--push]

Performs the one-time NixOS infrastructure cutover:
  1. Stops legacy standalone stacks (wg-bitorrent, jellyfin, homepage)
  2. Runs `nh os switch` using the dotfiles flake
  3. Removes legacy Docker networks (wg-bitorrent_default, jellyfin_default)
  4. Verifies running containers, HTTP endpoints, and Prometheus exporters
  5. Optionally runs `git push origin main` if --push is passed
EOF
}

for arg in "$@"; do
  case "$arg" in
    --push) PUSH=true ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      usage >&2
      exit 1
      ;;
  esac
done

echo "==> [1/4] Stopping legacy standalone stacks..."
for compose_file in \
  /home/drif/code/torrenting/wg-bitorrent/docker-compose.yml \
  /home/drif/code/torrenting/jellyfin/docker-compose.yml \
  /home/drif/code/services/homepage/docker-compose.yml; do
  if [ -f "$compose_file" ]; then
    echo "    Stopping $compose_file"
    docker compose -f "$compose_file" down --remove-orphans || true
  fi
done

echo "==> [2/4] Applying NixOS configuration via nh os switch..."
nh os switch "$FLAKE_DIR"

echo "==> [3/4] Cleaning up legacy Docker networks..."
for net in wg-bitorrent_default jellyfin_default; do
  if docker network inspect "$net" >/dev/null 2>&1; then
    docker network rm "$net" || true
  fi
done

echo "==> [4/4] Verifying containers and endpoints..."
sleep 3
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"

echo ""
echo "==> HTTP checks:"
check_url() {
  local name="$1"
  local url="$2"
  local code
  code=$(curl -sS -o /dev/null -w '%{http_code}' --max-time 5 "$url" || echo "ERR")
  printf "    %-14s %s (%s)\n" "$name" "$code" "$url"
}

check_url "Homarr"      "http://127.0.0.1:7575/"
check_url "Grafana"     "http://127.0.0.1:3000/api/health"
check_url "Dozzle"      "http://127.0.0.1:8082/healthcheck"
check_url "Jellyfin"    "http://127.0.0.1:8096/health"
check_url "qBittorrent" "http://127.0.0.1:8081/"
check_url "Sonarr"      "http://127.0.0.1:8989/ping"
check_url "Radarr"      "http://127.0.0.1:7878/ping"
check_url "node-exp"    "http://127.0.0.1:9100/metrics"
check_url "zfs-exp"     "http://127.0.0.1:9134/metrics"
check_url "smart-exp"   "http://127.0.0.1:9633/metrics"

if [ "$PUSH" = true ]; then
  echo ""
  echo "==> Pushing commits to origin/main..."
  git -C "$FLAKE_DIR" push origin main
fi

echo ""
echo "Done! URLs: http://nixos.local | http://homarr.local | http://grafana.local | http://logs.local"
