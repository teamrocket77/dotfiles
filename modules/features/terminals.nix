_: {
  flake.modules.homeManager.terminals =
    { config, pkgs, ... }:
    {
      home.packages = with pkgs; [
        wezterm
        kitty
        ghostty-bin
      ];

      home.file.".terminfo/77/wezterm".source = "${pkgs.wezterm.terminfo}/share/terminfo/77/wezterm";

      xdg.configFile = {
        "wezterm" = {
          source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/wezterm";
          recursive = true;
        };
        "ghostty" = {
          source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/ghostty";
          recursive = true;
        };
        "kitty" = {
          source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/kitty";
          recursive = true;
        };
        "alacritty" = {
          source = config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/alacritty";
          recursive = true;
        };
      };
    };

  flake.modules.nixos.terminals =
    { pkgs, ... }:
    {
      environment.systemPackages = with pkgs; [
        wezterm
        ghostty.terminfo
      ];
    };
}
