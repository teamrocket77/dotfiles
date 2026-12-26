# Homarr Dashboard & Dozzle Log Viewer

Deployed to `/home/drif/code/services/homarr` on `nixos` by `modules/features/nixos-homarr.nix`.

## URLs

- **Homarr Dashboard:** `http://nixos.local`, `http://home.local`, `http://homarr.local` (port `7575`)
- **Dozzle Live Logs:** `http://logs.local` (port `8082`)
- **Jellyfin Path (preserved):** `http://nixos.local/jellyfin` (and `http://jellyfin.local`)

## Encryption Key & Persistence

- `homarr.service` automatically generates a 64-character hex `SECRET_ENCRYPTION_KEY` into untracked `/home/drif/code/services/homarr/.env` (`chmod 600`) on first boot and never overwrites an existing key.
- Dashboard boards, SQLite state, and encrypted credentials are persisted in `/home/drif/code/services/homarr/appdata`. Back up both `.env` and `appdata` together if migrating hosts.

## Adding Integrations in Homarr

1. Open `http://homarr.local` (or `http://nixos.local`) to complete the initial admin account setup.
2. When adding `*arr`, Jellyfin, qBittorrent, Seerr, or Bazarr integrations, use `http://192.168.0.194:<port>` rather than `http://host.docker.internal:<port>` (ASP.NET Core `*arr` services and Bazarr reject `Host: host.docker.internal` with HTTP 400):
   - Jellyfin: `http://192.168.0.194:8096`
   - Seerr: `http://192.168.0.194:5055`
   - qBittorrent: `http://192.168.0.194:8081`
   - Sonarr: `http://192.168.0.194:8989`
   - Radarr: `http://192.168.0.194:7878`
   - Lidarr: `http://192.168.0.194:8686`
   - Prowlarr: `http://192.168.0.194:9696`
   - Bazarr: `http://192.168.0.194:6767`
   - Grafana: `http://192.168.0.194:3000`
3. Docker integration works out of the box via the read-only `/var/run/docker.sock` mount.
