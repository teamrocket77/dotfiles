{ inputs, ... }:
{
  flake.modules.darwin.homebrew =
    { config, ... }:
    {
      imports = [ inputs.nix-homebrew.darwinModules.nix-homebrew ];

      nix-homebrew = {
        enable = true;
        enableRosetta = true;
        user = "corvi";
        mutableTaps = false;
        taps = {
          "homebrew/homebrew-core" = inputs.homebrew-core;
          "homebrew/homebrew-cask" = inputs.homebrew-cask;
          "felixkratz/homebrew-formulae" = inputs.homebrew-felixkratz;
        };
      };

      homebrew = {
        enable = true;
        taps = builtins.attrNames config.nix-homebrew.taps;
        brews = [
          { name = "minikube"; }
          { name = "helm"; }
          { name = "kubeconform"; }
          { name = "qemu"; }
          { name = "kustomize"; }
          { name = "mosh"; }
          { name = "nmap"; }
          { name = "shellcheck"; }
          { name = "shfmt"; }
          { name = "yamlfmt"; }
          { name = "felixkratz/formulae/borders"; }
          { name = "mcat"; }
          { name = "gh"; }
        ];
        casks = [
          { name = "font-jetbrains-mono-nerd-font"; }
          { name = "docker-desktop"; }
          { name = "little-snitch"; }
          { name = "flux-app"; }
          { name = "draw-things"; }
          { name = "google-chrome"; }
          { name = "obsidian"; }
          { name = "alacritty"; }
          { name = "1password-cli"; }
          { name = "rex-app"; }
          { name = "moonfin"; }
          { name = "kitty"; }
          { name = "firefox"; }
          { name = "dotnet-sdk"; }
        ];
      };
    };
}
