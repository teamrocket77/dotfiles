# Docker Homelab Stacks Context (Layer 1 — Linux / NixOS)

## Purpose

Contains declarative Docker Compose definitions, automation scripts, Grafana dashboards, and config templates deployed on the `nixos` server (`x86_64-linux`).

## Scope

- **In bounds:** `docker/media-stack/`, `docker/observability/`, `docker/immich/`, `docker/homarr/`, `scripts/collect-api-keys.sh`.
- **Cross-references:** Systemd units, Caddy reverse proxies, Avahi mDNS aliases, firewall/Tailscale rules, and ZFS/NVIDIA host config -> [`../modules/linux/CONTEXT.md`](../modules/linux/CONTEXT.md).
- **Out of bounds:** `modules/macos/`, `shell/`, macOS dotfiles.

## Stack Map

| Repo Directory | NixOS Unit Module | Runtime Dir on `nixos` | Primary Endpoints |
| --- | --- | --- | --- |
| `docker/media-stack/` | `modules/linux/media-host.nix` | `/home/drif/code/services/media-stack` | `jellyfin.local`, `tunarr.local`, `tdarr.local`, `sonarr.local`, `radarr.local`, `lidarr.local`, `prowlarr.local`, `seerr.local`, `qbittorrent.local`, `bazarr.local`, `romarr.local`, `suggestarr.local`, `slskd.local` |
| `docker/observability/` | `modules/linux/observability.nix` | `/home/drif/code/services/observability` | `grafana.local` (Prometheus + Loki + OTel Collector) |
| `docker/immich/` | `modules/linux/immich.nix` | `/home/drif/code/services/immich` (data: `/kyogre/immich`) | `http://immich.local`, `https://nixos.tail4177bc.ts.net:2283` |
| `docker/homarr/` | `modules/linux/homarr.nix` | `/home/drif/code/services/homarr` | `nixos.local`, `home.local`, `homarr.local`, `logs.local` (Dozzle) |

Each subdirectory has its own `README.md` with stack-specific operational runbooks.

## Key Invariants & Constraints

- **UID/GID alignment:** Host user `jellyfin` (`993`) and group `sys_user` (`993`) must stay aligned with `PUID`/`PGID` in `docker/media-stack/docker-compose.yml` and `/kyogre` permissions.
- **Loopback-only port binding:** Bind container ports to `127.0.0.1` (never `0.0.0.0`) so Docker's iptables rules cannot bypass the NixOS firewall; route external access exclusively through Caddy (`modules/linux/networking.nix`) or `tailscale serve`.
- **Secrets boundary (PUBLIC REPO):** NEVER commit plaintext credentials or generated runtime configs, including:
  - `gluetun/custom.conf`, VPN WireGuard keys
  - `romarr.env`, `discord-bot.env`, `doplarr.env`, `slskd.env`, `tmdb.env`, `api-keys.env`
  - `config/soularr/config.ini`, `config/*/config.xml`, `config/recyclarr/secrets.yml`
  - `homarr/.env` (`SECRET_ENCRYPTION_KEY`), `immich/.env` (`DB_PASSWORD`)
- **Storage safety:** ZFS pool `kyogre` is a 2-disk stripe with no drive redundancy; treat destructive media/photo operations with dry-run defaults (`dedup-media.sh`, `arr-import` are dry-run unless `--apply` is passed).
- **OTel instrumentation:** `docker/media-stack/otel_emit.py` emits fail-open OTLP/HTTP metrics & logs (stdlib-only) for `rom-scanner.py` and `arr-import.py`.

## Verification

Pre-commit checks validate YAML (`check-yaml` on `docker/**/*.yml`), shell scripts (`shellcheck` on `docker/**/*.sh`), and secret leaks (`ripsecrets`, `detect-private-keys`):

```sh
nix build -L .#checks.x86_64-linux.pre-commit --no-link
nix eval .#nixosConfigurations.nixos.config.system.build.toplevel.drvPath
```
