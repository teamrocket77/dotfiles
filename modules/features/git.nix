_: {
  flake.modules = {
    nixos.git = {
      programs.git = {
        enable = true;
        config = [
          { init.defaultbranch = "main"; }
          { safe.directory = "/home/drif/.config/dotfiles"; }
          {
            user = {
              username = "teamrocket77";
              email = "vincentcradler@gmail.com";
            };
          }
          {
            alias = {
              co = "checkout";
              br = "branch";
              ci = "ci";
              st = "status";
              lg = "log --oneline";
              d = "diff";
              a = "add";
            };
          }
        ];
      };
    };

    homeManager.git =
      { config, ... }:
      {
        xdg.configFile = {
          "git/config".source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/git/config";
          "git/ignore".source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/git/ignore";
        };
      };
  };
}
