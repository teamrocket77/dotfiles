# Shared Nix Flake Context (Layer 1)

## Purpose

Owns cross-platform flake infrastructure (`flake.nix` + `modules/shared/*.nix`) shared across `aarch64-darwin` (`vice` / `corvi`) and `x86_64-linux` (`nixos`).

## Scope

- **In bounds:** `flake.nix`, `flake.lock`, `modules/shared/*.nix`, `.github/workflows/ci.yml`.
- **Out of bounds:** Platform-specific host/feature configuration belongs in [`../macos/CONTEXT.md`](../macos/CONTEXT.md) or [`../linux/CONTEXT.md`](../linux/CONTEXT.md).

## File Map (`modules/shared/`)

| File | Scope | Responsibility |
| --- | --- | --- |
| `flake-parts.nix` | `perSystem` | Declares `systems = [ "aarch64-darwin" "x86_64-linux" ]` and maps `pkgs` to `nixpkgs-darwin` on Darwin vs `nixpkgs` on Linux |
| `dev-hooks.nix` | `perSystem` | Configures `treefmt` (`nixfmt`), `git-hooks-nix` pre-commit hooks (`treefmt`, `statix`, `deadnix`, `check-yaml`, `shellcheck`, `ripsecrets`, `detect-private-keys`, `check-merge-conflicts`, `check-added-large-files`), and `devShells.default` |
| `nix.nix` | `darwin.nix`, `nixos.nix` | Shared Nix settings (`registry.dotfiles`, `nix-command flakes`, `allowUnfree = true`) + platform-specific GC/optimise and `min-free`/`max-free` |
| `user-corvi.nix` | `darwin.user-corvi`, `homeManager.user-corvi`, `nixos.user-corvi` | Cross-platform `corvi` account (macOS primary user, Home Manager state + `~/.gemini/config/skills` symlink, NixOS normal user + SSH key) |
| `nup.nix` | `perSystem` | `packages.nupverify` and `devShells.nup` (using `nxnative-src`) |
| `neovim-devshell.nix` | `perSystem` | `devShells.nvim` for testing Neovim config in isolation |

## Key Invariants & Constraints

- **Auto-discovery (`import-tree`):** `flake.nix` imports `(inputs.import-tree ./modules)`, which recursively loads all `.nix` files under `modules/` (ignoring `.md` files like `CONTEXT.md`). Any **new** `.nix` file MUST be staged with `git add -N <file>` before Nix commands can see it.
- **Channel pins:** `nixpkgs` (`nixos-26.05`), `nixpkgs-darwin` (`nixpkgs-26.05-darwin`), `nix-darwin` (`nix-darwin-26.05`), `home-manager` (`release-26.05`), plus `nixpkgs-unstable` for select packages.
- **Unfree unstable packages:** Never pull unfree packages directly from `inputs.nixpkgs-unstable.legacyPackages.<system>`; import `inputs.nixpkgs-unstable` with `config.allowUnfree = true`.
- **Keep relative paths uniform:** All platform and shared modules live 2 directories below repo root (`modules/{macos,linux,shared}/*.nix`), so repo-root relative references stay `../../...`.

## Verification

```sh
# Format Nix files
nix fmt

# Run full lint/format/security checks for current host (<system> = x86_64-linux or aarch64-darwin)
nix build -L .#checks.<system>.treefmt .#checks.<system>.pre-commit --no-link

# Evaluate all three configurations after shared changes
nix eval .#darwinConfigurations.vice.config.system.build.toplevel.drvPath
nix eval .#homeConfigurations.corvi.activationPackage.drvPath
nix eval .#nixosConfigurations.nixos.config.system.build.toplevel.drvPath
```
