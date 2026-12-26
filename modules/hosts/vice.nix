{ inputs, config, ... }:
{
  flake = {
    modules = {
      darwin.vice = {
        imports = with config.flake.modules.darwin; [
          nix
          user-corvi
          zsh
          tmux
          vim
          dev-tools
          aerospace
          homebrew
          tailscale
          rex
          macos-defaults
          nh
        ];
        nixpkgs.hostPlatform = "aarch64-darwin";
      };

      homeManager.corvi = {
        imports = with config.flake.modules.homeManager; [
          user-corvi
          zsh
          tmux
          neovim
          git
          firefox
          terminals
          dev-tools
          nh
        ];
      };
    };

    darwinConfigurations.vice = inputs.nix-darwin.lib.darwinSystem {
      modules = [ config.flake.modules.darwin.vice ];
    };

    homeConfigurations.corvi = inputs.home-manager.lib.homeManagerConfiguration {
      pkgs = inputs.nixpkgs-darwin.legacyPackages.aarch64-darwin;
      modules = [ config.flake.modules.homeManager.corvi ];
    };
  };
}
