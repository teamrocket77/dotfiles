# Dotfiles & Infrastructure TODO

## Secrets Management (NixOS)
- [ ] Adopt `sops-nix` or `agenix` (using NixOS host SSH key + personal age key) so secrets can live encrypted in Git.
- [ ] Migrate `romarr.env`, `*arr` API keys (currently scraped from XML in `media-stack.service`), VPN/WireGuard keys, and future OTel/bouncer credentials to declarative secrets.

## OpenTelemetry (OTel) Observability Stack
- [ ] Deploy `opentelemetry-collector` on NixOS (native NixOS service or container) collecting:
  - Host metrics (`hostmetrics`)
  - Systemd journal logs (`journald`)
  - Docker container metrics and logs (`docker_stats` / `filelog`)
  - Caddy access logs/metrics and service health checks
- [ ] Choose and deploy a telemetry backend UI/application to receive OTLP data (e.g., Grafana + Prometheus/VictoriaMetrics + Loki + Tempo, or an all-in-one OTel-native app like SigNoz or HyperDX), exposed over Tailscale / `.local` via Caddy.
- [ ] Enable OTel export from Antigravity CLI/SDK if desired, and instrument custom scripts (`docker/media-stack/rom-scanner.py`, `media-stack`).

## Remote IRC Bouncer + Local Halloy Client
- [ ] Run an IRC bouncer on NixOS (e.g., `services.soju` or `znc`) over Tailscale so IRC connections stay online 24/7 with scrollback/history.
- [ ] Symlink `halloy/config.toml` via Home Manager on macOS and point Halloy at the NixOS bouncer over Tailscale (storing bouncer credentials in secrets management).

## NixOS Server Polish & Hardening
- [ ] Enable automatic Nix GC and store optimisation on NixOS (`nix.gc` / `nix.optimise` or `programs.nh.clean` in `modules/nix.nix` / `modules/features/nh.nix`).
- [ ] Share Neovim / zsh / tmux dotfiles on NixOS (e.g., Home Manager on NixOS or shared modules) instead of separate inline `modules/features/tmux.nix` and legacy `vim-full` + `YouCompleteMe` in `modules/features/vim.nix`.
- [ ] Consolidate untracked `jellyfin` and `wg-bitorrent` Compose stacks into `docker/` (unified `docker-compose.yml` or Compose `include:`) to remove `external: true` network dependencies.
- [ ] Tighten NixOS firewall in `modules/features/nixos-networking.nix` (scope `*arr`/NFS ports to LAN/Tailscale or loopback behind Caddy) and explicitly set `services.openssh.settings.PasswordAuthentication = false`.

## macOS Config Polish
- [ ] Reconcile unmanaged Homebrew casks (`arc`, `zen`, `kitty`, `firefox`, `ungoogled-chromium`, `dotnet-sdk`) with `modules/features/homebrew.nix` and retire legacy root `Brewfile`.
- [x] Keep `scripts/macos-defaults.sh` standalone for non-Nix Macs.
