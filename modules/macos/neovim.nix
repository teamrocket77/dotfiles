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
}
