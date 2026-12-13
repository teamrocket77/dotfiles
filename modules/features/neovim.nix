_: {
  flake.modules.homeManager.neovim =
    { config, pkgs, ... }:
    {
      home.packages = [ pkgs.neovim ];
      xdg.configFile."nvim" = {
        source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/nvim";
        recursive = true;
      };
    };

  perSystem =
    { pkgs, ... }:
    {
      devShells.nvim = pkgs.mkShell {
        packages = with pkgs; [
          neovim
          python3
          opentofu
          ripgrep
          luarocks
          lua
        ];
        env = {
          XDG_CONFIG_HOME = ".";
          XDG_DATA_HOME = "/tmp/mason";
        };
        shellHook = ''
          mkdir -p ./.local
        '';
      };
    };
}
