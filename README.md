# Dotfiles

Personal macOS config, managed with nix-darwin + home-manager on the personal
machine and sourced directly from `~/.config` on work/non-Nix machines.

## Shell bootstrap

Shell behavior lives in `shell/*` (glob-sourced, in order). There are two
entrypoints that do the sourcing — pick the one matching the machine:

| Entrypoint      | Machine            | Sources                |
| --------------- | ------------------ | ---------------------- |
| `nix.zsh`       | personal / Nix     | `~/dotfiles/shell/*`   |
| `work-init.sh`  | work / non-Nix     | `~/.config/shell/*`    |

To use it on a work machine, source it from `~/.zshrc`:

```sh
[ -f ~/.config/work-init.sh ] && source ~/.config/work-init.sh
```

Notes:

- **zsh only.** `work-init.sh` uses zsh glob qualifiers (`*(.N)`); do not source
  it from bash/sh. It is meant to be *sourced*, not executed — the shebang is
  cosmetic.
- **First run clones plugins.** Sourcing pulls `shell/env.sh`, which git-clones
  zsh-autosuggestions and zsh-syntax-highlighting into `~/zsh`. Idempotent after
  the first run.

### Machine-local secrets

`shell/env.sh` sources `~/personal.sh` early if it exists. Put machine-specific
secrets and auth (API keys, tokens, work AWS/Okta helpers) there — it is not
tracked in this repo — rather than hardcoding them in `~/.zshrc`.

Per-machine Git identity and signing (`user.name`, `user.email`,
`user.signingkey`, `commit.gpgsign`, `tag.gpgsign`, `gpg.program`) belong in
untracked `~/.config/git/local`, which is automatically included by
`git/config`.

## Mounting shared drives via UTM

```sh
mkdir <mnt_dir>
sudo mount -t 9p -o trans=virtio share <mnt_dir> -oversion=9p2000.L
```

## Nix

Unified dendritic flake (`flake-parts` + `import-tree`) managing macOS (`vice`),
standalone Home Manager (`corvi`), and the NixOS server (`nixos`):

```sh
# Default flake path via `nh` (`NH_FLAKE`: ~/dotfiles on macOS, ~/.config/dotfiles on NixOS)
nh darwin switch
nh home switch
nh os switch

# macOS (nix-darwin)
sudo darwin-rebuild switch --flake ~/dotfiles#vice
sudo darwin-rebuild check --flake ~/dotfiles#vice

# Home Manager (standalone)
home-manager switch --flake ~/dotfiles#corvi
home-manager build --flake ~/dotfiles#corvi

# NixOS server (built & deployed over SSH from Mac via `nh`)
# `SSH_AUTH_SOCK=""` avoids `nh` running `ssh-add` against gpg-agent when `enableSSHSupport = true`.
SSH_AUTH_SOCK="" nh os switch ~/dotfiles -H nixos \
  --target-host drif@192.168.0.194 \
  --build-host drif@192.168.0.194 \
  -e passwordless
SSH_AUTH_SOCK="" nh os switch -n ~/dotfiles -H nixos \
  --target-host drif@192.168.0.194 \
  --build-host drif@192.168.0.194 \
  -e passwordless
SSH_AUTH_SOCK="" nh os build ~/dotfiles -H nixos \
  --build-host drif@192.168.0.194

# NixOS server (raw nixos-rebuild fallback)
nixos-rebuild switch --flake ~/dotfiles#nixos \
  --target-host drif@192.168.0.194 \
  --build-host drif@192.168.0.194 \
  --sudo

# Optional one-time symlinks if you want bare `darwin-rebuild switch` /
# `nixos-rebuild switch --sudo` without passing `--flake`:
#   macOS: sudo ln -sfn ~/dotfiles /etc/nix-darwin
#   NixOS: sudo ln -sfn ~/.config/dotfiles /etc/nixos

# Formatting, linting, pre-commit hooks, and devShells
nix fmt
nix flake check
nix develop          # installs pre-commit hooks (treefmt, statix, deadnix, check-yaml, shellcheck, ripsecrets, detect-private-keys, check-merge-conflicts, check-added-large-files)
nix develop .#nvim   # Neovim devShell
```

## Media Stack & Deduplication

See [docker/media-stack/README.md](docker/media-stack/README.md) for migrating the
`*arr` stack to Docker Compose. To deduplicate `/kyogre` and fix `993:993`
permissions from your Mac (dry-run first, then apply):

```sh
scp ~/dotfiles/docker/media-stack/dedup-media.sh drif@192.168.0.194:~/
ssh drif@192.168.0.194 '~/dedup-media.sh --all --fix-perms'
# Review output, then apply:
ssh -t drif@192.168.0.194 'sudo ~/dedup-media.sh --all --fix-perms --apply'
```
