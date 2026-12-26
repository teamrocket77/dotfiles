# Dotfiles & Infrastructure TODO

## Secrets Management (NixOS)
- [ ] Adopt `sops-nix` or `agenix` (using NixOS host SSH key + personal age key) so secrets can live encrypted in Git.
- [ ] Migrate `romarr.env`, `*arr` API keys (currently scraped from XML in `media-stack.service`), VPN/WireGuard keys, and future OTel/bouncer credentials to declarative secrets.

## Unified Docker Compose Stack (Torrenting & Media)
- [ ] Consolidate all `/home/drif/code/torrenting` stacks into `docker/` (single unified `docker-compose.yml` or Compose `include:` files) on one shared `media` bridge network so `external: true` networks (`wg-bitorrent_default`, `jellyfin_default`) are no longer needed and `systemd.services.media-stack` manages everything reproducibly:
  - **`media-stack` (already in `docker/media-stack/docker-compose.yml`):** `sonarr`, `radarr`, `lidarr`, `prowlarr`, `jackett`, `flaresolverr`, `seerr`, `bazarr`, `recyclarr`, `romarr`, `clamav` (`PUID/PGID=993`).
  - **`jellyfin` (`/home/drif/code/torrenting/jellyfin/docker-compose.yml`):**
    - `lscr.io/linuxserver/jellyfin:10.11.11`, port `8096`, `PUID/PGID=993`, `JELLYFIN_PublishedServerUrl=192.168.0.194`.
    - NVIDIA CDI GPU reservation (`driver: cdi`, `capabilities: [gpu]`, `device_ids: [nvidia.com/gpu=all]`).
    - State currently lives in `./alt_config:/config:rw` (note `alt_config`, not `config`); media mounts `/kyogre/{movies,shows,music}`.
    - Normalize `TZ=Europe/Madrid` → `America/Los_Angeles` when migrating.
  - **`wg-bitorrent` (`/home/drif/code/torrenting/wg-bitorrent/docker-compose.yml`):**
    - `gluetun` (`qmcgaw/gluetun:latest`, `cap_add: [NET_ADMIN]`, `/dev/net/tun`, `VPN_SERVICE_PROVIDER=custom`, `OPENVPN_CUSTOM_CONFIG=/gluetun/custom.conf`, mounts `./gluetun:/gluetun`, ports `8081`, `8888`, `8388/{tcp,udp}`, healthcheck `wget -qO- https://ifconfig.me`).
    - `qbittorrent` (`lscr.io/linuxserver/qbittorrent:libtorrentv1`, `container_name: bit`, `network_mode: service:gluetun`, `depends_on: gluetun (service_healthy)`, `PUID/PGID=993`, `WEBUI_PORT=8081`, `TORRENTING_PORT=6881`, mounts `./qb-config:/config` and `/kyogre/downloads:/downloads:rw`).
    - Normalize `TZ=Europe/London` → `America/Los_Angeles` when migrating.
- [ ] Keep all secret files **out of plaintext Git** (this repo is public — encrypt with `sops-nix`/`agenix` or keep untracked on `nixos`):
  - `/home/drif/code/torrenting/wg-bitorrent/gluetun/custom.conf` (and legacy `mullvad_config_linux_se_mma/mullvad_userpass.txt`, `wg_confs/wg0.conf`) — VPN credentials and private keys.
  - `/home/drif/code/torrenting/media-stack/romarr.env` — `ROMARR_VIRUSTOTAL_API_KEY` (and any IGDB credentials).
  - `*arr` API keys in `media-stack/config/*/config.xml`.

## OpenTelemetry (OTel) Observability Stack
- [ ] Deploy `opentelemetry-collector` on NixOS (native NixOS service or container) collecting:
  - Host metrics (`hostmetrics`)
  - Systemd journal logs (`journald`)
  - Docker container metrics and logs (`docker_stats` / `filelog`)
  - Caddy access logs/metrics and service health checks
- [ ] Choose and deploy a telemetry backend UI/application to receive OTLP data (e.g., Grafana + Prometheus/VictoriaMetrics + Loki + Tempo, or an all-in-one OTel-native app like SigNoz or HyperDX), exposed over Tailscale / `.local` via Caddy.
- [ ] Enable OTel export from Antigravity CLI/SDK if desired, and instrument custom scripts (`docker/media-stack/rom-scanner.py`, `media-stack`).

## Tailscale Shared-Node Lockdown & Loopback Hardening (after Docker merge + OTel)
- [ ] Bind internal Docker container ports (`homepage` `:3001`, `dozzle` `:8082`, `*arr`, Grafana, future `immich` `:2283`) to `127.0.0.1` instead of `0.0.0.0` so Docker iptables cannot bypass the NixOS firewall, routing all access through Caddy / `tailscale serve`.
- [ ] Restrict `tailscale0` access (via Tailscale ACLs + NixOS firewall / Caddy IP allowlist) so shared external Tailscale nodes (e.g. `sand-01` `100.112.40.44`) can only reach explicitly approved port(s) and cannot access Homepage, Dozzle, `*arr`, NFS, or future Immich photos.
- [ ] Narrow `/kyogre/roms` NFS export in `modules/features/nixos-media-host.nix` from `100.64.0.0/10` to owned Tailscale device IPs (unless shared intentionally).
- [ ] Remove unused Gluetun proxy port publishes (`8888`, `8388`) from `0.0.0.0` during the Docker Compose merge.

## Photos, Backups & Homelab Nice-to-Haves
- [ ] Set up automated encrypted off-box backups (`services.restic` to Backblaze B2 / Cloudflare R2) for `*arr`, Jellyfin, Seerr, qBittorrent configs/DBs (and future Immich photos, since `kyogre` is a 2-disk stripe with no redundancy).
- [ ] Evaluate deploying **Immich** (NVIDIA GPU accelerated, native iOS auto-backup with LAN ↔ Tailscale URL switching, isolated behind Tailscale ACLs + loopback/Caddy).
- [ ] Evaluate lightweight alerts & QoL additions: `ntfy` / Discord push alerts (for `smartd`, ZFS scrub, `rom-scanner`, Sonarr/Radarr/Seerr), **Uptime Kuma**, **Jellystat**, and **AdGuard Home** + Tailscale Split DNS.

## Remote IRC Bouncer + Local Halloy Client
- [ ] Run an IRC bouncer on NixOS (e.g., `services.soju` or `znc`) over Tailscale so IRC connections stay online 24/7 with scrollback/history (and evaluate retiring or replacing `/home/drif/repos/services/irc` `lounge` on port `9000`).
- [ ] Symlink `halloy/config.toml` via Home Manager on macOS and point Halloy at the NixOS bouncer over Tailscale (storing bouncer credentials in secrets management).

## NixOS Server Polish & Hardening
- [ ] Enable automatic Nix GC and store optimisation on NixOS (`nix.gc` / `nix.optimise` or `programs.nh.clean` in `modules/nix.nix` / `modules/features/nh.nix`).
- [ ] Share Neovim / zsh / tmux dotfiles on NixOS (e.g., Home Manager on NixOS or shared modules) instead of separate inline `modules/features/tmux.nix` and legacy `vim-full` + `YouCompleteMe` in `modules/features/vim.nix`.
- [ ] Tighten NixOS firewall in `modules/features/nixos-networking.nix` (scope `*arr`/NFS ports to LAN/Tailscale or loopback behind Caddy) and explicitly set `services.openssh.settings.PasswordAuthentication = false`.

## macOS Config Polish
- [ ] Reconcile unmanaged Homebrew casks (`arc`, `zen`, `kitty`, `firefox`, `ungoogled-chromium`, `dotnet-sdk`) with `modules/features/homebrew.nix` and retire legacy root `Brewfile`.
- [x] Keep `scripts/macos-defaults.sh` standalone for non-Nix Macs.
