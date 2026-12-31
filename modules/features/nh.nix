_: {
  flake.modules = {
    darwin.nh = {
      environment.variables = {
        NH_FLAKE = "/Users/corvi/dotfiles";
        NH_DARWIN_FLAKE = "/Users/corvi/dotfiles";
        NH_HOME_FLAKE = "/Users/corvi/dotfiles";
      };
    };

    homeManager.nh = {
      programs.nh = {
        enable = true;
        flake = "/Users/corvi/dotfiles";
      };
    };

    nixos.nh = {
      programs.nh = {
        enable = true;
        flake = "/home/drif/.config/dotfiles";
        clean = {
          enable = true;
          dates = "weekly";
          extraArgs = "--keep-since 14d --keep 10";
        };
      };
      environment.variables = {
        NH_FLAKE = "/home/drif/.config/dotfiles";
        NH_OS_FLAKE = "/home/drif/.config/dotfiles";
      };
    };
  };
}
