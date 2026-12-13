{ inputs, ... }:
{
  flake.modules.darwin.aerospace = {
    nix-homebrew.taps = {
      "nikitabobko/homebrew-tap" = inputs.aerospace;
    };
    homebrew.casks = [
      { name = "nikitabobko/tap/aerospace"; }
    ];
  };

  flake.modules.homeManager.aerospace =
    { config, ... }:
    {
      xdg.configFile."aerospace" = {
        source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/aerospace";
        recursive = true;
      };
    };
}
