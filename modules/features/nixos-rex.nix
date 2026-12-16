{ inputs, ... }:
{
  flake.modules.nixos.rex = {
    imports = [ inputs.rex.nixosModules.default ];

    services.rex.loginServer = {
      enable = true;
      socketActivation = false;
      tailscaleServe.enable = true;
      accounts = {
        drif.principals = [ "tailscale:vincentcradler@gmail.com" ];
        corvi.principals = [ "tailscale:vincentcradler@gmail.com" ];
      };
      defaults."tailscale:vincentcradler@gmail.com" = "drif";
    };

    # NixOS resets PATH in interactive shells; keep REX_BIN_DIR first inside Rex sessions.
    environment.interactiveShellInit = ''
      if [ -n "$REX_BIN_DIR" ]; then
        export PATH="$REX_BIN_DIR:$PATH"
      fi
    '';
  };
}
