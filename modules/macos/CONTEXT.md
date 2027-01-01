# macOS Context (Layer 1 — `vice` & `corvi`)

## Purpose

Manages the personal Apple Silicon Mac (`vice`, `aarch64-darwin`) via `nix-darwin` (`darwinConfigurations.vice`) and standalone Home Manager (`homeConfigurations.corvi`).

## Scope

- **In bounds:** `modules/macos/*.nix`, `aerospace/`, `scripts/macos-defaults.sh`, `agents/skills/`.
- **Cross-references:**
  - Shared Nix settings, `corvi` user definition, and flake checks -> [`../shared/CONTEXT.md`](../shared/CONTEXT.md).
  - Symlinked shell, Neovim, tmux, git, and terminal configs -> [`../../shell/CONTEXT.md`](../../shell/CONTEXT.md).
- **Out of bounds:** `modules/linux/`, `docker/` (Linux/NixOS-only). Do not load or edit NixOS modules when working on macOS tasks.

## File Map (`modules/macos/`)

| File | Flake Modules | Responsibility |
| --- | --- | --- |
| `host-vice.nix` | `darwin.vice`, `homeManager.corvi` | Host composition + `darwinConfigurations.vice` and `homeConfigurations.corvi` outputs |
| `aerospace.nix` | `darwin.aerospace` | AeroSpace tap/cask + activation script rendering `aerospace/aerospace.toml.erb` |
| `dev-tools.nix` | `darwin.dev-tools`, `homeManager.dev-tools` | macOS system CLI packages, GPG agent, Home Manager `direnv`/`pandoc`/packages |
| `firefox.nix` | `homeManager.firefox` | Firefox privacy policies, DoH, uBlock Origin, custom search engines |
| `git.nix` | `homeManager.git` | XDG out-of-store symlinks for `git/config` and `git/ignore` |
| `homebrew.nix` | `darwin.homebrew` | `nix-homebrew` (Rosetta, immutable taps), brews, and casks |
| `macos-defaults.nix` | `darwin.macos-defaults` | Touch ID sudo (`pam.services.sudo_local`), manpages, `system.stateVersion = 6` |
| `neovim.nix` | `homeManager.neovim` | `pkgs.neovim` + XDG out-of-store symlink to `nvim/` |
| `nh.nix` | `darwin.nh`, `homeManager.nh` | `nh` enabled with `NH_FLAKE=/Users/corvi/dotfiles` |
| `rex.nix` | `darwin.rex` | Launchd `rex-server` user agent + `rex-tailscale-serve` daemon (`:7297`) |
| `tailscale.nix` | `darwin.tailscale` | `services.tailscale.enable = true` |
| `terminals.nix` | `homeManager.terminals` | WezTerm/Kitty/Ghostty packages + XDG symlinks for `wezterm/`, `ghostty/`, `kitty/`, `alacritty/` |
| `tmux.nix` | `darwin.tmux`, `homeManager.tmux` | System `tmux` sourcing `~/.config/tmux/tmux.conf` + XDG symlink to `tmux/` |
| `vim.nix` | `darwin.vim` | Lightweight customized `vim-full` fallback |
| `zsh.nix` | `darwin.zsh`, `homeManager.zsh` | Zsh bootstrap (`shell/env/*` in `.zshenv`, `nix.zsh` in `.zshrc`, `pure` prompt, `nh` aliases) |

## Key Invariants & Constraints

- **Repo checkout path on macOS:** `/Users/corvi/dotfiles` (`~/dotfiles`). `mkOutOfStoreSymlink` calls in `git.nix`, `neovim.nix`, `terminals.nix`, `tmux.nix`, and `modules/shared/user-corvi.nix` (`~/.gemini/config/skills -> agents/skills`) depend on top-level directories staying at repo root.
- **Non-Nix work-Mac compatibility:** Keep `scripts/macos-defaults.sh`, `work-init.sh`, and `zshenv.tmpl.sh` standalone. Do not migrate `scripts/macos-defaults.sh` exclusively into `modules/macos/macos-defaults.nix`.
- **Homebrew taps:** `nix-homebrew.mutableTaps = false`; any new tap must be declared as a flake input in `flake.nix` and wired into `nix-homebrew.taps`.
- **New `.nix` files:** Run `git add -N modules/macos/<file>.nix` before `nix eval` / `nix build`, and add the module name to `imports` in `modules/macos/host-vice.nix`.

## Verification & Deployment

```sh
# Format, lint, and pre-commit checks (on macOS)
nix build -L .#checks.aarch64-darwin.treefmt .#checks.aarch64-darwin.pre-commit --no-link

# Evaluate macOS derivations (works on macOS or Linux)
nix eval .#darwinConfigurations.vice.config.system.build.toplevel.drvPath
nix eval .#homeConfigurations.corvi.activationPackage.drvPath

# Deploy (only when explicitly requested)
nh darwin switch
nh home switch
```
