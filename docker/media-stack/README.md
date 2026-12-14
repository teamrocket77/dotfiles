# Media Stack (Docker Compose)

Replaces the native NixOS systemd services (`sonarr`, `radarr`, `lidarr`, `prowlarr`, `jackett`, `flaresolverr`, `seerr`) with Docker containers (plus `bazarr` and `recyclarr`) running under `PUID=993` / `PGID=993` (`jellyfin:sys_user` on the NixOS host).

Mounting `/kyogre:/kyogre` preserves existing library paths in the `*arr` databases and keeps hardlinks / atomic moves working on the ZFS pool.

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
