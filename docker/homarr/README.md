# Homarr Dashboard & Dozzle Log Viewer

Deployed to `/home/drif/code/services/homarr` on `nixos` by `modules/features/nixos-homarr.nix`.

## URLs

- **Homarr Dashboard:** `http://nixos.local`, `http://home.local`, `http://homarr.local` (and `http://nixos.tail4177bc.ts.net` from owned Tailscale devices)
- **Dozzle Live Logs:** `http://logs.local`
- **Jellyfin Path (preserved):** `http://nixos.local/jellyfin`, `http://jellyfin.local`, and `http://nixos.tail4177bc.ts.net/jellyfin`

All container ports (`7575`, `8082`) are bound to `127.0.0.1` and routed through Caddy so Docker iptables rules cannot bypass the NixOS firewall.

## Encryption Key & Persistence

- `homarr.service` automatically generates a 64-character hex `SECRET_ENCRYPTION_KEY` into untracked `/home/drif/code/services/homarr/.env` (`chmod 600`) on first boot and never overwrites an existing key.
- Dashboard boards, SQLite state, and encrypted credentials are persisted in `/home/drif/code/services/homarr/appdata`. Back up both `.env` and `appdata` together if migrating hosts.

## Adding Integrations in Homarr

`homarr` joins both `media-stack_media` and `observability_observability` Docker networks, so integrations talk directly over private container DNS (zero host port exposure and no `Host: host.docker.internal` HTTP 400 issues):

- Jellyfin: `http://jellyfin:8096`
- Seerr: `http://seerr:5055`
- qBittorrent: `http://gluetun:8081`
- Sonarr: `http://sonarr:8989`
- Radarr: `http://radarr:7878`
- Lidarr: `http://lidarr:8686`
- Prowlarr: `http://prowlarr:9696`
- Bazarr: `http://bazarr:6767`
- Grafana: `http://grafana:3000`
- Docker: works out of the box via `/var/run/docker.sock:ro`

## REST API Automation

Homarr exposes an OpenAPI REST API at `/api/openapi` (`/api/apps`, `/api/boards`, `/api/boards/items`, `/api/boards/{id}/content`, `/api/integrations/*`). After completing the initial `/init` onboarding screen, generate an API key under **Manage -> Tools -> API** and pass it in the `ApiKey: <token>` header.
