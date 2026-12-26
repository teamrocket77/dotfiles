# Media Stack (Docker Compose)

Unified Docker Compose stack managing **Gluetun VPN**, **qBittorrent (`bit`)**, **Jellyfin** (with NVIDIA CDI GPU passthrough), **Sonarr**, **Radarr**, **Lidarr**, **Prowlarr**, **Jackett**, **FlareSolverr**, **Seerr**, **Bazarr**, **Recyclarr**, **ROMarr**, and **ClamAV** on a single `media` bridge network under `PUID=993` / `PGID=993` (`jellyfin:sys_user` on the NixOS host; `gluetun` runs with `NET_ADMIN`, and `clamav` uses its own container user with a named volume `clamav-db`).

Mounting `/kyogre:/kyogre` on the `*arr` containers preserves existing library paths and keeps ZFS hardlinks / atomic moves working. `gluetun`, `qbittorrent`, and `jellyfin` retain their existing bind mounts (`../wg-bitorrent/{gluetun,qb-config}` and `../jellyfin/alt_config`) for zero data movement and instant rollback.

## One-time cutover from split `wg-bitorrent` / `jellyfin` stacks

Stop the standalone `wg-bitorrent` and `jellyfin` stacks before running `nh os switch` so container names (`gluetun`, `bit`, `jellyfin`) and host ports (`8081`, `8096`) do not collide:

```sh
docker compose -f /home/drif/code/torrenting/wg-bitorrent/docker-compose.yml down
docker compose -f /home/drif/code/torrenting/jellyfin/docker-compose.yml down
nh os switch
# Once verified healthy, remove the unused legacy networks:
docker network rm wg-bitorrent_default jellyfin_default
```

## One-time migration on `nixos` (`192.168.0.194`)

1. Stop the existing native services so databases are flushed cleanly:
   ```sh
   sudo systemctl stop sonarr radarr lidarr prowlarr flaresolverr seerr
   ```

2. Copy the existing state directories into `./config` (note `/var/lib/prowlarr` is a symlink to `/var/lib/private/prowlarr`):
   ```sh
   mkdir -p ./config/{sonarr,radarr,lidarr,prowlarr,jackett,seerr}
   sudo cp -a /var/lib/sonarr/.     ./config/sonarr/
   sudo cp -a /var/lib/radarr/.     ./config/radarr/
   sudo cp -a /var/lib/lidarr/.     ./config/lidarr/
   sudo cp -a /var/lib/private/prowlarr/. ./config/prowlarr/
   sudo cp -a /var/lib/jackett/.    ./config/jackett/
   sudo cp -a /var/lib/jellySeer/.  ./config/seerr/
   sudo chown -R 993:993 ./config
   ```

3. Start the compose stack:
   ```sh
   docker compose up -d
   ```

4. Deploy the updated NixOS flake from your Mac (`vice`) to remove the old native services:
   ```sh
   nixos-rebuild switch --flake ~/dotfiles#nixos \
     --target-host drif@192.168.0.194 \
     --build-host drif@192.168.0.194 \
     --sudo
   ```

## Automated deployment (`nixos-switch`)

`systemd.services.media-stack` in [nixos-media-host.nix](../../modules/features/nixos-media-host.nix) automatically copies `docker-compose.yml` and `recyclarr.yml` to `/home/drif/code/torrenting/media-stack/`, refreshes `config/recyclarr/secrets.yml` from Radarr/Sonarr `config.xml`, and runs `docker-compose up -d --remove-orphans` on boot and on `nixos-switch`.

## TRaSH Guides sync (Recyclarr)

`recyclarr` (`ghcr.io/recyclarr/recyclarr:8`) runs in headless cron mode (`0 4 * * *`) and syncs `recyclarr.yml` (`HD Bluray + WEB` for Radarr, `WEB-1080p` for Sonarr). It has no Web UI; synced profiles appear in `http://radarr.local` and `http://sonarr.local`.

Create untracked `./config/recyclarr/secrets.yml` (`chmod 600`, `chown 993:993`) with:

```yaml
radarr_api_key: <radarr-api-key>
sonarr_api_key: <sonarr-api-key>
```

Trigger a manual sync anytime:

```sh
docker exec recyclarr recyclarr sync
```

## Deduplicating `/kyogre` & fixing permissions

Also fix `PGID=933` -> `PGID=993` in `/home/drif/code/torrenting/jellyfin/docker-compose.yml` so Jellyfin matches `sys_user` (`993`).

Use `dedup-media.sh` (dry-run by default) on the server to relink unlinked download copies, move older duplicate movies/episodes to `/kyogre/.dedup-trash`, and normalize `993:993` permissions:

```sh
# From your Mac (dry-run first, then apply):
scp ~/dotfiles/docker/media-stack/dedup-media.sh drif@192.168.0.194:~/
ssh drif@192.168.0.194 '~/dedup-media.sh --all --fix-perms'
# Review output, then apply:
ssh -t drif@192.168.0.194 'sudo ~/dedup-media.sh --all --fix-perms --apply'

# Or directly on the server:
./dedup-media.sh --all --fix-perms
sudo ./dedup-media.sh --all --fix-perms --apply
```

## Sonarr & Radarr API Imports (`arr-import`)

`arr-import.py` (exposed on NixOS as `arr-import` via [nixos-media-host.nix](../../modules/features/nixos-media-host.nix)) audits download clients/remote path mappings, runs safe `ManualImport` on completed/import-blocked queue items, repairs stale paths for tracked items with missing files, and imports unmapped library folders in `/kyogre/shows` and `/kyogre/movies`.

It is **dry-run by default** (pass `--apply` to execute changes) and skips ambiguous matches, duplicates, multi-movie collection packs, and 3D/H-SBS releases unless opted in:

```sh
# Dry-run everything (queue + unmapped folders + download clients/mappings)
arr-import

# Apply safe imports and stale-path fixes
arr-import --apply

# Targeted runs
arr-import --queue --apply
arr-import --unmapped --radarr-only --apply
arr-import --clients --clean-mappings --apply

# Stop & tag dead 0-seed metaDL/stalledDL torrents (>= 60m active & idle) in qBittorrent
# and blocklist + trigger a new search in Sonarr/Radarr without deleting torrent data
# (tag any torrent with `keep` in qBittorrent to exempt it):
arr-import --prune-stalled
arr-import --prune-stalled --stalled-minutes 60 --apply
# Sync `kids` tags from qBittorrent -> Sonarr/Radarr -> Jellyfin, plus automatic studio/rating
# rules from jellyfin-tag-rules.json (reads Jellyfin API key from seerr/settings.json;
# tag any Jellyfin item `no-kids` to exclude it from the automatic `kids` rule):
arr-import --sync-jellyfin-tags
arr-import --sync-jellyfin-tags --apply
```

`arr-stalled-prune.timer` (every 30m) and `jellyfin-tag-sync.timer` (every 15m) in [nixos-media-host.nix](../../modules/features/nixos-media-host.nix) run the stalled-torrent pruner and Jellyfin `kids` tag sync automatically (`journalctl -u arr-stalled-prune -u jellyfin-tag-sync -n 30`).

## Reproducible qBittorrent Configuration (`qb-configure`)

Declarative qBittorrent preferences (ZFS/SSD tuning, VPN `tun0` binding, `.!qB` + `/downloads/incomplete`, trap-extension blocking, unlimited active downloads, and safe pause-only seeding limits) and standard `*arr` categories live in [qbittorrent-prefs.json](qbittorrent-prefs.json) with zero secrets.

Use `qb-configure` (or `qb-configure.py`) to diff or converge any existing or fresh qBittorrent client:

```sh
# Dry-run diff against live qBittorrent
qb-configure

# Apply declarative preferences and categories
qb-configure --apply

# Bootstrap a brand-new client (override URL/credentials)
qb-configure --qb-url http://127.0.0.1:8081 --qb-user admin --qb-pass '<pass>' --apply

# Snapshot current client settings back to JSON
qb-configure --export
```

## ROMarr, Safety Scanning & NFS

ROMarr is exposed at `http://romarr.local` (port `6868`), stores state in `./config/romarr`, and manages your game library at `/kyogre/roms` (sharing `/kyogre:/kyogre` for ZFS hardlinks).

- **Indexers, Download Client & Metadata:** Connects to Prowlarr (`http://prowlarr:9696`), qBittorrent (`http://gluetun:8081` on `wg-bitorrent_default`, mapping `/downloads` -> `/kyogre/downloads`), FlareSolverr (`http://flaresolverr:8191`), and IGDB metadata.
- **ClamAV (`clamav:3310`):** `clamav` is configured with `MaxFileSize=2000M`, `StreamMaxLength=2000M`, `MaxScanSize=4000M`, and mounts `/kyogre/roms:/kyogre/roms:ro`. Because ClamAV has a hard ~4 GB limit per streamed file (which blocks large Switch/disc images), ROMarr's blocking pre-import hook (`clamav_enabled`) is disabled; run on-demand scans on unpacked folders anytime via:
  ```sh
  docker exec clamav clamdscan --multiscan /kyogre/roms/<path>
  ```
- **Automated background scanner (`rom-scanner.timer`):** Runs `docker/media-stack/rom-scanner.py` 5 minutes after boot and every 30 minutes (`Persistent = true`):
  - **ClamAV:** Scans files `<= 1950 MiB` (larger files are recorded as `skipped_size`).
  - **VirusTotal:** Queries SHA-256 hashes (using `ROMARR_VIRUSTOTAL_API_KEY` from untracked `romarr.env`) for files `<= 650 MiB` across executables/scripts, archives, and common ROM extensions (`16`s spacing, `100` lookups/run cap; `404` = `not_found`, `429` defers cleanly).
  - **State & Alerts:** Caches `(size, mtime_ns)` in `/var/lib/rom-scanner/state.json`, writes summaries to `/var/lib/rom-scanner/last-run.json`, and logs any hits as `[ALERT]` in `journalctl` and `/var/lib/rom-scanner/alerts.log` without deleting files.
  ```sh
  sudo systemctl start rom-scanner
  sudo journalctl -u rom-scanner -n 30
  sudo cat /var/lib/rom-scanner/alerts.log
  sudo cat /var/lib/rom-scanner/last-run.json
  ```
- **VirusTotal (optional):** Create untracked `/home/drif/code/torrenting/media-stack/romarr.env` (`chmod 600`) with `ROMARR_VIRUSTOTAL_API_KEY=<key>`, then run `sudo systemctl restart media-stack`.
- **NFS & macOS Mount:** `/kyogre/roms` is exported over NFSv4.1 (`all_squash` -> `993:993`) to `192.168.0.0/16` and `100.64.0.0/10` (Tailscale). On macOS, use `~/dotfiles/scripts/mount-roms.sh [mount|unmount|status]` (`ROM_SERVER=100.122.66.79` over Tailscale).
- **`.nup` Validation (`seedds/nxnative`):** Verify `.nup` containers against their SHA-256 manifests without keys:
  ```sh
  nix develop dotfiles#nup -c nupverify /kyogre/roms/switch-2/<game>.nup
  # or one-shot:
  nix run dotfiles#nupverify -- /kyogre/roms/switch-2/<game>.nup
  ```
