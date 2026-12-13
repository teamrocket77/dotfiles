_: {
  flake.modules = {
    darwin.zsh = {
      programs.zsh = {
        enable = true;
        histSize = 10000;
      };
      environment.shellAliases = {
        darwin-switch = "sudo darwin-rebuild switch --flake ~/dotfiles#vice";
        darwin-check = "sudo darwin-rebuild check --flake ~/dotfiles#vice";
        nixos-switch = "nixos-rebuild switch --flake ~/dotfiles#nixos --target-host drif@192.168.0.194 --build-host drif@192.168.0.194 --sudo";
        nixos-check = "nixos-rebuild dry-activate --flake ~/dotfiles#nixos --target-host drif@192.168.0.194 --build-host drif@192.168.0.194 --sudo";
        g = "git";
      };
    };

    nixos.zsh = {
      programs.zsh = {
        enable = true;
        enableCompletion = true;
        enableLsColors = true;
        shellInit = "";
        shellAliases = {
          ll = "ls -l";
          check = "nixos-rebuild dry-activate --sudo --flake ~/.config/dotfiles#nixos";
          switch = "nixos-rebuild switch --sudo --flake ~/.config/dotfiles#nixos";
        };
        histSize = 10000;
        histFile = "$HOME/.zsh_history";
      };
    };

    homeManager.zsh =
      { pkgs, ... }:
      {
        programs.zsh = {
          enable = true;
          enableCompletion = true;
          syntaxHighlighting.enable = true;
          # .zshenv: env vars, PATH, and functions (shell/env/*) for ALL zsh invocations,
          # incl. non-interactive `zsh -c` (nvim :!, system(), scripts). Mirrors the
          # ~/.zshenv snippet used on non-Nix machines (see zshenv.tmpl.sh).
          envExtra = ''
            if [[ -d "$HOME/dotfiles/shell/env" ]]; then
              for f in "$HOME"/dotfiles/shell/env/*(.N); do source "$f"; done
            fi
          '';
          # .zshrc: interactive-only setup (plugins, prompt, aliases, keybindings) via
          # nix.zsh -> shell/rc/*.
          initContent = ''
            if [ -f "$HOME/dotfiles/nix.zsh" ]; then
              source "$HOME/dotfiles/nix.zsh"
            else
              echo "Unable to source $HOME/dotfiles/nix.zsh"
            fi
          '';
          shellAliases = {
            darwin-switch = "sudo darwin-rebuild switch --flake ~/dotfiles#vice";
            darwin-check = "sudo darwin-rebuild check --flake ~/dotfiles#vice";
            home-switch = "home-manager switch --flake ~/dotfiles#corvi";
            home-check = "home-manager build --flake ~/dotfiles#corvi";
            nixos-switch = "nixos-rebuild switch --flake ~/dotfiles#nixos --target-host drif@192.168.0.194 --build-host drif@192.168.0.194 --sudo";
            nixos-check = "nixos-rebuild dry-activate --flake ~/dotfiles#nixos --target-host drif@192.168.0.194 --build-host drif@192.168.0.194 --sudo";
          };
          plugins = [
            {
              name = "pure";
              src = pkgs.fetchFromGitHub {
                owner = "sindresorhus";
                repo = "pure";
                rev = "v1.28.3";
                sha256 = "sha256-ZNi0ruTX9HRELXq1yvTm+StOuQ0UZgK6toMSgwqSD9A=";
              };
            }
          ];
        };
      };
  };
}
