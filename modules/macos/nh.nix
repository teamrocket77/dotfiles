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
  };
}
