_: {
  flake.modules = {
    darwin.user-corvi =
      { pkgs, ... }:
      {
        users.users.corvi = {
          shell = pkgs.zsh;
          home = "/Users/corvi";
        };
        system.primaryUser = "corvi";
      };

    nixos.user-corvi = {
      # users.mutableUsers defaults to true, so omitting `password` preserves
      # /etc/shadow for direct console/GUI login without committing secrets.
      users.users.corvi = {
        name = "corvi";
        isNormalUser = true;
        home = "/home/corvi";
        extraGroups = [
          "networkmanager"
          "wheel"
          "docker"
          "sys_user"
        ];
        openssh.authorizedKeys.keys = [
          "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGGu5OQLgFtbSC1athJTdNxvxLea+S5ctcWYTTpQrspT vincentcradler@gmail.com"
        ];
      };
    };

    homeManager.user-corvi =
      { config, ... }:
      {
        home = {
          username = "corvi";
          homeDirectory = "/Users/corvi";
          stateVersion = "25.11";
          sessionPath = [ "$HOME/.nix-profile/bin" ];
          sessionVariables = { };
          file.".gemini/config/skills".source =
            config.lib.file.mkOutOfStoreSymlink "/Users/corvi/dotfiles/agents/skills";
        };
        programs.home-manager.enable = true;
      };
  };
}
