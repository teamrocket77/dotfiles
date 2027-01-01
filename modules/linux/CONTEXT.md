# Linux / NixOS Context (Layer 1 — `nixos` Server)

## Purpose

Manages the `x86_64-linux` NixOS homelab server (`nixosConfigurations.nixos`): SSH `drif@192.168.0.194`, Tailscale `nixos.tail4177bc.ts.net`, default user `drif` (plus `corvi`).

## Scope

- **In bounds:** `modules/linux/*.nix`.
- **Cross-references:**
  - Docker Compose files, automation scripts, Grafana dashboards, and secrets rules -> [`../../docker/CONTEXT.md`](../../docker/CONTEXT.md).
  - Shared Nix settings, `corvi` user definition, and flake checks -> [`../shared/CONTEXT.md`](../shared/CONTEXT.md).
- **Out of bounds:** `modules/macos/`, Homebrew, AeroSpace, Home Manager (`corvi`), non-Nix work-Mac scripts. Do not load or edit macOS modules when working on NixOS tasks.

## File Map (`modules/linux/`)

| File | Flake Module | Responsibility |
| --- | --- | --- |
| `host-nixos.nix` | `nixos.nixos` | Hardware (`systemd-boot`, ZFS pool `kyogre` + 12 GiB ARC cap, NVIDIA open driver + CDI, `smartd` Discord alerts, weekly ZFS scrub/trim, 500M journald cap) + `nixosConfigurations.nixos` |
| `user-drif.nix` | `nixos.user-drif` | `drif` user, LightDM autoLogin, passwordless sudo for `drif` & `corvi` |
| `antigravity.nix` | `nixos.antigravity` | `antigravity-cli` from `nixpkgs-unstable` (`allowUnfree = true`), `bubblewrap`, `socat`, `AGY_CLI_DISABLE_AUTO_UPDATE=true` |
| `bash.nix` | `nixos.bash` | Starship (`../../starship.toml`), Zoxide (late-initialized in `environment.interactiveShellInit` after Starship), `fzf`, interactive aliases |
| `desktop.nix` | `nixos.desktop` | Timezone (`America/Los_Angeles`), locale, LightDM + XFCE, PipeWire, printing |
| `dev-tools.nix` | `nixos.dev-tools` | `direnv` + `nix-direnv`, `FZF_*` env vars, Linux CLI/admin packages |
| `firefox.nix` | `nixos.firefox` | `programs.firefox.enable = true` |
| `git.nix` | `nixos.git` | System git config (`safe.directory = /home/drif/.config/dotfiles`, aliases) |
| `homarr.nix` | `nixos.homarr` | `homarr.service` deploying `docker/homarr/` to `/home/drif/code/services/homarr` |
| `immich.nix` | `nixos.immich` | `immich.service` (`/home/drif/code/services/immich`, `/kyogre/immich`) + `immich-tailscale-serve` (`:2283`) |
| `media-host.nix` | `nixos.media-host` | UID/GID `993:993` (`jellyfin`/`sys_user`), Docker + autoPrune + CDI, NFS `/kyogre/roms`, `media-stack.service`, CLI wrappers (`arr-import`, `qb-configure`, `tunarr-sync`), timers, Discord bot |
| `networking.nix` | `nixos.networking` | Static `enp4s0` (`192.168.0.194/16`), firewall + `nixos-ts-in` Tailscale allowlist, SSH, Avahi (`enp4s0` only) + `avahi-alias-*`, Tailscale, Caddy `*.local` reverse proxies |
| `nh.nix` | `nixos.nh` | `nh` (`NH_FLAKE=/home/drif/.config/dotfiles`) + weekly store GC (`--keep-since 14d --keep 10`) |
| `observability.nix` | `nixos.observability` | Prometheus exporters (`node`, `zfs`, `smartctl` on Docker bridges only), `observability.service` (`docker/observability/`), `crash-otel-shipper` |
| `rex.nix` | `nixos.rex` | Rex Login Server (`socketActivation = false`, Tailscale Serve `:7297`, `drif` default / `corvi` allowed) + `REX_BIN_DIR` PATH preservation |
| `terminals.nix` | `nixos.terminals` | `wezterm`, `ghostty.terminfo` |
| `tmux.nix` | `nixos.tmux` | Inline server tmux config + `yank`/`resurrect` plugins |
| `vim.nix` | `nixos.vim` | `vim-full` with `YouCompleteMe`, `ale`, `nixd`, `vim-nix` |
| `zsh.nix` | `nixos.zsh` | System zsh with completion, colors, and `nh` aliases |

## Key Invariants & Constraints

- **Repo checkout path on NixOS:** `/home/drif/.config/dotfiles`.
- **Tailscale lockdown:** `networking.nix` enforces `nixos-ts-in` on `tailscale0` allowing only owned devices (`darth-cradler` & `vice`) and dropping external shared peers (e.g., `sand-01`). All web UIs bind to `127.0.0.1` behind Caddy or `tailscale serve`.
- **Bash + Starship + Zoxide ordering:** In `bash.nix`, keep `programs.zoxide.enableBashIntegration = false` and initialize `zoxide init bash` via `environment.interactiveShellInit = lib.mkAfter ...` guarded by `BASH_VERSION`. NixOS's built-in bash integration runs before `programs.bash.promptInit` (where Starship wraps `PROMPT_COMMAND`), which triggers zoxide's `_ZO_DOCTOR` warning.
- **Antigravity CLI:** Keep `AGY_CLI_DISABLE_AUTO_UPDATE = "true"` (read-only `/nix/store`) and import `nixpkgs-unstable` with `config.allowUnfree = true`.
- **Rex Login Server:** Keep `socketActivation = false` so Rex starts at boot over Tailscale Serve `:7297` for `tailscale:vincentcradler@gmail.com`.
- **New `.nix` files:** Run `git add -N modules/linux/<file>.nix` before `nix eval` / `nix build`, and add the module name to `imports` in `modules/linux/host-nixos.nix`.

## Verification & Deployment

```sh
# Format, lint, and pre-commit checks (on NixOS)
nix build -L .#checks.x86_64-linux.treefmt .#checks.x86_64-linux.pre-commit --no-link

# Evaluate NixOS derivation
nix eval .#nixosConfigurations.nixos.config.system.build.toplevel.drvPath

# Deploy locally on NixOS (only when explicitly requested)
nh os switch

# Deploy remotely from macOS (only when explicitly requested)
nh os switch ~/dotfiles -H nixos --target-host drif@192.168.0.194 --build-host drif@192.168.0.194 -e passwordless
```
