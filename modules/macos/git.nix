_: {
  flake.modules.homeManager.git =
    { config, ... }:
    {
      xdg.configFile = {
        "git/config".source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/git/config";
        "git/ignore".source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/git/ignore";
      };
    };
}
