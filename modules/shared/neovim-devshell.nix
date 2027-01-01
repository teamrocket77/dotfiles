_: {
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
