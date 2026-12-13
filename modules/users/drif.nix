_: {
  flake.modules.nixos.user-drif = {
    users.users.drif = {
      isNormalUser = true;
      description = "drif";
      home = "/home/drif";
      openssh.authorizedKeys.keys = [
        "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGGu5OQLgFtbSC1athJTdNxvxLea+S5ctcWYTTpQrspT vincentcradler@gmail.com"
      ];
      extraGroups = [
        "networkmanager"
        "wheel"
        "docker"
        "sys_user"
      ];
    };

    services.displayManager.autoLogin = {
      enable = true;
      user = "drif";
    };

    security.sudo.extraRules = [
      {
        users = [
          "drif"
          "corvi"
        ];
        commands = [
          {
            command = "ALL";
            options = [ "NOPASSWD" ];
          }
        ];
      }
    ];
  };
}
