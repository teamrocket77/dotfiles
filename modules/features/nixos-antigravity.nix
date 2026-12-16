{ inputs, ... }:
{
  flake.modules.nixos.antigravity =
    { pkgs, ... }:
    let
      pkgsUnstable = import inputs.nixpkgs-unstable {
        inherit (pkgs.stdenv.hostPlatform) system;
        config.allowUnfree = true;
      };
    in
    {
      environment = {
        systemPackages = [
          pkgsUnstable.antigravity-cli
          pkgs.bubblewrap
          pkgs.socat
        ];
        variables.AGY_CLI_DISABLE_AUTO_UPDATE = "true";
      };
    };
}
