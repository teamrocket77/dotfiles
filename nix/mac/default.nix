{ pkgs, inputs, ... }:

{
    imports = [
        ../dev.nix
        ../base.nix
    ];
    environment.systemPackages = with pkgs; [
      utm
      fluxcd
      anki-bin
      cargo
      rustc
      tenv
      halloy
      tree-sitter
      clang-tools
      bat
      pv
      groff
    ];
    nix-homebrew = {
      enable = true;
      enableRosetta = true;
      user = "corvi";
      taps = {
        "homebrew/homebrew-core" = inputs.homebrew-core;
        "homebrew/homebrew-cask" = inputs.homebrew-cask;
        "nikitabobko/AeroSpace" = inputs.aerospace;
        };
        };
        homebrew = {
        enable = true;
        brews = [
        { name = "minikube"; }
        { name = "helm"; }
        { name = "kubeconform"; }
        { name = "qemu"; }
        { name = "kustomize"; }
        { name = "mosh"; }
        { name = "nmap"; }
        { name = "FelixKratz/formulae/borders"; }
        ];
        casks = [
        { name = "font-jetbrains-mono-nerd-font"; }
        { name = "nikitabobko/tap/aerospace"; }
        { name = "docker-desktop"; }
        { name = "rectangle"; }
        { name = "little-snitch"; }
        { name = "brave-browser"; }
        { name = "flux-app"; }
        { name = "draw-things"; }
        { name = "google-chrome"; }
        { name = "obsidian"; }
        { name = "alacritty"; }
        { name = "1password-cli"; }
        { name = "obsidian"; }
        ];
        };
        security.pam.services.sudo_local = {
        enable = true;
        touchIdAuth = true;
        reattach = true;
        };
        users.users.corvi = {
        shell = pkgs.zsh;
        home = "/Users/corvi";
        };

        nixpkgs.hostPlatform = "aarch64-darwin";
        nixpkgs.config.allowUnfree = true;
        system = {
          configurationRevision = inputs.self.rev or inputs.self.dirtyRev or null;

# Used for backwards compatibility, please read the changelog before changing.
# $ darwin-rebuild changelog
stateVersion = 6;
primaryUser = "corvi";
startup.chime = false;
defaults = {
  NSGlobalDomain = {
    AppleShowAllExtensions = true;
    NSAutomaticCapitalizationEnabled = false;
    NSAutomaticDashSubstitutionEnabled = false;
    NSAutomaticPeriodSubstitutionEnabled = false;
    NSAutomaticSpellingCorrectionEnabled = false;
    NSAutomaticWindowAnimationsEnabled = false;
    NSDocumentSaveNewDocumentsToCloud = false;
    NSTextShowsControlCharacters = false;
  };
  SoftwareUpdate.AutomaticallyInstallMacOSUpdates = false;
  finder = {
    AppleShowAllExtensions = true;
    AppleShowAllFiles = true;
  };
  CustomUserPreferences = {
    com.apple.Safari = {
      AutoOpenSafeDownloads = false;
    };
  };
};
    };

  }
