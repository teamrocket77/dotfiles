{ inputs, ... }:
{
  systems = [
    "aarch64-darwin"
    "x86_64-linux"
  ];

  perSystem =
    { system, ... }:
    {
      _module.args.pkgs =
        if builtins.match ".*-darwin" system != null then
          inputs.nixpkgs-darwin.legacyPackages.${system}
        else
          inputs.nixpkgs.legacyPackages.${system};
    };
}
