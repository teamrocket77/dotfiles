# Shell, Editor & Standalone Dotfiles Context (Layer 1)

## Purpose

Owns user-level shell, editor, multiplexer, git, and terminal configurations shared between the personal Nix Mac (`vice`, symlinked via Home Manager) and non-Nix work Macs (`work-init.sh` + `zshenv.tmpl.sh`).

## Scope

- **In bounds:** `shell/` (`env/`, `rc/`), `nix.zsh`, `work-init.sh`, `zshenv.tmpl.sh`, `zsh.tmpl.sh`, `starship.toml`, `nvim/`, `tmux/`, `git/`, `kitty/`, `wezterm/`, `ghostty/`, `alacritty/`, `herdr/`, `halloy/`, `scripts/macos-defaults.sh`.
- **Cross-references:**
  - Home Manager symlink wiring on `vice` -> [`../modules/macos/CONTEXT.md`](../modules/macos/CONTEXT.md).
  - NixOS bash/starship/zoxide wiring (reads `starship.toml`) -> [`../modules/linux/CONTEXT.md`](../modules/linux/CONTEXT.md).
- **Out of bounds:** `modules/linux/` (except shared `starship.toml`), `docker/`.

## Shell Bootstrap Architecture

Zsh initialization is split into two stages so non-interactive shells (`nvim :!`, `system()`, scripts, cron) get the right `PATH`/env without loading slow interactive plugins:

| Stage | Files | Nix Mac (`vice`) | Non-Nix Work Mac |
| --- | --- | --- | --- |
| **All shells (`.zshenv`)** | `shell/env/*` (`env.sh`, `functions.sh`) | `homeManager.zsh` `envExtra` (`~/dotfiles/shell/env/*`) | `~/.zshenv` snippet from `zshenv.tmpl.sh` (`~/.config/shell/env/*`) |
| **Interactive (`.zshrc`)** | `shell/rc/*` (`aliases.sh`, `completion.sh`, `fzf.sh`, `keys.sh`, `man.sh`, `opt.zsh`, `plugins.sh`, `prompt-context.zsh`) | `nix.zsh` (`~/dotfiles/shell/rc/*`) | `work-init.sh` (`~/.config/shell/rc/*`) |

Both `nix.zsh` and `work-init.sh` re-run `_dotfiles_path` at the end because macOS `/etc/zprofile`'s `path_helper` reorders `PATH` after `.zshenv`.

## Key Invariants & Constraints

- **Non-Nix compatibility:** `work-init.sh`, `zshenv.tmpl.sh`, `shell/*`, and `scripts/macos-defaults.sh` MUST work without Nix installed. Guard Nix-only behavior with `[[ -n "$NIX_PROFILES" ]]` (and non-Nix plugin cloning with `[[ -z "$NIX_PROFILES" ]]`).
- **Zsh-only sourcing:** `nix.zsh`, `work-init.sh`, and `zshenv.tmpl.sh` use zsh glob qualifiers (`*(.N)`); do not source them from `bash` or `sh`.
- **Keep `shell/env/*` fast & side-effect-light:** Never source interactive plugins (`zsh-vi-mode`, `zsh-syntax-highlighting`) or slow subprocesses (`brew`, `xcrun`) from `shell/env/*`.
- **Top-level directory paths are load-bearing:** `modules/macos/*.nix` uses `mkOutOfStoreSymlink "/Users/corvi/dotfiles/<dir>"` and work Macs expect `~/.config/<dir>`. Do not move `nvim/`, `tmux/`, `shell/`, `git/`, `wezterm/`, `kitty/`, `ghostty/`, or `alacritty/` without updating both.
- **Machine-local secrets (untracked):** Put machine-specific tokens/helpers in `~/personal.sh` (sourced early by `shell/env/env.sh`) and per-machine Git identity/signing in `~/.config/git/local` (included by `git/config`).
- **Shared `starship.toml`:** Used both on macOS (with `shell/rc/prompt-context.zsh` dynamic context tokens) and on NixOS (`modules/linux/bash.nix` reads `../../starship.toml`).

## Verification

- Test Neovim config in isolation: `nix develop .#nvim`
- Verify shell scripts & secrets: `nix build -L .#checks.<system>.pre-commit --no-link`
- After editing `starship.toml`, also evaluate `nix eval .#nixosConfigurations.nixos.config.system.build.toplevel.drvPath`
