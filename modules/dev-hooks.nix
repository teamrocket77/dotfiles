{ inputs, ... }:
{
  imports = [
    inputs.treefmt-nix.flakeModule
    inputs.git-hooks-nix.flakeModule
  ];

  perSystem =
    { config, pkgs, ... }:
    {
      treefmt = {
        projectRootFile = "flake.nix";
        programs.nixfmt.enable = true;
      };

      pre-commit.settings.hooks = {
        treefmt = {
          enable = true;
          package = config.treefmt.build.wrapper;
        };
        statix.enable = true;
        deadnix.enable = true;
        check-yaml = {
          enable = true;
          files = "^(docker|\\.github/workflows)/.*\\.ya?ml$";
          args = [ "--unsafe" ];
        };
        shellcheck = {
          enable = true;
          files = "^docker/.*\\.sh$";
        };
        ripsecrets.enable = true;
        detect-private-keys.enable = true;
        check-merge-conflicts.enable = true;
        check-added-large-files.enable = true;
      };

      devShells.default = pkgs.mkShell {
        shellHook = config.pre-commit.installationScript;
        packages = [
          config.treefmt.build.wrapper
          pkgs.statix
          pkgs.deadnix
        ];
      };
    };
}
