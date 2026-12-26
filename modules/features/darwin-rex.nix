{ inputs, ... }:
{
  flake.modules.darwin.rex =
    {
      config,
      lib,
      pkgs,
      ...
    }:
    let
      rexPkg = inputs.rex.packages.${pkgs.stdenv.hostPlatform.system}.rex;
      tailscaleBin = lib.getExe config.services.tailscale.package;
      serveSocket = "/Users/corvi/.local/state/rex/serve.sock";
    in
    {
      launchd.user.agents.rex-server = {
        script = ''
          set -eu
          /bin/mkdir -p /Users/corvi/.local/state/rex
          exec ${lib.getExe rexPkg} server run \
            --extra-listen "tailnet-serve://${serveSocket}"
        '';
        environment = {
          TERMINFO_DIRS = "${rexPkg}/share/terminfo:";
          GODEBUG = "";
        };
        serviceConfig = {
          RunAtLoad = true;
          KeepAlive = true;
          ThrottleInterval = 5;
          StandardOutPath = "/Users/corvi/Library/Logs/rex-server.log";
          StandardErrorPath = "/Users/corvi/Library/Logs/rex-server.log";
        };
      };

      launchd.daemons.rex-tailscale-serve = {
        script = ''
          set -eu
          ${tailscaleBin} wait
          exec ${tailscaleBin} serve --bg --https=7297 "unix:${serveSocket}"
        '';
        serviceConfig = {
          RunAtLoad = true;
          KeepAlive = {
            SuccessfulExit = false;
          };
          ThrottleInterval = 5;
          StandardOutPath = "/var/log/rex-tailscale-serve.log";
          StandardErrorPath = "/var/log/rex-tailscale-serve.log";
        };
      };
    };
}
