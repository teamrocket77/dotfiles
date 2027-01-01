_: {
  flake.modules = {
    darwin.tmux =
      { pkgs, ... }:
      {
        environment.systemPackages = [ pkgs.tmux ];
        programs.tmux = {
          enable = true;
          enableVim = true;
          extraConfig = ''
            source-file ~/.config/tmux/tmux.conf
          '';
        };
      };

    homeManager.tmux =
      { config, ... }:
      {
        xdg.configFile."tmux" = {
          source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/tmux";
          recursive = true;
        };
      };
  };
}
