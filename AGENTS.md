# Agent Guidelines

## Git Commits

- Do not add `Co-Authored-By` (or any other co-author attribution) trailers to git commit messages.

## Communication

- Always display all pending/open action items for the user until they are explicitly acknowledged or completed.
- Always write responses as if the user has not opened any files — summarize concrete changes, paths, and exact commands inline rather than assuming they read the files.

## Repository Overview

Unified dendritic Nix flake (`flake-parts` + `import-tree`) plus standalone dotfiles for non-Nix Macs:

- `flake.nix` — flake inputs (`nixpkgs` 26.05, `nixpkgs-unstable`, `nixpkgs-darwin`, `nix-darwin`, `home-manager`, `rex`, `nix-homebrew`, `treefmt-nix`, `git-hooks-nix`).
- `modules/hosts/` — host wiring:
  - `vice.nix` — macOS (`aarch64-darwin`, `darwinConfigurations.vice`) and standalone Home Manager (`homeConfigurations.corvi`).
  - `nixos.nix` — NixOS server (`x86_64-linux`, `nixosConfigurations.nixos`, SSH `drif@192.168.0.194`, Tailscale `nixos.tail4177bc.ts.net`, default user `drif`, also user `corvi`).
- `modules/features/` — dendritic feature modules (`nixos-*.nix` for NixOS-only features like `nixos-rex.nix`, `nixos-antigravity.nix`, `nixos-networking.nix`, `nixos-media-host.nix`; shared filenames like `dev-tools.nix`, `zsh.nix`, `nh.nix` for cross-platform features).
- `modules/users/` — user definitions (`corvi.nix`, `drif.nix`).
- `shell/`, `work-init.sh`, `zshenv.tmpl.sh`, `scripts/macos-defaults.sh` — shell/macOS setup shared with non-Nix work machines.
- `docker/media-stack/` — Docker Compose `*arr` stack deployed to `/home/drif/code/torrenting/media-stack` with host UID/GID `993:993` (`jellyfin`/`sys_user`).
- `agents/skills/` — custom Antigravity skills symlinked to `~/.gemini/config/skills` via Home Manager.
- `TODO.md` — tracked infrastructure roadmap (secrets, OTel, remote IRC bouncer, NixOS/macOS polish).

## Constraints & Conventions

- **Non-Nix compatibility:** Keep `scripts/macos-defaults.sh`, `work-init.sh`, and `zshenv.tmpl.sh` standalone — other work/non-Nix Macs depend on them. Do not migrate macOS defaults exclusively into `nix-darwin`.
- **New Nix files in Git flake:** Run `git add -N <file>` on any newly created `.nix` files before running `nix flake lock`, `nix eval`, or `nix build`, otherwise `import-tree` will not see them.
- **Unfree packages from `nixpkgs-unstable`:** Import `inputs.nixpkgs-unstable` with `config.allowUnfree = true` (do not read unfree packages from `legacyPackages` directly).
- **NixOS services:**
  - Rex runs in Login Server mode (`services.rex.loginServer`) started at boot (`socketActivation = false`) over Tailscale Serve (port `7297`) for `tailscale:vincentcradler@gmail.com` (`drif` default, `corvi` allowed).
  - Keep `AGY_CLI_DISABLE_AUTO_UPDATE = "true"` on NixOS since `agy` lives in read-only `/nix/store`.
- **No unrequested deploys or pushes:** Do not run `nh darwin/home/os switch`, `nixos-rebuild switch`, or `git push` unless explicitly asked.

## Verification & Deployment

Verify Nix edits locally before reporting:
- Format & lint/pre-commit checks (`nixfmt`, `statix`, `deadnix`, `shellcheck`, `check-yaml`, `ripsecrets`):
  `nix build -L .#checks.aarch64-darwin.treefmt .#checks.aarch64-darwin.pre-commit --no-link`
- Evaluate affected derivations:
  - `nix eval .#nixosConfigurations.nixos.config.system.build.toplevel.drvPath`
  - `nix eval .#darwinConfigurations.vice.config.system.build.toplevel.drvPath`
  - `nix eval .#homeConfigurations.corvi.activationPackage.drvPath`

Deploy commands (prefer `nh`; `NH_FLAKE` defaults to `~/dotfiles` on macOS and `/home/drif/.config/dotfiles` on NixOS):
- macOS: `nh darwin switch` and `nh home switch`
- Remote NixOS from Mac: `nh os switch ~/dotfiles -H nixos --target-host drif@192.168.0.194 --build-host drif@192.168.0.194 -e passwordless`
- Local NixOS: `nh os switch`
