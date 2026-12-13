{ inputs, ... }:
{
  flake.modules.darwin.macos-defaults = {
    documentation = {
      enable = true;
      man.enable = true;
    };

    security.pam.services.sudo_local = {
      enable = true;
      touchIdAuth = true;
      reattach = true;
    };

    system = {
      configurationRevision = inputs.self.rev or inputs.self.dirtyRev or null;
      stateVersion = 6;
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
  };
}
