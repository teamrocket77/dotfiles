# Dotfiles & Infrastructure TODO

## Secrets Management (NixOS)
- [ ] Adopt `sops-nix` or `agenix` (using NixOS host SSH key + personal age key) so secrets can live encrypted in Git.
- [ ] Migrate `romarr.env`, `*arr` API keys (currently scraped from XML in `media-stack.service`), VPN/WireGuard keys, and future OTel/bouncer credentials to declarative secrets.

## Unified Docker Compose Stack (Torrenting & Media)
- [x] Consolidate all `/home/drif/code/torrenting` stacks into `docker/media-stack/docker-compose.yml` (`gluetun`, `qbittorrent`, `jellyfin`, `*arr`, `seerr`, `bazarr`, `recyclarr`, `romarr`, `clamav`) on one shared `media` bridge network (eliminating external `wg-bitorrent_default` and `jellyfin_default` networks, normalizing `TZ=America/Los_Angeles`, and removing unused Gluetun `8888`/`8388` proxy ports).
- [ ] Keep all secret files **out of plaintext Git** (this repo is public — encrypt with `sops-nix`/`agenix` or keep untracked on `nixos`):
  - `/home/drif/code/torrenting/wg-bitorrent/gluetun/custom.conf` (and legacy `mullvad_config_linux_se_mma/mullvad_userpass.txt`, `wg_confs/wg0.conf`) — VPN credentials and private keys.
  - `/home/drif/code/torrenting/media-stack/romarr.env` — `ROMARR_VIRUSTOTAL_API_KEY` (and any IGDB credentials).
  - `/home/drif/code/torrenting/media-stack/discord-bot.env` — Discord bot token and channel/user IDs.
  - `*arr` API keys in `media-stack/config/*/config.xml`.

## OpenTelemetry (OTel) Observability Stack
- [x] Deploy `opentelemetry-collector` on NixOS (`docker/observability/` + `modules/features/nixos-observability.nix`) collecting:
  - Native NixOS Prometheus exporters (`node` with `systemd`, `zfs`, `smartctl`)
  - Docker container metrics (`docker_stats`) and JSON logs (`filelog/docker`)
  - Caddy access logs (`/var/log/caddy/*.log`) and OTLP (`4317`/`4318`)
- [x] Deploy Prometheus (OTLP receiver, 15d retention), Loki (OTLP endpoint, 14d retention), and Grafana (`http://grafana.local`, port `3000`) with provisioned datasources.
- [x] Instrument custom NixOS automation scripts (`docker/media-stack/rom-scanner.py`, `docker/media-stack/arr-import.py` via `otel_emit.py`), add OTel `httpcheck` uptime/latency probes, promote OTel resource attributes in Prometheus, and provision Grafana dashboards declaratively.

## Tailscale Shared-Node Lockdown & Loopback Hardening (after Docker merge + OTel)
- [x] Bind internal Docker container ports (`homarr` `:7575`, `dozzle` `:8082`, `*arr`, Jellyfin, qBittorrent, Grafana, OTel collector) to `127.0.0.1` instead of `0.0.0.0` so Docker iptables cannot bypass the NixOS firewall, routing all access through Caddy / `tailscale serve`.
- [x] Restrict `tailscale0` inbound access at the NixOS firewall (`nixos-ts-in` allowlist for owned Tailscale devices `darth-cradler` and `vice`) so shared external Tailscale nodes (`sand-01` `100.112.40.44`) are dropped by default on all ports.
- [x] Narrow `/kyogre/roms` NFS export in `modules/features/nixos-media-host.nix` from `100.64.0.0/10` to owned Tailscale device IPs (`100.126.192.67/32`).
- [x] Remove unused Gluetun proxy port publishes (`8888`, `8388`) from `0.0.0.0` during the Docker Compose merge.
- [ ] Optional: Mirror the `nixos` node lockdown in the Tailscale Admin Console UI (ACLs / Share settings).

## Photos, Backups & Homelab Nice-to-Haves
- [ ] Set up automated encrypted off-box backups (`services.restic` to Backblaze B2 / Cloudflare R2) for `*arr`, Jellyfin, Seerr, qBittorrent configs/DBs (and future Immich photos, since `kyogre` is a 2-disk stripe with no redundancy).
- [x] Deploy **Immich** (`docker/immich/` + `modules/features/nixos-immich.nix`, NVIDIA CDI NVENC + CUDA ML, `/kyogre/immich`, loopback `:2283` behind Caddy `http://immich.local` + Tailscale Serve `https://nixos.tail4177bc.ts.net:2283`).
- [x] Deploy interactive **Discord homelab bot** (`homelab-discord-bot.service` + `smartd-discord-notify`) for Tdarr read-only health-check alerts, Samsung 870 EVO / NVMe SMART + ZFS `kyogre` alerts, and host/container/VPN/service health alerts.
- [ ] Evaluate remaining QoL additions: external **Uptime Kuma** & **AdGuard Home** + Tailscale Split DNS (e.g., on Raspberry Pi), and **Jellystat**.

## Remote IRC Bouncer + Local Halloy Client
- [ ] Run an IRC bouncer on NixOS (e.g., `services.soju` or `znc`) over Tailscale so IRC connections stay online 24/7 with scrollback/history (and evaluate retiring or replacing `/home/drif/repos/services/irc` `lounge` on port `9000`).
- [ ] Symlink `halloy/config.toml` via Home Manager on macOS and point Halloy at the NixOS bouncer over Tailscale (storing bouncer credentials in secrets management).

## NixOS Server Polish & Hardening
- [ ] Enable automatic Nix GC and store optimisation on NixOS (`nix.gc` / `nix.optimise` or `programs.nh.clean` in `modules/nix.nix` / `modules/features/nh.nix`).
- [ ] Share Neovim / zsh / tmux dotfiles on NixOS (e.g., Home Manager on NixOS or shared modules) instead of separate inline `modules/features/tmux.nix` and legacy `vim-full` + `YouCompleteMe` in `modules/features/vim.nix`.
- [ ] Tighten NixOS firewall in `modules/features/nixos-networking.nix` (scope `*arr`/NFS ports to LAN/Tailscale or loopback behind Caddy) and explicitly set `services.openssh.settings.PasswordAuthentication = false`.

## macOS Config Polish
- [x] Reconcile unmanaged Homebrew casks (`kitty`, `firefox`, `dotnet-sdk` added to `modules/features/homebrew.nix`; `arc`, `zen`, `ungoogled-chromium` dropped) and retire legacy root `Brewfile`.
- [x] Keep `scripts/macos-defaults.sh` standalone for non-Nix Macs.
