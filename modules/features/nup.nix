{ inputs, ... }:
{
  perSystem =
    { pkgs, ... }:
    let
      pythonEnv = pkgs.python3.withPackages (
        ps: [ ps.lz4 ] ++ pkgs.lib.optional (ps.pythonOlder "3.14") ps.backports-zstd
      );

      nupverify = pkgs.writeShellScriptBin "nupverify" ''
        set -euo pipefail
        export PYTHONDONTWRITEBYTECODE=1
        if [ -f "$PWD/scripts/pack_nup.py" ]; then
          script="$PWD/scripts/pack_nup.py"
        elif [ -f "$PWD/src/scripts/pack_nup.py" ]; then
          script="$PWD/src/scripts/pack_nup.py"
        else
          script="${inputs.nxnative-src}/scripts/pack_nup.py"
        fi
        exec ${pythonEnv}/bin/python3 "$script" --verify "$@"
      '';
    in
    {
      packages.nupverify = nupverify;

      devShells.nup = pkgs.mkShellNoCC {
        packages = [
          pythonEnv
          nupverify
          pkgs.zstd
          pkgs.lz4
        ];
      };
    };
}
