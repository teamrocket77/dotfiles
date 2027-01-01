# Dotfiles — ICM Root Router (Layer 0)

> **Interpretable Context Methodology (ICM):** Do not scan the whole repository up front. Use the routing table below to load **only** the `CONTEXT.md` for the domain you are editing (`CLAUDE.md` symlinks here).

## Universal Rules

- **Git commits:** Never add `Co-Authored-By` (or any other co-author attribution) trailers to git commit messages.
- **Communication:**
  - Always display all pending/open action items for the user until they are explicitly acknowledged or completed.
  - Always write responses as if the user has not opened any files — summarize concrete changes, paths, and exact commands inline.
- **No unrequested deploys or pushes:** Never run `nh darwin/home/os switch`, `nixos-rebuild switch`, `darwin-rebuild switch`, or `git push` unless explicitly asked.
- **New `.nix` files in Git flake:** Run `git add -N <file>` on any newly created `.nix` file before `nix flake lock`, `nix eval`, or `nix build`, otherwise `import-tree` will not see it.
- **Unfree packages from `nixpkgs-unstable`:** Import `inputs.nixpkgs-unstable` with `config.allowUnfree = true` (never read unfree packages from `legacyPackages` directly).
- **Non-Nix compatibility:** Keep `scripts/macos-defaults.sh`, `work-init.sh`, and `zshenv.tmpl.sh` standalone — non-Nix work Macs depend on them. Do not migrate macOS defaults exclusively into `nix-darwin`.
- **Public repo secrets boundary:** Never commit plaintext secrets (`.env`, API keys, VPN keys, `personal.sh`, `git/local`, `*arr` `config.xml`).

## Context Routing Table (Layer 1)

| If your task involves... | Read first | Primary scope |
| --- | --- | --- |
| **macOS** (`vice` nix-darwin, `corvi` Home Manager, Homebrew, AeroSpace, macOS defaults) | [`modules/macos/CONTEXT.md`](modules/macos/CONTEXT.md) | `modules/macos/`, `aerospace/`, `scripts/macos-defaults.sh`, `agents/skills/` |
| **Linux / NixOS** (`nixos` server, hardware/ZFS/NVIDIA, networking/Caddy/Tailscale, systemd, bash/zoxide) | [`modules/linux/CONTEXT.md`](modules/linux/CONTEXT.md) | `modules/linux/` |
| **Homelab Docker Stacks** (`*arr`, Jellyfin, Tunarr, Immich, OTel/Grafana/Loki, Homarr) | [`docker/CONTEXT.md`](docker/CONTEXT.md) | `docker/` (Linux/NixOS only) |
| **Shared Nix Flake** (`flake.nix`, inputs, `flake-parts`, `treefmt`, pre-commit hooks, shared Nix & `corvi` user, devShells) | [`modules/shared/CONTEXT.md`](modules/shared/CONTEXT.md) | `flake.nix`, `modules/shared/` |
| **Shell, Editor & Non-Nix Macs** (`zsh`, `shell/`, `nvim/`, `tmux/`, terminals, `git/`, `work-init.sh`) | [`shell/CONTEXT.md`](shell/CONTEXT.md) | `shell/`, `nix.zsh`, `work-init.sh`, `zshenv.tmpl.sh`, `starship.toml`, `nvim/`, `tmux/`, `git/`, `kitty/`, `wezterm/`, `ghostty/`, `alacritty/` |
| **Infrastructure Roadmap / Backlog** | [`TODO.md`](TODO.md) | Open NixOS, Docker, secrets, and macOS polish items |

## Quick Verification & Deployment

Verify Nix edits locally before reporting (replace `<system>` with `aarch64-darwin` on macOS or `x86_64-linux` on NixOS):

- **Format & lint/pre-commit checks:**
  `nix build -L .#checks.<system>.treefmt .#checks.<system>.pre-commit --no-link`
- **Evaluate affected derivations:**
  - `nix eval .#darwinConfigurations.vice.config.system.build.toplevel.drvPath`
  - `nix eval .#homeConfigurations.corvi.activationPackage.drvPath`
  - `nix eval .#nixosConfigurations.nixos.config.system.build.toplevel.drvPath`

Deploy commands (only when explicitly requested; prefer `nh`):

- **macOS:** `nh darwin switch` and `nh home switch` (`NH_FLAKE=~/dotfiles`)
- **Remote NixOS from Mac:** `nh os switch ~/dotfiles -H nixos --target-host drif@192.168.0.194 --build-host drif@192.168.0.194 -e passwordless`
- **Local NixOS:** `nh os switch` (`NH_FLAKE=/home/drif/.config/dotfiles`)
