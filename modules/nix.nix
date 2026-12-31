{ inputs, ... }:
let
  sharedNix = {
    nix = {
      registry.dotfiles.flake = inputs.self;
      settings.experimental-features = [
        "nix-command"
        "flakes"
      ];
    };
    nixpkgs.config.allowUnfree = true;
  };
in
{
  flake.modules.darwin.nix = {
    imports = [ sharedNix ];

    nix = {
      gc = {
        automatic = true;
        interval = {
          Weekday = 7;
          Hour = 8;
          Minute = 0;
        };
        options = "--delete-older-than 30d";
      };
      optimise = {
        automatic = true;
        interval = {
          Day = 30;
        };
      };
      settings = {
        substituters = [ "https://cache.nixos.org/" ];
        min-free = 5 * 1024 * 1024 * 1024;
        max-free = 10 * 1024 * 1024 * 1024;
      };
    };

    nixpkgs.overlays = [ ];
  };

  flake.modules.nixos.nix = {
    imports = [ sharedNix ];

    nix = {
      optimise = {
        automatic = true;
        dates = [ "monthly" ];
      };
      settings = {
        min-free = 5 * 1024 * 1024 * 1024;
        max-free = 10 * 1024 * 1024 * 1024;
      };
    };
  };
}
